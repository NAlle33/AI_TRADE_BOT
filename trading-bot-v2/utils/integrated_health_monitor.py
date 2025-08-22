"""
Integrated health monitoring system that combines health checks with alert system.
Provides comprehensive system monitoring with automatic alerting capabilities.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from dataclasses import dataclass

from utils.health.checks import HealthChecker, HealthStatus
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority

logger = logging.getLogger(__name__)

@dataclass
class HealthAlert:
    """Health-related alert configuration."""
    check_name: str
    status: HealthStatus
    message: str
    details: Dict[str, Any]
    priority: AlertPriority
    should_alert: bool

class IntegratedHealthMonitor:
    """
    Integrated health monitoring system with alerting capabilities.
    
    Features:
    - Periodic health checks
    - Automatic alert generation for health issues
    - Configurable alert thresholds
    - Health trend tracking
    - Integration with existing alert system
    """
    
    def __init__(
        self,
        health_checker: HealthChecker,
        alert_manager: Optional[AlertManager] = None,
        check_interval: int = 300,  # 5 minutes
        alert_config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize integrated health monitor.
        
        Args:
            health_checker: Health checker instance
            alert_manager: Alert manager for sending notifications
            check_interval: Health check interval in seconds
            alert_config: Alert configuration overrides
        """
        self.health_checker = health_checker
        self.alert_manager = alert_manager
        self.check_interval = check_interval
        self.alert_config = alert_config or {}
        
        # Health tracking
        self.last_health_results: Dict[str, Any] = {}
        self.health_history: List[Dict[str, Any]] = []
        self.consecutive_failures: Dict[str, int] = {}
        
        # Control
        self.running = False
        self.monitor_task: Optional[asyncio.Task] = None
        
        # Alert thresholds
        self.alert_thresholds = {
            'consecutive_failures': self.alert_config.get('consecutive_failures', 3),
            'critical_immediate': self.alert_config.get('critical_immediate', True),
            'warning_threshold': self.alert_config.get('warning_threshold', 2)
        }
    
    async def start(self) -> None:
        """Start the health monitoring loop."""
        if self.running:
            logger.warning("Health monitor already running")
            return
        
        self.running = True
        self.monitor_task = asyncio.create_task(self._monitor_loop())
        logger.info("Integrated health monitor started", extra={
            "check_interval": self.check_interval,
            "alert_enabled": self.alert_manager is not None
        })
    
    async def stop(self) -> None:
        """Stop the health monitoring loop."""
        if not self.running:
            return
        
        self.running = False
        if self.monitor_task:
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Integrated health monitor stopped")
    
    async def _monitor_loop(self) -> None:
        """Main monitoring loop."""
        while self.running:
            try:
                await self._perform_health_check()
                await asyncio.sleep(self.check_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Health monitoring error: {e}", exc_info=True)
                await asyncio.sleep(min(self.check_interval, 60))  # Shorter retry interval
    
    async def _perform_health_check(self) -> None:
        """Perform health check and process results."""
        try:
            # Run health checks
            health_results = self.health_checker.check_all()
            overall_status = self.health_checker.get_overall_health(health_results)
            
            # Process results and generate alerts
            health_alerts = self._process_health_results(health_results, overall_status)
            
            # Send alerts if configured
            if self.alert_manager and health_alerts:
                await self._send_health_alerts(health_alerts)
            
            # Update tracking
            self._update_health_tracking(health_results, overall_status)
            
            # Log summary
            self._log_health_summary(health_results, overall_status, len(health_alerts))
            
        except Exception as e:
            logger.error(f"Failed to perform health check: {e}", exc_info=True)
    
    def _process_health_results(
        self, 
        health_results: Dict[str, Any], 
        overall_status: HealthStatus
    ) -> List[HealthAlert]:
        """Process health results and determine which alerts to send."""
        alerts = []
        
        for check_name, result in health_results.items():
            alert = self._evaluate_health_result(check_name, result)
            if alert and alert.should_alert:
                alerts.append(alert)
        
        # Add overall status alert if critical
        if overall_status == HealthStatus.CRITICAL:
            alerts.append(HealthAlert(
                check_name="overall_system",
                status=overall_status,
                message="System health is critical",
                details={"overall_status": overall_status.value, "failed_checks": len([
                    r for r in health_results.values() 
                    if r.status in [HealthStatus.WARNING, HealthStatus.CRITICAL]
                ])},
                priority=AlertPriority.CRITICAL,
                should_alert=True
            ))
        
        return alerts
    
    def _evaluate_health_result(self, check_name: str, result: Any) -> Optional[HealthAlert]:
        """Evaluate individual health check result for alerting."""
        if not hasattr(result, 'status'):
            return None
        
        status = result.status
        message = getattr(result, 'message', f"Health check {check_name} status: {status.value}")
        details = getattr(result, 'details', {})
        
        # Determine if we should alert
        should_alert = False
        priority = AlertPriority.LOW
        
        if status == HealthStatus.CRITICAL:
            should_alert = self.alert_thresholds['critical_immediate']
            priority = AlertPriority.CRITICAL
        elif status == HealthStatus.WARNING:
            # Check consecutive failures
            self.consecutive_failures[check_name] = self.consecutive_failures.get(check_name, 0) + 1
            if self.consecutive_failures[check_name] >= self.alert_thresholds['warning_threshold']:
                should_alert = True
                priority = AlertPriority.HIGH
        else:
            # Reset consecutive failures on success
            self.consecutive_failures[check_name] = 0
        
        return HealthAlert(
            check_name=check_name,
            status=status,
            message=message,
            details=details,
            priority=priority,
            should_alert=should_alert
        )
    
    async def _send_health_alerts(self, health_alerts: List[HealthAlert]) -> None:
        """Send health alerts through the alert manager."""
        for health_alert in health_alerts:
            try:
                alert = Alert(
                    alert_type=AlertType.SYSTEM,
                    priority=health_alert.priority,
                    title=f"Health Check Alert: {health_alert.check_name}",
                    message=health_alert.message,
                    details={
                        "check_name": health_alert.check_name,
                        "status": health_alert.status.value,
                        "health_details": health_alert.details,
                        "consecutive_failures": self.consecutive_failures.get(health_alert.check_name, 0),
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    },
                    timestamp=datetime.now(timezone.utc)
                )
                
                success = await self.alert_manager.send_alert(alert)
                if success:
                    logger.info(f"Health alert sent for {health_alert.check_name}")
                else:
                    logger.warning(f"Failed to send health alert for {health_alert.check_name}")
                    
            except Exception as e:
                logger.error(f"Error sending health alert for {health_alert.check_name}: {e}")
    
    def _update_health_tracking(self, health_results: Dict[str, Any], overall_status: HealthStatus) -> None:
        """Update health tracking data."""
        self.last_health_results = health_results
        
        # Add to history (keep last 100 entries)
        health_entry = {
            "timestamp": datetime.now(timezone.utc),
            "overall_status": overall_status.value,
            "results": {name: result.status.value for name, result in health_results.items()}
        }
        self.health_history.append(health_entry)
        
        # Trim history
        if len(self.health_history) > 100:
            self.health_history = self.health_history[-100:]
    
    def _log_health_summary(
        self, 
        health_results: Dict[str, Any], 
        overall_status: HealthStatus, 
        alert_count: int
    ) -> None:
        """Log health check summary."""
        failed_checks = [
            name for name, result in health_results.items()
            if result.status in [HealthStatus.WARNING, HealthStatus.CRITICAL]
        ]
        
        logger.info("health_check_completed", extra={
            "overall_status": overall_status.value,
            "total_checks": len(health_results),
            "failed_checks": len(failed_checks),
            "failed_check_names": failed_checks,
            "alerts_sent": alert_count
        })
    
    def get_health_summary(self) -> Dict[str, Any]:
        """Get current health summary."""
        if not self.last_health_results:
            return {"status": "no_data", "message": "No health checks performed yet"}
        
        overall_status = self.health_checker.get_overall_health(self.last_health_results)
        
        return {
            "overall_status": overall_status.value,
            "last_check": self.health_history[-1]["timestamp"] if self.health_history else None,
            "total_checks": len(self.last_health_results),
            "failed_checks": len([
                r for r in self.last_health_results.values()
                if r.status in [HealthStatus.WARNING, HealthStatus.CRITICAL]
            ]),
            "consecutive_failures": dict(self.consecutive_failures),
            "monitoring_active": self.running
        }
