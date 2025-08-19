"""
Production monitoring system with metrics collection, alerting, and performance tracking.
Provides comprehensive observability for the trading system in production environments.
"""
import time
import json
import asyncio
import logging
import threading
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, asdict
from pathlib import Path
import psutil
import requests
from collections import deque, defaultdict

logger = logging.getLogger(__name__)

@dataclass
class MetricPoint:
    """Single metric data point."""
    timestamp: float
    value: float
    labels: Dict[str, str] = None
    
    def __post_init__(self):
        if self.labels is None:
            self.labels = {}

@dataclass
class Alert:
    """Alert definition and state."""
    name: str
    condition: str
    threshold: float
    severity: str  # critical, warning, info
    message: str
    enabled: bool = True
    last_triggered: Optional[float] = None
    trigger_count: int = 0

class MetricsCollector:
    """Collects and stores system and application metrics."""
    
    def __init__(self, retention_hours: int = 24):
        self.retention_hours = retention_hours
        self.metrics: Dict[str, deque] = defaultdict(lambda: deque(maxlen=retention_hours * 3600))  # 1 point per second
        self._lock = threading.RLock()
        
    def record_metric(self, name: str, value: float, labels: Dict[str, str] = None):
        """Record a metric value."""
        point = MetricPoint(
            timestamp=time.time(),
            value=value,
            labels=labels or {}
        )
        
        with self._lock:
            self.metrics[name].append(point)
    
    def get_metric_history(self, name: str, hours: int = 1) -> List[MetricPoint]:
        """Get metric history for the specified time period."""
        cutoff_time = time.time() - (hours * 3600)
        
        with self._lock:
            if name not in self.metrics:
                return []
            
            return [point for point in self.metrics[name] if point.timestamp >= cutoff_time]
    
    def get_metric_summary(self, name: str, hours: int = 1) -> Dict[str, float]:
        """Get metric summary statistics."""
        history = self.get_metric_history(name, hours)
        
        if not history:
            return {"count": 0, "avg": 0, "min": 0, "max": 0, "latest": 0}
        
        values = [point.value for point in history]
        return {
            "count": len(values),
            "avg": sum(values) / len(values),
            "min": min(values),
            "max": max(values),
            "latest": values[-1] if values else 0
        }
    
    def cleanup_old_metrics(self):
        """Remove old metric data beyond retention period."""
        cutoff_time = time.time() - (self.retention_hours * 3600)
        
        with self._lock:
            for name, points in self.metrics.items():
                while points and points[0].timestamp < cutoff_time:
                    points.popleft()

class AlertManager:
    """Manages alerts and notifications."""
    
    def __init__(self, webhook_url: str = None):
        self.webhook_url = webhook_url
        self.alerts: Dict[str, Alert] = {}
        self.alert_history: deque = deque(maxlen=1000)
        self._lock = threading.RLock()
        
    def add_alert(self, alert: Alert):
        """Add an alert definition."""
        with self._lock:
            self.alerts[alert.name] = alert
    
    def check_alerts(self, metrics: MetricsCollector):
        """Check all alerts against current metrics."""
        current_time = time.time()
        
        for alert_name, alert in self.alerts.items():
            if not alert.enabled:
                continue
                
            try:
                should_trigger = self._evaluate_alert_condition(alert, metrics)
                
                if should_trigger:
                    # Avoid spam - only trigger if last trigger was > 5 minutes ago
                    if (alert.last_triggered is None or 
                        current_time - alert.last_triggered > 300):
                        
                        self._trigger_alert(alert)
                        alert.last_triggered = current_time
                        alert.trigger_count += 1
                        
            except Exception as e:
                logger.error(f"Error checking alert {alert_name}: {e}")
    
    def _evaluate_alert_condition(self, alert: Alert, metrics: MetricsCollector) -> bool:
        """Evaluate if an alert condition is met."""
        # Simple condition evaluation - can be extended for complex conditions
        if alert.condition == "greater_than":
            metric_name = alert.name.replace("_alert", "")
            summary = metrics.get_metric_summary(metric_name, hours=0.1)  # Last 6 minutes
            return summary["latest"] > alert.threshold
        
        elif alert.condition == "less_than":
            metric_name = alert.name.replace("_alert", "")
            summary = metrics.get_metric_summary(metric_name, hours=0.1)
            return summary["latest"] < alert.threshold
        
        elif alert.condition == "avg_greater_than":
            metric_name = alert.name.replace("_alert", "")
            summary = metrics.get_metric_summary(metric_name, hours=0.5)  # Last 30 minutes
            return summary["avg"] > alert.threshold
        
        return False
    
    def _trigger_alert(self, alert: Alert):
        """Trigger an alert and send notifications."""
        alert_data = {
            "alert_name": alert.name,
            "severity": alert.severity,
            "message": alert.message,
            "threshold": alert.threshold,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "trigger_count": alert.trigger_count
        }
        
        # Log alert
        logger.warning(f"ALERT TRIGGERED: {alert.name} - {alert.message}")
        
        # Store in history
        with self._lock:
            self.alert_history.append(alert_data)
        
        # Send webhook notification
        if self.webhook_url:
            self._send_webhook_notification(alert_data)
    
    def _send_webhook_notification(self, alert_data: Dict[str, Any]):
        """Send alert notification via webhook."""
        try:
            response = requests.post(
                self.webhook_url,
                json=alert_data,
                timeout=10,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            logger.info(f"Alert notification sent: {alert_data['alert_name']}")
        except Exception as e:
            logger.error(f"Failed to send alert notification: {e}")
    
    def get_alert_history(self, hours: int = 24) -> List[Dict[str, Any]]:
        """Get recent alert history."""
        cutoff_time = time.time() - (hours * 3600)
        
        with self._lock:
            return [
                alert for alert in self.alert_history
                if datetime.fromisoformat(alert["timestamp"].replace("Z", "+00:00")).timestamp() >= cutoff_time
            ]

class ProductionMonitor:
    """
    Main production monitoring system that coordinates metrics collection,
    alerting, and system health monitoring.
    """
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.metrics = MetricsCollector(retention_hours=self.config.get("retention_hours", 24))
        self.alerts = AlertManager(webhook_url=self.config.get("webhook_url"))
        
        self.running = False
        self.monitor_thread = None
        self.collection_interval = self.config.get("collection_interval", 30)  # seconds
        
        # System monitoring
        self.process = psutil.Process()
        self.start_time = time.time()
        
        # Setup default alerts
        self._setup_default_alerts()
    
    def _setup_default_alerts(self):
        """Setup default system alerts."""
        default_alerts = [
            Alert(
                name="high_cpu_alert",
                condition="avg_greater_than",
                threshold=80.0,
                severity="warning",
                message="High CPU usage detected"
            ),
            Alert(
                name="high_memory_alert",
                condition="avg_greater_than",
                threshold=80.0,
                severity="warning",
                message="High memory usage detected"
            ),
            Alert(
                name="low_disk_space_alert",
                condition="less_than",
                threshold=10.0,  # GB
                severity="critical",
                message="Low disk space detected"
            ),
            Alert(
                name="database_errors_alert",
                condition="greater_than",
                threshold=5,
                severity="critical",
                message="High database error rate detected"
            ),
            Alert(
                name="trading_errors_alert",
                condition="greater_than",
                threshold=3,
                severity="critical",
                message="Trading errors detected"
            )
        ]
        
        for alert in default_alerts:
            self.alerts.add_alert(alert)
    
    def start(self):
        """Start the monitoring system."""
        if self.running:
            return
        
        self.running = True
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        
        logger.info("Production monitoring started")
    
    def stop(self):
        """Stop the monitoring system."""
        self.running = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5)
        
        logger.info("Production monitoring stopped")
    
    def _monitor_loop(self):
        """Main monitoring loop."""
        while self.running:
            try:
                self._collect_system_metrics()
                self.alerts.check_alerts(self.metrics)
                self.metrics.cleanup_old_metrics()
                
                time.sleep(self.collection_interval)
                
            except Exception as e:
                logger.error(f"Monitoring loop error: {e}")
                time.sleep(5)  # Brief pause before retrying
    
    def _collect_system_metrics(self):
        """Collect system performance metrics."""
        current_time = time.time()
        
        # CPU metrics
        cpu_percent = psutil.cpu_percent(interval=1)
        self.metrics.record_metric("cpu_usage", cpu_percent)
        
        # Memory metrics
        memory = psutil.virtual_memory()
        self.metrics.record_metric("memory_usage", memory.percent)
        self.metrics.record_metric("memory_available_gb", memory.available / (1024**3))
        
        # Disk metrics
        disk = psutil.disk_usage('/')
        self.metrics.record_metric("disk_usage", disk.percent)
        self.metrics.record_metric("disk_free_gb", disk.free / (1024**3))
        
        # Process metrics
        try:
            process_memory = self.process.memory_info().rss / (1024**2)  # MB
            process_cpu = self.process.cpu_percent()
            
            self.metrics.record_metric("process_memory_mb", process_memory)
            self.metrics.record_metric("process_cpu", process_cpu)
            
        except Exception as e:
            logger.warning(f"Failed to collect process metrics: {e}")
        
        # Uptime
        uptime_hours = (current_time - self.start_time) / 3600
        self.metrics.record_metric("uptime_hours", uptime_hours)
    
    def record_business_metric(self, name: str, value: float, labels: Dict[str, str] = None):
        """Record a business/application metric."""
        self.metrics.record_metric(name, value, labels)
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get comprehensive system status."""
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "uptime_hours": self.metrics.get_metric_summary("uptime_hours")["latest"],
            "cpu_usage": self.metrics.get_metric_summary("cpu_usage"),
            "memory_usage": self.metrics.get_metric_summary("memory_usage"),
            "disk_free_gb": self.metrics.get_metric_summary("disk_free_gb")["latest"],
            "recent_alerts": self.alerts.get_alert_history(hours=1),
            "alert_count_24h": len(self.alerts.get_alert_history(hours=24)),
            "monitoring_status": "active" if self.running else "stopped"
        }
    
    def get_metrics_summary(self, hours: int = 1) -> Dict[str, Any]:
        """Get summary of all metrics for the specified period."""
        metric_names = list(self.metrics.metrics.keys())
        summary = {}
        
        for name in metric_names:
            summary[name] = self.metrics.get_metric_summary(name, hours)
        
        return summary

# Global monitor instance
_production_monitor: Optional[ProductionMonitor] = None

def get_production_monitor(config: Dict[str, Any] = None) -> ProductionMonitor:
    """Get or create the global production monitor."""
    global _production_monitor
    
    if _production_monitor is None:
        _production_monitor = ProductionMonitor(config)
    
    return _production_monitor

def shutdown_production_monitor():
    """Shutdown the global production monitor."""
    global _production_monitor
    
    if _production_monitor:
        _production_monitor.stop()
        _production_monitor = None
