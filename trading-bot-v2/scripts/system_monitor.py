#!/usr/bin/env python3
"""
System Monitor for Paper Trading Bot

This script monitors system resources and health metrics, logging them
for analysis and alerting on critical issues.

Usage:
    python scripts/system_monitor.py [--config CONFIG_PATH] [--log-level LEVEL]
"""

import os
import sys
import json
import time
import logging
import argparse
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional

# Add the project root to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import psutil
    from utils.health.checks import HealthChecker
    from utils.logging.trade_logger import get_logger
except ImportError as e:
    print(f"Error importing required modules: {e}")
    print("Make sure you're running from the correct directory with PYTHONPATH set")
    sys.exit(1)


class SystemMonitor:
    """
    System monitoring class that tracks resource usage, health metrics,
    and database connectivity for the paper trading system.
    """
    
    def __init__(self, config_path: Optional[Path] = None, log_level: str = "INFO"):
        self.config_path = config_path or Path("config/paper_trading_config.yaml")
        self.logger = get_logger()
        self.logger.setLevel(getattr(logging, log_level.upper()))
        
        # Initialize health checker
        self.health_checker = None
        self._initialize_health_checker()
        
        # Monitoring configuration
        self.monitoring_config = {
            'cpu_threshold': 80.0,
            'memory_threshold': 85.0,
            'disk_threshold': 90.0,
            'database_timeout': 5.0,
            'log_file': 'logs/system_monitor.log'
        }
        
        # Setup monitoring log file
        self._setup_monitoring_log()
    
    def _initialize_health_checker(self):
        """Initialize the health checker with database path if available"""
        try:
            # Try to find database path
            db_path = None
            possible_paths = [
                "database/paper_trading.db",
                "../database/paper_trading.db",
                "trading-bot-v2/database/paper_trading.db"
            ]
            
            for path in possible_paths:
                if os.path.exists(path):
                    db_path = path
                    break
            
            self.health_checker = HealthChecker(
                db_path=db_path,
                min_free_disk_gb=50.0,
                max_bar_age_minutes=300,  # 5 hours
                max_cpu_percent=80.0,
                max_memory_percent=85.0
            )
            
            if db_path:
                self.logger.info(f"Health checker initialized with database: {db_path}")
            else:
                self.logger.warning("Health checker initialized without database path")
                
        except Exception as e:
            self.logger.error(f"Failed to initialize health checker: {e}")
            self.health_checker = None
    
    def _setup_monitoring_log(self):
        """Setup dedicated monitoring log file"""
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        
        log_file = log_dir / "system_monitor.log"
        
        # Create file handler for monitoring logs
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.INFO)
        
        # Create formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        file_handler.setFormatter(formatter)
        
        # Add handler to logger
        monitor_logger = logging.getLogger('system_monitor')
        monitor_logger.addHandler(file_handler)
        monitor_logger.setLevel(logging.INFO)
        
        self.monitor_logger = monitor_logger
    
    def collect_system_metrics(self) -> Dict[str, Any]:
        """
        Collect comprehensive system metrics.
        
        Returns:
            Dictionary containing system metrics
        """
        metrics = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'system': {},
            'process': {},
            'disk': {},
            'network': {},
            'health': {}
        }
        
        try:
            # System-wide metrics
            metrics['system'] = {
                'cpu_percent': round(psutil.cpu_percent(interval=1), 2),
                'cpu_count': psutil.cpu_count(),
                'load_avg': list(psutil.getloadavg()) if hasattr(psutil, 'getloadavg') else None,
                'memory': {
                    'total_gb': round(psutil.virtual_memory().total / (1024**3), 2),
                    'available_gb': round(psutil.virtual_memory().available / (1024**3), 2),
                    'percent': round(psutil.virtual_memory().percent, 2),
                    'used_gb': round(psutil.virtual_memory().used / (1024**3), 2)
                },
                'swap': {
                    'total_gb': round(psutil.swap_memory().total / (1024**3), 2),
                    'used_gb': round(psutil.swap_memory().used / (1024**3), 2),
                    'percent': round(psutil.swap_memory().percent, 2)
                }
            }
            
            # Disk metrics
            disk_usage = psutil.disk_usage('.')
            metrics['disk'] = {
                'total_gb': round(disk_usage.total / (1024**3), 2),
                'used_gb': round(disk_usage.used / (1024**3), 2),
                'free_gb': round(disk_usage.free / (1024**3), 2),
                'percent': round((disk_usage.used / disk_usage.total) * 100, 2)
            }
            
            # Process-specific metrics (if we can find the trading bot process)
            bot_process = self._find_trading_bot_process()
            if bot_process:
                metrics['process'] = {
                    'pid': bot_process.pid,
                    'status': bot_process.status(),
                    'cpu_percent': round(bot_process.cpu_percent(), 2),
                    'memory_mb': round(bot_process.memory_info().rss / (1024**2), 2),
                    'memory_percent': round(bot_process.memory_percent(), 2),
                    'num_threads': bot_process.num_threads(),
                    'create_time': datetime.fromtimestamp(bot_process.create_time()).isoformat()
                }
            
            # Network metrics (basic)
            net_io = psutil.net_io_counters()
            metrics['network'] = {
                'bytes_sent': net_io.bytes_sent,
                'bytes_recv': net_io.bytes_recv,
                'packets_sent': net_io.packets_sent,
                'packets_recv': net_io.packets_recv
            }
            
            # Health check metrics
            if self.health_checker:
                health_results = self.health_checker.check_all()
                overall_status = self.health_checker.get_overall_health(health_results)
                
                metrics['health'] = {
                    'overall_status': overall_status,
                    'checks': {
                        name: {
                            'status': result.status.value,
                            'message': result.message,
                            'duration_ms': result.check_duration_ms
                        }
                        for name, result in health_results.items()
                    }
                }
            
        except Exception as e:
            self.logger.error(f"Error collecting system metrics: {e}")
            metrics['error'] = str(e)
        
        return metrics
    
    def _find_trading_bot_process(self) -> Optional[psutil.Process]:
        """Find the trading bot process if it's running"""
        try:
            for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    cmdline = proc.info['cmdline']
                    if cmdline and any('paper_trading_bot' in arg for arg in cmdline):
                        return psutil.Process(proc.info['pid'])
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception as e:
            self.logger.debug(f"Error finding trading bot process: {e}")
        
        return None
    
    def check_thresholds(self, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check metrics against configured thresholds and return alerts.
        
        Args:
            metrics: System metrics dictionary
            
        Returns:
            Dictionary of threshold violations and alerts
        """
        alerts = {
            'timestamp': metrics['timestamp'],
            'violations': [],
            'warnings': []
        }
        
        try:
            # CPU threshold check
            cpu_percent = metrics['system']['cpu_percent']
            if cpu_percent > self.monitoring_config['cpu_threshold']:
                alerts['violations'].append({
                    'type': 'cpu_high',
                    'value': cpu_percent,
                    'threshold': self.monitoring_config['cpu_threshold'],
                    'message': f"High CPU usage: {cpu_percent}%"
                })
            
            # Memory threshold check
            memory_percent = metrics['system']['memory']['percent']
            if memory_percent > self.monitoring_config['memory_threshold']:
                alerts['violations'].append({
                    'type': 'memory_high',
                    'value': memory_percent,
                    'threshold': self.monitoring_config['memory_threshold'],
                    'message': f"High memory usage: {memory_percent}%"
                })
            
            # Disk threshold check
            disk_percent = metrics['disk']['percent']
            if disk_percent > self.monitoring_config['disk_threshold']:
                alerts['violations'].append({
                    'type': 'disk_high',
                    'value': disk_percent,
                    'threshold': self.monitoring_config['disk_threshold'],
                    'message': f"High disk usage: {disk_percent}%"
                })
            
            # Health check alerts
            if 'health' in metrics and metrics['health']['overall_status'] == 'critical':
                alerts['violations'].append({
                    'type': 'health_critical',
                    'message': "Critical health check failures detected",
                    'details': metrics['health']['checks']
                })
            elif 'health' in metrics and metrics['health']['overall_status'] == 'warning':
                alerts['warnings'].append({
                    'type': 'health_warning',
                    'message': "Health check warnings detected",
                    'details': metrics['health']['checks']
                })
            
            # Process alerts
            if 'process' in metrics and metrics['process']:
                proc_memory = metrics['process']['memory_percent']
                if proc_memory > 50.0:  # Process using more than 50% of system memory
                    alerts['warnings'].append({
                        'type': 'process_memory_high',
                        'value': proc_memory,
                        'message': f"Trading bot using high memory: {proc_memory}%"
                    })
        
        except Exception as e:
            self.logger.error(f"Error checking thresholds: {e}")
            alerts['error'] = str(e)
        
        return alerts
    
    def run_monitoring_cycle(self) -> Dict[str, Any]:
        """
        Run a complete monitoring cycle: collect metrics, check thresholds, log results.
        
        Returns:
            Dictionary containing metrics and alerts
        """
        self.logger.info("Starting monitoring cycle")
        
        # Collect metrics
        metrics = self.collect_system_metrics()
        
        # Check thresholds
        alerts = self.check_thresholds(metrics)
        
        # Log metrics summary
        self.monitor_logger.info(json.dumps({
            'type': 'system_metrics',
            'cpu_percent': metrics['system']['cpu_percent'],
            'memory_percent': metrics['system']['memory']['percent'],
            'disk_percent': metrics['disk']['percent'],
            'health_status': metrics.get('health', {}).get('overall_status', 'unknown'),
            'process_running': 'process' in metrics and bool(metrics['process']),
            'violations_count': len(alerts['violations']),
            'warnings_count': len(alerts['warnings'])
        }))
        
        # Log alerts if any
        if alerts['violations']:
            self.logger.warning(f"Threshold violations detected: {alerts['violations']}")
            self.monitor_logger.warning(json.dumps({
                'type': 'threshold_violations',
                'violations': alerts['violations']
            }))
        
        if alerts['warnings']:
            self.logger.info(f"Warnings detected: {alerts['warnings']}")
            self.monitor_logger.info(json.dumps({
                'type': 'warnings',
                'warnings': alerts['warnings']
            }))
        
        return {
            'metrics': metrics,
            'alerts': alerts
        }


def main():
    """Main entry point for system monitoring"""
    parser = argparse.ArgumentParser(description='System Monitor for Paper Trading Bot')
    parser.add_argument('--config', type=Path, help='Path to configuration file')
    parser.add_argument('--log-level', default='INFO', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       help='Logging level')
    parser.add_argument('--once', action='store_true', help='Run once and exit (default: continuous)')
    parser.add_argument('--interval', type=int, default=300, help='Monitoring interval in seconds (default: 300)')
    
    args = parser.parse_args()
    
    # Initialize monitor
    monitor = SystemMonitor(config_path=args.config, log_level=args.log_level)
    
    if args.once:
        # Run once and exit
        result = monitor.run_monitoring_cycle()
        print(json.dumps(result, indent=2))
    else:
        # Continuous monitoring
        monitor.logger.info(f"Starting continuous monitoring with {args.interval}s interval")
        
        try:
            while True:
                monitor.run_monitoring_cycle()
                time.sleep(args.interval)
        except KeyboardInterrupt:
            monitor.logger.info("Monitoring stopped by user")
        except Exception as e:
            monitor.logger.error(f"Monitoring error: {e}", exc_info=True)
            sys.exit(1)


if __name__ == "__main__":
    main()
