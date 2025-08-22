"""
System Error Alert Monitor for Trading Bot.

Monitors system logs and exceptions for alert-worthy events.
Integrates with the logging system to catch and escalate errors.
"""

from __future__ import annotations
import logging
import asyncio
import traceback
import sys
from typing import Dict, Any, Optional, List, Callable, TYPE_CHECKING
from datetime import datetime, timezone, timedelta
from collections import defaultdict, deque
from dataclasses import dataclass
from enum import Enum
import threading
import queue

if TYPE_CHECKING:
    from alerts.alert_manager import AlertManager, Alert

# Get logger for this module
logger = logging.getLogger(__name__)


class ErrorSeverity(Enum):
    """Error severity levels for alert escalation."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ErrorEvent:
    """Represents an error event captured by the monitor."""
    timestamp: datetime
    level: str
    message: str
    logger_name: str
    module: str
    function: str
    line_number: int
    exception_type: Optional[str] = None
    exception_message: Optional[str] = None
    stack_trace: Optional[str] = None
    correlation_id: Optional[str] = None


class ErrorMonitor:
    """
    Monitors system logs and exceptions for alert-worthy events.
    
    Features:
    - Custom log handler to capture errors
    - Exception processing and escalation
    - Rate limiting to prevent alert spam
    - Severity-based alert routing
    - Integration with AlertManager
    """
    
    def __init__(
        self,
        alert_manager: 'AlertManager',
        config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize error monitor.
        
        Args:
            alert_manager: AlertManager instance for sending alerts
            config: Configuration for error monitoring
        """
        self.alert_manager = alert_manager
        self.config = config or {}
        
        # Configuration
        self.enabled = self.config.get('enabled', True)
        self.min_level = getattr(logging, self.config.get('min_level', 'ERROR'))
        self.alert_cooldown_minutes = self.config.get('alert_cooldown_minutes', 15)
        self.max_errors_per_hour = self.config.get('max_errors_per_hour', 10)
        self.critical_keywords = self.config.get('critical_keywords', [
            'database', 'connection', 'timeout', 'memory', 'disk', 'network'
        ])
        
        # Error tracking
        self.error_counts = defaultdict(int)
        self.last_alert_times = {}
        self.recent_errors = deque(maxlen=100)  # Keep last 100 errors
        self.error_queue = queue.Queue()
        
        # Threading for async processing
        self.processing_thread = None
        self.stop_event = threading.Event()
        
        # Custom log handler
        self.log_handler = None
        
        logger.info(f"ErrorMonitor initialized - Enabled: {self.enabled}")
    
    def start(self) -> None:
        """Start the error monitor."""
        if not self.enabled:
            logger.info("ErrorMonitor disabled - not starting")
            return
        
        # Set up log handler
        self.setup_log_handler()
        
        # Start processing thread
        self.processing_thread = threading.Thread(
            target=self._process_errors,
            daemon=True,
            name="ErrorMonitor"
        )
        self.processing_thread.start()
        
        logger.info("ErrorMonitor started successfully")

    @property
    def is_running(self) -> bool:
        """Check if the error monitor is running."""
        return (self.enabled and
                self.processing_thread is not None and
                self.processing_thread.is_alive() and
                not self.stop_event.is_set())

    def stop(self) -> None:
        """Stop the error monitor."""
        if not self.enabled:
            return
        
        # Signal stop
        self.stop_event.set()
        
        # Remove log handler
        if self.log_handler:
            logging.getLogger().removeHandler(self.log_handler)
        
        # Wait for processing thread
        if self.processing_thread and self.processing_thread.is_alive():
            self.processing_thread.join(timeout=5.0)
        
        logger.info("ErrorMonitor stopped")
    
    def setup_log_handler(self) -> None:
        """Set up custom log handler to capture errors."""
        self.log_handler = ErrorCaptureHandler(self)
        self.log_handler.setLevel(self.min_level)
        
        # Add to root logger to catch all errors
        root_logger = logging.getLogger()
        root_logger.addHandler(self.log_handler)
        
        logger.info(f"Error capture handler added with level {logging.getLevelName(self.min_level)}")
    
    def capture_error(self, record: logging.LogRecord) -> None:
        """
        Capture error from log record.
        
        Args:
            record: Log record containing error information
        """
        if not self.enabled:
            return
        
        try:
            # Create error event
            error_event = ErrorEvent(
                timestamp=datetime.fromtimestamp(record.created, tz=timezone.utc),
                level=record.levelname,
                message=record.getMessage(),
                logger_name=record.name,
                module=record.module if hasattr(record, 'module') else 'unknown',
                function=record.funcName if record.funcName else 'unknown',
                line_number=record.lineno,
                correlation_id=getattr(record, 'correlation_id', None)
            )
            
            # Add exception info if available
            if record.exc_info:
                exc_type, exc_value, exc_traceback = record.exc_info
                error_event.exception_type = exc_type.__name__ if exc_type else None
                error_event.exception_message = str(exc_value) if exc_value else None
                error_event.stack_trace = ''.join(traceback.format_exception(*record.exc_info))
            
            # Queue for processing
            self.error_queue.put(error_event)
            
        except Exception as e:
            # Don't let error monitoring break the system
            logger.error(f"Error in error capture: {e}")
    
    def _process_errors(self) -> None:
        """Process errors from the queue in background thread."""
        while not self.stop_event.is_set():
            try:
                # Get error with timeout
                error_event = self.error_queue.get(timeout=1.0)
                
                # Process the error
                self._process_error_event(error_event)
                
                # Mark task done
                self.error_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Error processing error event: {e}")
    
    def _process_error_event(self, error_event: ErrorEvent) -> None:
        """
        Process individual error event and determine if alert should be sent.
        
        Args:
            error_event: Error event to process
        """
        # Add to recent errors
        self.recent_errors.append(error_event)
        
        # Determine severity
        severity = self._determine_severity(error_event)
        
        # Check if alert should be sent
        if self._should_send_alert(error_event, severity):
            # Create and send alert
            alert = self._create_error_alert(error_event, severity)
            
            # Send alert asynchronously
            asyncio.run_coroutine_threadsafe(
                self.alert_manager.send_alert(alert),
                asyncio.get_event_loop()
            )
            
            # Update tracking
            self._update_alert_tracking(error_event, severity)
            
            logger.info(f"Error alert sent: {error_event.message[:100]}...")
    
    def _determine_severity(self, error_event: ErrorEvent) -> ErrorSeverity:
        """
        Determine error severity based on content and context.
        
        Args:
            error_event: Error event to analyze
            
        Returns:
            ErrorSeverity: Determined severity level
        """
        message_lower = error_event.message.lower()
        
        # Critical errors
        if (error_event.level == 'CRITICAL' or 
            any(keyword in message_lower for keyword in self.critical_keywords) or
            error_event.exception_type in ['SystemExit', 'KeyboardInterrupt', 'MemoryError']):
            return ErrorSeverity.CRITICAL
        
        # High severity errors
        if (error_event.level == 'ERROR' and 
            any(keyword in message_lower for keyword in ['failed', 'timeout', 'connection', 'database'])):
            return ErrorSeverity.HIGH
        
        # Medium severity
        if error_event.level == 'ERROR':
            return ErrorSeverity.MEDIUM
        
        # Low severity for warnings
        return ErrorSeverity.LOW
    
    def _should_send_alert(self, error_event: ErrorEvent, severity: ErrorSeverity) -> bool:
        """
        Check if alert should be sent based on rate limiting and severity.
        
        Args:
            error_event: Error event
            severity: Error severity
            
        Returns:
            bool: True if alert should be sent
        """
        # Always send critical alerts
        if severity == ErrorSeverity.CRITICAL:
            return True
        
        # Check rate limiting
        alert_key = f"{error_event.logger_name}_{severity.value}"
        last_alert_time = self.last_alert_times.get(alert_key)
        
        if last_alert_time:
            time_since_last = (error_event.timestamp - last_alert_time).total_seconds() / 60
            if time_since_last < self.alert_cooldown_minutes:
                return False
        
        # Check hourly error limit
        hour_ago = error_event.timestamp - timedelta(hours=1)
        recent_similar_errors = [
            e for e in self.recent_errors 
            if (e.timestamp > hour_ago and 
                e.logger_name == error_event.logger_name and
                self._determine_severity(e) == severity)
        ]
        
        return len(recent_similar_errors) <= self.max_errors_per_hour
    
    def _update_alert_tracking(self, error_event: ErrorEvent, severity: ErrorSeverity) -> None:
        """
        Update alert tracking for rate limiting.
        
        Args:
            error_event: Error event
            severity: Error severity
        """
        alert_key = f"{error_event.logger_name}_{severity.value}"
        self.last_alert_times[alert_key] = error_event.timestamp
        self.error_counts[alert_key] += 1
    
    def _create_error_alert(self, error_event: ErrorEvent, severity: ErrorSeverity) -> 'Alert':
        """
        Create alert from error event.
        
        Args:
            error_event: Error event
            severity: Error severity
            
        Returns:
            Alert: Configured alert object
        """
        from alerts.alert_manager import Alert, AlertType, AlertPriority
        
        # Map severity to priority
        priority_map = {
            ErrorSeverity.LOW: AlertPriority.LOW,
            ErrorSeverity.MEDIUM: AlertPriority.MEDIUM,
            ErrorSeverity.HIGH: AlertPriority.HIGH,
            ErrorSeverity.CRITICAL: AlertPriority.CRITICAL
        }
        
        # Create error data for alert
        error_data = {
            'error_type': f"System Error: {error_event.logger_name}",
            'severity': severity.value,
            'message': error_event.message,
            'timestamp': error_event.timestamp,
            'logger_name': error_event.logger_name,
            'module': error_event.module,
            'function': error_event.function,
            'line_number': error_event.line_number,
            'level': error_event.level,
            'exception_type': error_event.exception_type,
            'exception_message': error_event.exception_message,
            'stack_trace': error_event.stack_trace,
            'correlation_id': error_event.correlation_id,
            'system_status': self._get_error_context(),
            'recommended_actions': self._get_error_recommendations(error_event, severity)
        }
        
        return Alert(
            alert_type=AlertType.ERROR,
            priority=priority_map[severity],
            title=f"System Error: {error_event.logger_name}",
            message=error_event.message,
            details=error_data,
            timestamp=error_event.timestamp,
            correlation_id=error_event.correlation_id or f"ERR-{error_event.timestamp.strftime('%Y%m%d-%H%M%S')}"
        )
    
    def _get_error_context(self) -> Dict[str, Any]:
        """Get additional context for error alerts."""
        return {
            'recent_error_count': len(self.recent_errors),
            'total_alerts_sent': sum(self.error_counts.values()),
            'monitor_uptime': datetime.now(timezone.utc).isoformat()
        }
    
    def _get_error_recommendations(self, error_event: ErrorEvent, severity: ErrorSeverity) -> List[str]:
        """Get recommended actions for error types."""
        recommendations = [
            "Review application logs for additional context",
            "Check system resources (CPU, memory, disk)",
            "Verify network connectivity if applicable"
        ]
        
        if error_event.exception_type:
            recommendations.append(f"Investigate {error_event.exception_type} exception")
        
        if severity == ErrorSeverity.CRITICAL:
            recommendations.insert(0, "Immediate attention required - system may be unstable")
        
        return recommendations


class ErrorCaptureHandler(logging.Handler):
    """Custom logging handler to capture errors for monitoring."""
    
    def __init__(self, error_monitor: ErrorMonitor):
        super().__init__()
        self.error_monitor = error_monitor
    
    def emit(self, record: logging.LogRecord) -> None:
        """Emit log record to error monitor."""
        try:
            self.error_monitor.capture_error(record)
        except Exception:
            # Don't let error handling break logging
            pass
