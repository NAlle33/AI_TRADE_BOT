#!/usr/bin/env python3
"""
Health Check CLI Tool for Paper Trading System.

This script provides a command-line interface for checking the health
of the paper trading system components.

Usage:
    python scripts/health_check.py [--config CONFIG_PATH] [--format FORMAT] [--watch]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
import yaml
from pathlib import Path
from typing import Dict, Any

from utils.health.checks import HealthChecker, HealthStatus


class HealthMonitorCLI:
    """Command-line interface for health monitoring"""
    
    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.config = self._load_config()
        self.health_checker = self._create_health_checker()

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file"""
        try:
            with open(self.config_path, 'r') as f:
                return yaml.safe_load(f)
        except Exception as e:
            print(f"Warning: Could not load config from {self.config_path}: {e}")
            return {}

    def _create_health_checker(self) -> HealthChecker:
        """Create health checker with configuration"""
        db_path = self.config.get('database', {}).get('path')
        
        return HealthChecker(
            db_path=db_path,
            min_free_disk_gb=1.0,
            max_bar_age_minutes=300,  # 5 hours
            max_cpu_percent=80.0,
            max_memory_percent=80.0
        )

    def run_health_check(self, output_format: str = 'text') -> Dict[str, Any]:
        """
        Run comprehensive health check.
        
        Args:
            output_format: Output format ('text', 'json', 'summary')
            
        Returns:
            Health check results
        """
        print("Running health checks...")
        
        # Run all health checks
        results = self.health_checker.check_all()
        overall_status = self.health_checker.get_overall_health(results)
        
        # Format output
        if output_format == 'json':
            self._print_json_output(results, overall_status)
        elif output_format == 'summary':
            self._print_summary_output(results, overall_status)
        else:  # text
            self._print_text_output(results, overall_status)
        
        return {
            'overall_status': overall_status,
            'results': results
        }

    def _print_text_output(self, results: Dict, overall_status: HealthStatus) -> None:
        """Print detailed text output"""
        report = self.health_checker.format_health_report(results)
        print(report)
        
        # Exit code based on status
        if overall_status == HealthStatus.CRITICAL:
            print("\n❌ CRITICAL issues detected!")
            exit(2)
        elif overall_status == HealthStatus.WARNING:
            print("\n⚠️  WARNING issues detected!")
            exit(1)
        else:
            print("\n✅ All systems healthy!")
            exit(0)

    def _print_json_output(self, results: Dict, overall_status: HealthStatus) -> None:
        """Print JSON output for programmatic consumption"""
        output = {
            'overall_status': overall_status.value,
            'timestamp': results[list(results.keys())[0]].timestamp.isoformat(),
            'checks': {}
        }
        
        for check_name, result in results.items():
            output['checks'][check_name] = {
                'status': result.status.value,
                'message': result.message,
                'details': result.details,
                'duration_ms': result.check_duration_ms
            }
        
        print(json.dumps(output, indent=2))

    def _print_summary_output(self, results: Dict, overall_status: HealthStatus) -> None:
        """Print concise summary output"""
        status_icons = {
            HealthStatus.HEALTHY: "✅",
            HealthStatus.WARNING: "⚠️",
            HealthStatus.CRITICAL: "❌",
            HealthStatus.UNKNOWN: "❓"
        }
        
        print(f"Overall: {status_icons.get(overall_status, '❓')} {overall_status.value.upper()}")
        
        for check_name, result in results.items():
            icon = status_icons.get(result.status, '❓')
            print(f"{icon} {check_name}: {result.message}")

    def watch_health(self, interval_seconds: int = 30) -> None:
        """
        Continuously monitor health with periodic checks.
        
        Args:
            interval_seconds: Time between health checks
        """
        print(f"Starting health monitoring (checking every {interval_seconds}s)")
        print("Press Ctrl+C to stop")
        
        try:
            while True:
                print(f"\n{'='*60}")
                print(f"Health Check - {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}")
                print('='*60)
                
                self.run_health_check('summary')
                
                print(f"\nNext check in {interval_seconds} seconds...")
                time.sleep(interval_seconds)
                
        except KeyboardInterrupt:
            print("\n\nHealth monitoring stopped.")


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="Health Check CLI for Paper Trading System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/health_check.py                    # Basic health check
  python scripts/health_check.py --format json     # JSON output
  python scripts/health_check.py --watch           # Continuous monitoring
  python scripts/health_check.py --watch --interval 60  # Check every minute
        """
    )
    
    parser.add_argument(
        '--config',
        type=Path,
        default=Path('trading-bot-v2/config/paper_trading_config.yaml'),
        help='Path to configuration file'
    )
    
    parser.add_argument(
        '--format',
        choices=['text', 'json', 'summary'],
        default='text',
        help='Output format'
    )
    
    parser.add_argument(
        '--watch',
        action='store_true',
        help='Continuously monitor health'
    )
    
    parser.add_argument(
        '--interval',
        type=int,
        default=30,
        help='Watch interval in seconds (default: 30)'
    )
    
    args = parser.parse_args()
    
    # Create CLI instance
    cli = HealthMonitorCLI(args.config)
    
    if args.watch:
        cli.watch_health(args.interval)
    else:
        cli.run_health_check(args.format)


if __name__ == '__main__':
    main()
