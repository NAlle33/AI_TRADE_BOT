"""
Core alert management system for trading bot notifications.
Supports email and SMS alerts for trading signals, performance, and errors.
"""

from __future__ import annotations
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import asyncio
import logging
from pathlib import Path

from .email_service import EmailService
from .sms_service import SMSService

logger = logging.getLogger(__name__)


class AlertType(Enum):
    """Types of alerts that can be sent."""
    SIGNAL = "signal"
    PERFORMANCE = "performance" 
    ERROR = "error"
    SYSTEM = "system"


class AlertPriority(Enum):
    """Priority levels for alerts."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Alert:
    """
    Alert data structure containing all information needed for notification.
    """
    alert_type: AlertType
    priority: AlertPriority
    title: str
    message: str
    details: Dict[str, Any]
    timestamp: datetime
    correlation_id: Optional[str] = None


class AlertManager:
    """
    Core alert management system that coordinates different notification channels.
    Integrates with EmailService and future SMS services.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize alert manager with configuration.
        
        Args:
            config: Alert configuration dictionary containing:
                - email: Email configuration
                - sms: SMS configuration  
                - signal_alerts: Signal alert settings
                - performance_alerts: Performance alert settings
                - error_alerts: Error alert settings
                - rate_limiting: Rate limiting configuration
        """
        self.config = config
        self.enabled = config.get('enabled', True)
        
        # Initialize notification services
        self.email_service = None
        self.sms_service = None
        
        if self.enabled:
            self._initialize_services()
        
        # Rate limiting tracking
        self.last_alert_times = {}
        self.alert_counts = {'hourly': {}, 'daily': {}}
        
        logger.info(f"AlertManager initialized - Enabled: {self.enabled}")
    
    def _initialize_services(self):
        """Initialize notification services based on configuration."""
        # Initialize email service
        email_config = self.config.get('email', {})
        if email_config.get('enabled', False):
            try:
                self.email_service = EmailService(email_config)
                logger.info("Email service initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize email service: {e}")
        
        # Initialize SMS service
        sms_config = self.config.get('sms', {})
        if sms_config.get('enabled', False):
            try:
                self.sms_service = SMSService(sms_config)
                logger.info("SMS service initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize SMS service: {e}")
                logger.warning("SMS alerts will be disabled")
    
    async def send_alert(self, alert: Alert) -> bool:
        """
        Send alert via configured channels.
        
        Args:
            alert: Alert object to send
            
        Returns:
            bool: True if alert sent successfully via at least one channel
        """
        if not self.enabled:
            logger.debug("AlertManager disabled - skipping alert")
            return False
        
        # Check rate limiting
        if not self._check_rate_limit(alert):
            logger.warning(f"Rate limit exceeded for {alert.alert_type.value} alert")
            return False
        
        success = False
        
        # Send via email
        if self.email_service:
            try:
                email_success = await self.send_email(alert)
                success = success or email_success
            except Exception as e:
                logger.error(f"Failed to send email alert: {e}")
        
        # Send via SMS (future implementation)
        if self.sms_service:
            try:
                sms_success = await self.send_sms(alert)
                success = success or sms_success
            except Exception as e:
                logger.error(f"Failed to send SMS alert: {e}")
        
        if success:
            self._update_rate_limit_tracking(alert)
            logger.info(f"Alert sent successfully: {alert.title}")
        else:
            logger.error(f"Failed to send alert: {alert.title}")
        
        return success
    
    async def send_email(self, alert: Alert) -> bool:
        """
        Send email notification for alert.
        
        Args:
            alert: Alert object to send
            
        Returns:
            bool: True if email sent successfully
        """
        if not self.email_service:
            logger.warning("Email service not available")
            return False
        
        try:
            # Route to appropriate email method based on alert type
            if alert.alert_type == AlertType.SIGNAL:
                return await self.email_service.send_trading_signal_alert(alert.details)
            elif alert.alert_type == AlertType.PERFORMANCE:
                return await self.email_service.send_performance_summary(alert.details)
            elif alert.alert_type == AlertType.ERROR or alert.alert_type == AlertType.SYSTEM:
                return await self.email_service.send_error_alert(alert.details)
            else:
                logger.warning(f"Unknown alert type for email: {alert.alert_type}")
                return False
                
        except Exception as e:
            logger.error(f"Error sending email alert: {e}")
            return False
    
    async def send_sms(self, alert: Alert) -> bool:
        """
        Send SMS notification for alert.

        Args:
            alert: Alert object to send

        Returns:
            bool: True if SMS sent successfully
        """
        if not self.sms_service:
            logger.warning("SMS service not available")
            return False

        try:
            # Route to appropriate SMS method based on alert type and priority
            if alert.priority == AlertPriority.CRITICAL:
                # Send critical alerts regardless of type
                return await self.sms_service.send_critical_alert(alert.message)
            elif alert.alert_type == AlertType.SIGNAL:
                # Send signal alerts for high confidence signals
                signal_config = self.config.get('signal_alerts', {})
                if signal_config.get('enabled', True):
                    return await self.sms_service.send_signal_alert(alert.details)
            elif alert.alert_type == AlertType.PERFORMANCE:
                # Send performance alerts for significant changes
                return await self.sms_service.send_performance_alert(alert.details)
            elif alert.alert_type == AlertType.ERROR or alert.alert_type == AlertType.SYSTEM:
                # Send error alerts for high/critical severity
                if alert.priority in [AlertPriority.HIGH, AlertPriority.CRITICAL]:
                    return await self.sms_service.send_error_alert(alert.details)

            logger.debug(f"SMS not sent for {alert.alert_type.value} alert with {alert.priority.value} priority")
            return False

        except Exception as e:
            logger.error(f"Error sending SMS alert: {e}")
            return False
    
    def _check_rate_limit(self, alert: Alert) -> bool:
        """
        Check if alert passes rate limiting rules.
        
        Args:
            alert: Alert to check
            
        Returns:
            bool: True if alert can be sent
        """
        rate_config = self.config.get('rate_limiting', {})
        if not rate_config.get('enabled', True):
            return True
        
        alert_type = alert.alert_type.value
        now = datetime.now(timezone.utc)
        
        # Check cooldown period
        cooldown_config = rate_config.get('cooldown_minutes', {})
        cooldown_minutes = cooldown_config.get(alert_type, 0)
        
        if cooldown_minutes > 0:
            last_time = self.last_alert_times.get(alert_type)
            if last_time:
                time_diff = (now - last_time).total_seconds() / 60
                if time_diff < cooldown_minutes:
                    return False
        
        # Check hourly/daily limits (simplified implementation)
        max_per_hour = rate_config.get('max_emails_per_hour', 10)
        max_per_day = rate_config.get('max_emails_per_day', 50)
        
        # For now, just check basic limits
        # In a full implementation, this would track actual counts
        
        return True
    
    def _update_rate_limit_tracking(self, alert: Alert):
        """
        Update rate limiting tracking after successful alert.
        
        Args:
            alert: Alert that was sent
        """
        alert_type = alert.alert_type.value
        now = datetime.now(timezone.utc)
        
        self.last_alert_times[alert_type] = now
    
    def create_signal_alert(self, signal_data: Dict[str, Any], correlation_id: str = None) -> Alert:
        """
        Create a trading signal alert.
        
        Args:
            signal_data: Signal information
            correlation_id: Optional correlation ID
            
        Returns:
            Alert: Configured alert object
        """
        confidence = signal_data.get('confidence', 0)
        signal_type = signal_data.get('signal_type', 'Unknown')
        symbol = signal_data.get('symbol', 'Unknown')
        
        # Determine priority based on confidence
        if confidence >= 0.9:
            priority = AlertPriority.HIGH
        elif confidence >= 0.7:
            priority = AlertPriority.MEDIUM
        else:
            priority = AlertPriority.LOW
        
        return Alert(
            alert_type=AlertType.SIGNAL,
            priority=priority,
            title=f"Trading Signal: {signal_type} {symbol}",
            message=f"New {signal_type} signal for {symbol} with {confidence:.1%} confidence",
            details=signal_data,
            timestamp=signal_data.get('timestamp', datetime.now(timezone.utc)),
            correlation_id=correlation_id
        )
    
    def create_performance_alert(self, metrics_data: Dict[str, Any], correlation_id: str = None) -> Alert:
        """
        Create a performance summary alert.
        
        Args:
            metrics_data: Performance metrics
            correlation_id: Optional correlation ID
            
        Returns:
            Alert: Configured alert object
        """
        period = metrics_data.get('period', 'Daily')
        pnl = metrics_data.get('total_pnl', 0)
        
        # Determine priority based on P&L
        if abs(pnl) > 1000:
            priority = AlertPriority.HIGH
        elif abs(pnl) > 500:
            priority = AlertPriority.MEDIUM
        else:
            priority = AlertPriority.LOW
        
        return Alert(
            alert_type=AlertType.PERFORMANCE,
            priority=priority,
            title=f"{period} Performance Summary",
            message=f"{period} P&L: ${pnl:,.2f}",
            details=metrics_data,
            timestamp=metrics_data.get('timestamp', datetime.now(timezone.utc)),
            correlation_id=correlation_id
        )
    
    def create_error_alert(self, error_data: Dict[str, Any], correlation_id: str = None) -> Alert:
        """
        Create a system error alert.
        
        Args:
            error_data: Error information
            correlation_id: Optional correlation ID
            
        Returns:
            Alert: Configured alert object
        """
        severity = error_data.get('severity', 'medium')
        error_type = error_data.get('error_type', 'System Error')
        
        # Map severity to priority
        severity_map = {
            'low': AlertPriority.LOW,
            'medium': AlertPriority.MEDIUM,
            'high': AlertPriority.HIGH,
            'critical': AlertPriority.CRITICAL
        }
        priority = severity_map.get(severity, AlertPriority.MEDIUM)
        
        return Alert(
            alert_type=AlertType.ERROR,
            priority=priority,
            title=f"System Alert: {error_type}",
            message=error_data.get('message', 'System error occurred'),
            details=error_data,
            timestamp=error_data.get('timestamp', datetime.now(timezone.utc)),
            correlation_id=correlation_id
        )
