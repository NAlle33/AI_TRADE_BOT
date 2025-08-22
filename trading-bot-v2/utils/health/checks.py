"""
Comprehensive Health Checks for Paper Trading System.

This module provides health monitoring for:
- Database connectivity and writability
- Data feed status and freshness
- Disk space and system resources
- Last processed bar age and pipeline health
- Process monitoring and alerting
- Alert integration for system failures
"""
from __future__ import annotations

import os
import sqlite3
import shutil
import psutil
from typing import Dict, Any, Optional, Callable, TYPE_CHECKING
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from enum import Enum
from collections import defaultdict

from utils.logging.trade_logger import get_logger

# Avoid circular imports
if TYPE_CHECKING:
    from alerts.alert_manager import AlertManager


class HealthStatus(Enum):
    """Health check status levels"""
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass
class HealthCheckResult:
    """Result of a health check"""
    status: HealthStatus
    message: str
    details: Dict[str, Any]
    timestamp: datetime
    check_duration_ms: float


class HealthChecker:
    """
    Comprehensive health monitoring for the paper trading system.

    Provides checks for all critical system components and can be used
    for monitoring dashboards, alerting, and automated recovery.

    Now includes alert integration for system failures and warnings.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        min_free_disk_gb: float = 1.0,
        max_bar_age_minutes: int = 300,  # 5 hours (4h bar + 1h buffer)
        max_cpu_percent: float = 80.0,
        max_memory_percent: float = 80.0,
        alert_manager: Optional['AlertManager'] = None,
        alert_config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize health checker with thresholds and alert integration.

        Args:
            db_path: Path to SQLite database for DB health checks
            min_free_disk_gb: Minimum free disk space in GB
            max_bar_age_minutes: Maximum age of last processed bar in minutes
            max_cpu_percent: Maximum CPU usage percentage
            max_memory_percent: Maximum memory usage percentage
            alert_manager: AlertManager instance for sending alerts
            alert_config: Alert configuration for health checks
        """
        self.db_path = db_path
        self.min_free_disk_gb = min_free_disk_gb
        self.max_bar_age_minutes = max_bar_age_minutes
        self.max_cpu_percent = max_cpu_percent
        self.max_memory_percent = max_memory_percent

        # Alert integration
        self.alert_manager = alert_manager
        self.alert_config = alert_config or {}
        self.warning_counts = defaultdict(int)
        self.last_alert_times = {}

        # Alert configuration
        self.critical_immediate = self.alert_config.get('critical_immediate', True)
        self.warning_threshold = self.alert_config.get('warning_threshold', 3)
        self.alert_cooldown_minutes = self.alert_config.get('alert_cooldown_minutes', 30)

        self.logger = get_logger()

    def check_all(self) -> Dict[str, HealthCheckResult]:
        """
        Run all health checks and return comprehensive status.

        Now includes alert processing for critical issues and warning tracking.

        Returns:
            Dictionary mapping check names to HealthCheckResult objects
        """
        checks = {
            'disk_space': self._check_disk_space_internal,
            'system_resources': self._check_system_resources_internal,
            'database_connectivity': self.check_database,  # Use expected key name
            'last_bar_age': self.check_last_bar_age,
            'process_health': self.check_process_health
        }

        results = {}
        for check_name, check_func in checks.items():
            try:
                results[check_name] = check_func()
            except Exception as e:
                results[check_name] = HealthCheckResult(
                    status=HealthStatus.CRITICAL,
                    message=f"Health check failed: {str(e)}",
                    details={'error': str(e)},
                    timestamp=datetime.now(timezone.utc),
                    check_duration_ms=0.0
                )

        # Process alerts based on results
        if self.alert_manager:
            self._process_health_alerts(results)

        return results

    def _process_health_alerts(self, results: Dict[str, HealthCheckResult]) -> None:
        """
        Process health check results and send alerts based on status and thresholds.

        Args:
            results: Dictionary of health check results
        """
        import asyncio
        from alerts.alert_manager import Alert, AlertType, AlertPriority

        current_time = datetime.now(timezone.utc)

        for check_name, result in results.items():
            # Handle critical alerts immediately
            if result.status == HealthStatus.CRITICAL and self.critical_immediate:
                if self._should_send_alert(check_name, result.status, current_time):
                    alert = self._create_health_alert(check_name, result, AlertPriority.CRITICAL)
                    asyncio.create_task(self.alert_manager.send_alert(alert))
                    self._update_alert_tracking(check_name, current_time)
                    self.logger.critical(f"Critical health alert sent for {check_name}: {result.message}")

            # Handle warning alerts with threshold tracking
            elif result.status == HealthStatus.WARNING:
                self.warning_counts[check_name] += 1

                # Send alert if warning threshold exceeded
                if self.warning_counts[check_name] >= self.warning_threshold:
                    if self._should_send_alert(check_name, result.status, current_time):
                        alert = self._create_health_alert(check_name, result, AlertPriority.HIGH)
                        asyncio.create_task(self.alert_manager.send_alert(alert))
                        self._update_alert_tracking(check_name, current_time)
                        self.warning_counts[check_name] = 0  # Reset counter after alert
                        self.logger.warning(f"Warning threshold alert sent for {check_name}: {result.message}")

            # Reset warning count for healthy checks
            elif result.status == HealthStatus.HEALTHY:
                if check_name in self.warning_counts:
                    self.warning_counts[check_name] = 0

    def _should_send_alert(self, check_name: str, status: HealthStatus, current_time: datetime) -> bool:
        """
        Check if an alert should be sent based on cooldown periods.

        Args:
            check_name: Name of the health check
            status: Current health status
            current_time: Current timestamp

        Returns:
            bool: True if alert should be sent
        """
        alert_key = f"{check_name}_{status.value}"
        last_alert_time = self.last_alert_times.get(alert_key)

        if not last_alert_time:
            return True

        time_since_last = (current_time - last_alert_time).total_seconds() / 60
        return time_since_last >= self.alert_cooldown_minutes

    def _update_alert_tracking(self, check_name: str, current_time: datetime) -> None:
        """
        Update alert tracking timestamps.

        Args:
            check_name: Name of the health check
            current_time: Current timestamp
        """
        # Update for both warning and critical to prevent spam
        for status in [HealthStatus.WARNING, HealthStatus.CRITICAL]:
            alert_key = f"{check_name}_{status.value}"
            self.last_alert_times[alert_key] = current_time

    def _create_health_alert(self, check_name: str, result: HealthCheckResult, priority: AlertPriority) -> 'Alert':
        """
        Create a health alert from check results.

        Args:
            check_name: Name of the health check
            result: Health check result
            priority: Alert priority

        Returns:
            Alert: Configured alert object
        """
        from alerts.alert_manager import Alert, AlertType

        # Create detailed error data for the alert
        error_data = {
            'check_name': check_name,
            'status': result.status.value,
            'message': result.message,
            'details': result.details,
            'timestamp': result.timestamp,
            'check_duration_ms': result.check_duration_ms,
            'error_type': f"Health Check: {check_name.replace('_', ' ').title()}",
            'severity': priority.value,
            'system_status': self._get_system_status_snapshot(),
            'recommended_actions': self._get_recommended_actions(check_name, result.status)
        }

        return Alert(
            alert_type=AlertType.ERROR,
            priority=priority,
            title=f"System Health Alert: {check_name.replace('_', ' ').title()}",
            message=result.message,
            details=error_data,
            timestamp=result.timestamp,
            correlation_id=f"HEALTH-{check_name.upper()}-{result.timestamp.strftime('%Y%m%d-%H%M%S')}"
        )

    def _get_system_status_snapshot(self) -> Dict[str, Any]:
        """
        Get a snapshot of current system status for alert context.

        Returns:
            Dict containing system status information
        """
        try:
            # Get basic system info without triggering full health checks
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = shutil.disk_usage(".")

            return {
                'cpu_percent': round(cpu_percent, 1),
                'memory_percent': round(memory.percent, 1),
                'memory_available_gb': round(memory.available / (1024**3), 2),
                'disk_free_gb': round(disk.free / (1024**3), 2),
                'timestamp': datetime.now(timezone.utc).isoformat()
            }
        except Exception as e:
            return {'error': f"Failed to get system snapshot: {str(e)}"}

    def _get_recommended_actions(self, check_name: str, status: HealthStatus) -> List[str]:
        """
        Get recommended actions based on the failed health check.

        Args:
            check_name: Name of the health check
            status: Health status

        Returns:
            List of recommended action strings
        """
        actions = {
            'disk_space': [
                "Check disk usage with 'df -h'",
                "Clean up log files and temporary data",
                "Consider expanding storage capacity",
                "Monitor disk usage trends"
            ],
            'system_resources': [
                "Check running processes with 'top' or 'htop'",
                "Identify memory-intensive processes",
                "Consider restarting the trading bot",
                "Monitor system resource trends"
            ],
            'database_connectivity': [
                "Check database file permissions",
                "Verify database is not corrupted",
                "Check for database locks",
                "Consider database maintenance"
            ],
            'last_bar_age': [
                "Check data feed connectivity",
                "Verify market hours and trading schedule",
                "Check for data processing errors",
                "Review data ingestion logs"
            ],
            'process_health': [
                "Monitor process resource usage",
                "Check for memory leaks",
                "Review application logs for errors",
                "Consider process restart if needed"
            ]
        }

        return actions.get(check_name, ["Review system logs", "Contact system administrator"])

    def _check_disk_space_internal(self, path: str = ".") -> HealthCheckResult:
        """Check available disk space"""
        start_time = datetime.now(timezone.utc)

        try:
            usage = shutil.disk_usage(path)
            free_gb = usage.free / (1024**3)
            total_gb = usage.total / (1024**3)
            used_percent = (usage.used / usage.total) * 100

            if free_gb >= self.min_free_disk_gb:
                status = HealthStatus.HEALTHY
                message = f"Disk space OK: {free_gb:.1f}GB free"
            elif free_gb >= self.min_free_disk_gb * 0.5:
                status = HealthStatus.WARNING
                message = f"Low disk space: {free_gb:.1f}GB free"
            else:
                status = HealthStatus.CRITICAL
                message = f"Critical disk space: {free_gb:.1f}GB free"

            details = {
                'free_gb': round(free_gb, 2),
                'total_gb': round(total_gb, 2),
                'used_percent': round(used_percent, 1),
                'path': path
            }

        except Exception as e:
            status = HealthStatus.CRITICAL
            message = f"Disk space check failed: {str(e)}"
            details = {'error': str(e)}

        duration = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

        return HealthCheckResult(
            status=status,
            message=message,
            details=details,
            timestamp=start_time,
            check_duration_ms=duration
        )

    def _check_system_resources_internal(self) -> HealthCheckResult:
        """Check CPU and memory usage"""
        start_time = datetime.now(timezone.utc)

        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            memory_percent = memory.percent

            # Determine status based on thresholds
            if cpu_percent <= self.max_cpu_percent and memory_percent <= self.max_memory_percent:
                status = HealthStatus.HEALTHY
                message = f"System resources OK: CPU {cpu_percent:.1f}%, Memory {memory_percent:.1f}%"
            elif cpu_percent <= self.max_cpu_percent * 1.2 and memory_percent <= self.max_memory_percent * 1.2:
                status = HealthStatus.WARNING
                message = f"High resource usage: CPU {cpu_percent:.1f}%, Memory {memory_percent:.1f}%"
            else:
                status = HealthStatus.CRITICAL
                message = f"Critical resource usage: CPU {cpu_percent:.1f}%, Memory {memory_percent:.1f}%"

            details = {
                'cpu_percent': round(cpu_percent, 1),
                'memory_percent': round(memory_percent, 1),
                'memory_available_gb': round(memory.available / (1024**3), 2),
                'memory_total_gb': round(memory.total / (1024**3), 2)
            }

        except Exception as e:
            status = HealthStatus.CRITICAL
            message = f"System resource check failed: {str(e)}"
            details = {'error': str(e)}

        duration = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

        return HealthCheckResult(
            status=status,
            message=message,
            details=details,
            timestamp=start_time,
            check_duration_ms=duration
        )

    def check_database(self) -> HealthCheckResult:
        """Check database connectivity and writability"""
        start_time = datetime.now(timezone.utc)

        if not self.db_path:
            return HealthCheckResult(
                status=HealthStatus.WARNING,
                message="Database path not configured for health checks",
                details={'db_path': None},
                timestamp=start_time,
                check_duration_ms=0.0
            )

        try:
            # Test connection and basic query
            conn = sqlite3.connect(self.db_path, timeout=5.0)
            cursor = conn.cursor()

            # Test read access
            cursor.execute("SELECT COUNT(*) FROM bars")
            bar_count = cursor.fetchone()[0]

            # Test write access with a dummy operation
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute("SELECT 1")  # Dummy query to test transaction
            cursor.execute("ROLLBACK")

            # Check database file size
            db_size_mb = os.path.getsize(self.db_path) / (1024 * 1024)

            conn.close()

            status = HealthStatus.HEALTHY
            message = f"Database OK: {bar_count} bars, {db_size_mb:.1f}MB"
            details = {
                'bar_count': bar_count,
                'db_size_mb': round(db_size_mb, 2),
                'db_path': self.db_path
            }

        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower():
                status = HealthStatus.WARNING
                message = f"Database locked (may be temporary): {str(e)}"
            else:
                status = HealthStatus.CRITICAL
                message = f"Database operational error: {str(e)}"
            details = {'error': str(e), 'db_path': self.db_path}

        except Exception as e:
            status = HealthStatus.CRITICAL
            message = f"Database check failed: {str(e)}"
            details = {'error': str(e), 'db_path': self.db_path}

        duration = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

        return HealthCheckResult(
            status=status,
            message=message,
            details=details,
            timestamp=start_time,
            check_duration_ms=duration
        )

    def check_last_bar_age(self) -> HealthCheckResult:
        """Check age of last processed bar"""
        start_time = datetime.now(timezone.utc)

        if not self.db_path:
            return HealthCheckResult(
                status=HealthStatus.WARNING,
                message="Database path not configured for bar age check",
                details={'db_path': None},
                timestamp=start_time,
                check_duration_ms=0.0
            )

        try:
            conn = sqlite3.connect(self.db_path, timeout=5.0)
            cursor = conn.cursor()

            # Get the most recent bar
            cursor.execute("""
                SELECT end_time_utc, symbol, timeframe
                FROM bars
                ORDER BY end_time_utc DESC
                LIMIT 1
            """)

            result = cursor.fetchone()
            conn.close()

            if not result:
                status = HealthStatus.WARNING
                message = "No bars found in database"
                details = {'bar_count': 0}
            else:
                last_bar_time_str, symbol, timeframe = result
                last_bar_time = datetime.fromisoformat(last_bar_time_str.replace('Z', '+00:00'))

                age_minutes = (datetime.now(timezone.utc) - last_bar_time).total_seconds() / 60

                if age_minutes <= self.max_bar_age_minutes:
                    status = HealthStatus.HEALTHY
                    message = f"Last bar age OK: {age_minutes:.1f} minutes"
                elif age_minutes <= self.max_bar_age_minutes * 1.5:
                    status = HealthStatus.WARNING
                    message = f"Last bar getting old: {age_minutes:.1f} minutes"
                else:
                    status = HealthStatus.CRITICAL
                    message = f"Last bar too old: {age_minutes:.1f} minutes"

                details = {
                    'last_bar_time': last_bar_time_str,
                    'age_minutes': round(age_minutes, 1),
                    'symbol': symbol,
                    'timeframe': timeframe,
                    'max_age_minutes': self.max_bar_age_minutes
                }

        except Exception as e:
            status = HealthStatus.CRITICAL
            message = f"Bar age check failed: {str(e)}"
            details = {'error': str(e)}

        duration = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

        return HealthCheckResult(
            status=status,
            message=message,
            details=details,
            timestamp=start_time,
            check_duration_ms=duration
        )

    def check_process_health(self) -> HealthCheckResult:
        """Check current process health and resource usage"""
        start_time = datetime.now(timezone.utc)

        try:
            process = psutil.Process()

            # Get process info
            cpu_percent = process.cpu_percent()
            memory_info = process.memory_info()
            memory_mb = memory_info.rss / (1024 * 1024)

            # Get process status
            status_info = process.status()
            create_time = datetime.fromtimestamp(process.create_time(), tz=timezone.utc)
            uptime_minutes = (datetime.now(timezone.utc) - create_time).total_seconds() / 60

            # Check for any concerning patterns
            if memory_mb > 1000:  # More than 1GB
                status = HealthStatus.WARNING
                message = f"High memory usage: {memory_mb:.1f}MB"
            elif cpu_percent > 50:  # High CPU for extended period
                status = HealthStatus.WARNING
                message = f"High CPU usage: {cpu_percent:.1f}%"
            else:
                status = HealthStatus.HEALTHY
                message = f"Process healthy: {memory_mb:.1f}MB, {cpu_percent:.1f}% CPU"

            details = {
                'pid': process.pid,
                'status': status_info,
                'cpu_percent': round(cpu_percent, 1),
                'memory_mb': round(memory_mb, 1),
                'uptime_minutes': round(uptime_minutes, 1),
                'create_time': create_time.isoformat()
            }

        except Exception as e:
            status = HealthStatus.CRITICAL
            message = f"Process health check failed: {str(e)}"
            details = {'error': str(e)}

        duration = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

        return HealthCheckResult(
            status=status,
            message=message,
            details=details,
            timestamp=start_time,
            check_duration_ms=duration
        )

    def comprehensive_health_check(self) -> Dict[str, Any]:
        """
        Run comprehensive health check and return formatted results.

        This method provides compatibility with existing test code.

        Returns:
            Dictionary with health check results and overall status
        """
        check_results = self.check_all()
        overall_status = self.get_overall_health(check_results)

        # Convert results to a more test-friendly format
        formatted_results = {}
        for check_name, result in check_results.items():
            formatted_results[check_name] = {
                'status': result.status.value,
                'message': result.message,
                'details': result.details,
                'timestamp': result.timestamp.isoformat(),
                'duration_ms': result.check_duration_ms
            }

        return {
            'overall_status': overall_status,  # already a string now
            'checks': formatted_results,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }

    def get_overall_health(self, check_results: Dict[str, HealthCheckResult]) -> str:
        """
        Determine overall system health from individual check results.

        Args:
            check_results: Dictionary of check results from check_all()

        Returns:
            Overall health status as string for compatibility
        """
        if not check_results:
            return "unknown"

        # Count status levels
        status_counts = {status: 0 for status in HealthStatus}
        for result in check_results.values():
            status_counts[result.status] += 1

        # Determine overall status
        if status_counts[HealthStatus.CRITICAL] > 0:
            return "critical"
        elif status_counts[HealthStatus.WARNING] > 0:
            return "warning"
        elif status_counts[HealthStatus.HEALTHY] > 0:
            return "healthy"
        else:
            return "unknown"

    def format_health_report(self, check_results: Dict[str, HealthCheckResult]) -> str:
        """
        Format health check results into a human-readable report.

        Args:
            check_results: Dictionary of check results from check_all()

        Returns:
            Formatted health report string
        """
        overall_status = self.get_overall_health(check_results)

        report = [
            f"=== Paper Trading System Health Report ===",
            f"Overall Status: {overall_status.upper()}",  # overall_status is already a string
            f"Timestamp: {datetime.now(timezone.utc).isoformat()}",
            ""
        ]

        for check_name, result in check_results.items():
            status_icon = {
                HealthStatus.HEALTHY: "✅",
                HealthStatus.WARNING: "⚠️",
                HealthStatus.CRITICAL: "❌",
                HealthStatus.UNKNOWN: "❓"
            }.get(result.status, "❓")

            report.append(f"{status_icon} {check_name.replace('_', ' ').title()}: {result.message}")

            # Add key details
            if result.details:
                for key, value in result.details.items():
                    if key != 'error':  # Errors are already in the message
                        report.append(f"   {key}: {value}")

        return "\n".join(report)

    # Compatibility methods for tests
    def check_database_connectivity(self) -> Dict[str, Any]:
        """Compatibility method for test - returns dict format."""
        result = self.check_database()
        return {
            'status': result.status.value,
            'message': result.message,
            'details': result.details,
            'timestamp': result.timestamp.isoformat(),
            'duration_ms': result.check_duration_ms
        }

    def check_disk_space(self, path: str = ".") -> Dict[str, Any]:
        """Return dict format for compatibility."""
        result = self._check_disk_space_internal(path)
        return {
            'status': result.status.value,
            'message': result.message,
            'free_space_gb': result.details.get('free_gb', 0),
            'total_gb': result.details.get('total_gb', 0),
            'used_percent': result.details.get('used_percent', 0),
            'timestamp': result.timestamp.isoformat(),
            'duration_ms': result.check_duration_ms
        }

    def check_system_resources(self) -> Dict[str, Any]:
        """Return dict format for compatibility."""
        result = self._check_system_resources_internal()
        return {
            'status': result.status.value,
            'message': result.message,
            'cpu_percent': result.details.get('cpu_percent', 0),
            'memory_percent': result.details.get('memory_percent', 0),
            'memory_available_gb': result.details.get('memory_available_gb', 0),
            'memory_total_gb': result.details.get('memory_total_gb', 0),
            'timestamp': result.timestamp.isoformat(),
            'duration_ms': result.check_duration_ms
        }


# Legacy functions for backward compatibility
def disk_space_ok(path: str = ".", min_free_gb: float = 1.0) -> bool:
    """Legacy function - use HealthChecker.check_disk_space() instead"""
    checker = HealthChecker(min_free_disk_gb=min_free_gb)
    result = checker._check_disk_space_internal(path)
    return result.status == HealthStatus.HEALTHY


def db_writable(check_fn: Callable[[], bool]) -> bool:
    """Legacy function - use HealthChecker.check_database() instead"""
    return bool(check_fn())


def feed_alive(check_fn: Callable[[], bool]) -> bool:
    """Legacy function - implement data feed health check in HealthChecker"""
    return bool(check_fn())

