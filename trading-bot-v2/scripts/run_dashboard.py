#!/usr/bin/env python3
"""
Dashboard Startup Script for Paper Trading System.

Starts the monitoring dashboard with proper configuration and health checks.
Integrates with the existing paper trading system.
"""
from __future__ import annotations

import os
import sys
import argparse
import yaml
import subprocess
from pathlib import Path
from typing import Dict, Any

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from utils.logging.trade_logger import get_logger


class DashboardManager:
    """Manages dashboard startup and configuration."""
    
    def __init__(self, config_path: str = None, port: int = 8000, host: str = "0.0.0.0"):
        self.config_path = config_path or "config/paper_trading_config.yaml"
        self.port = port
        self.host = host
        self.logger = get_logger()
        
        # Load configuration
        self.config = self.load_config()
    
    def load_config(self) -> Dict[str, Any]:
        """Load paper trading configuration."""
        config_file = Path(self.config_path)
        
        if not config_file.exists():
            self.logger.warning("config_not_found", extra={"extra": {
                "config_path": str(config_file),
                "using_defaults": True
            }})
            return self.get_default_config()
        
        try:
            with open(config_file, 'r') as f:
                config = yaml.safe_load(f)
            
            self.logger.info("config_loaded", extra={"extra": {
                "config_path": str(config_file),
                "database_path": config.get('database', {}).get('path', 'Unknown')
            }})
            
            return config
            
        except Exception as e:
            self.logger.error("config_load_error", extra={"extra": {
                "config_path": str(config_file),
                "error": str(e)
            }})
            return self.get_default_config()
    
    def get_default_config(self) -> Dict[str, Any]:
        """Get default configuration."""
        return {
            'database': {'path': 'database/paper_trading.db'},
            'symbol': 'BTCUSD',
            'timeframe': '4h',
            'initial_capital': 10000.0,
            'health_check': {
                'enabled': True,
                'check_interval_seconds': 60,
                'max_bar_age_hours': 8
            }
        }
    
    def validate_environment(self) -> bool:
        """Validate that the environment is ready for dashboard."""
        issues = []
        
        # Check database exists
        db_path = Path(self.config.get('database', {}).get('path', 'database/paper_trading.db'))
        if not db_path.exists():
            issues.append(f"Database not found: {db_path}")
        
        # Check required directories
        dashboard_dir = Path(__file__).parent.parent / "dashboard"
        if not dashboard_dir.exists():
            issues.append(f"Dashboard directory not found: {dashboard_dir}")
        
        static_dir = dashboard_dir / "static"
        if not static_dir.exists():
            issues.append(f"Static files directory not found: {static_dir}")
        
        api_file = dashboard_dir / "api.py"
        if not api_file.exists():
            issues.append(f"Dashboard API file not found: {api_file}")
        
        # Check Python dependencies
        try:
            import fastapi
            import uvicorn
        except ImportError as e:
            issues.append(f"Missing Python dependency: {e}")
        
        if issues:
            self.logger.error("environment_validation_failed", extra={"extra": {
                "issues": issues
            }})
            for issue in issues:
                print(f"❌ {issue}")
            return False
        
        self.logger.info("environment_validation_passed")
        print("✅ Environment validation passed")
        return True
    
    def start_dashboard(self, development: bool = False) -> None:
        """Start the dashboard server."""
        if not self.validate_environment():
            print("❌ Environment validation failed. Cannot start dashboard.")
            sys.exit(1)
        
        print(f"🚀 Starting Paper Trading Dashboard...")
        print(f"📊 Dashboard will be available at: http://{self.host}:{self.port}")
        print(f"📁 Database: {self.config.get('database', {}).get('path', 'Unknown')}")
        
        # Set environment variables for the dashboard
        env = os.environ.copy()
        env['DASHBOARD_CONFIG'] = str(Path(self.config_path).absolute())
        env['DASHBOARD_DB_PATH'] = str(Path(self.config.get('database', {}).get('path', 'database/paper_trading.db')).absolute())
        
        # Change to dashboard directory
        dashboard_dir = Path(__file__).parent.parent / "dashboard"
        
        try:
            # Build uvicorn command
            cmd = [
                sys.executable, "-m", "uvicorn",
                "api:app",
                "--host", self.host,
                "--port", str(self.port)
            ]
            
            if development:
                cmd.extend(["--reload", "--log-level", "debug"])
            else:
                cmd.extend(["--log-level", "info"])
            
            self.logger.info("dashboard_starting", extra={"extra": {
                "host": self.host,
                "port": self.port,
                "development": development,
                "command": " ".join(cmd)
            }})
            
            # Start the server
            subprocess.run(cmd, cwd=dashboard_dir, env=env)
            
        except KeyboardInterrupt:
            print("\n⏹️  Dashboard stopped by user")
            self.logger.info("dashboard_stopped_by_user")
        except Exception as e:
            print(f"❌ Error starting dashboard: {e}")
            self.logger.error("dashboard_start_error", extra={"extra": {"error": str(e)}})
            sys.exit(1)
    
    def check_dashboard_health(self) -> bool:
        """Check if dashboard is running and healthy."""
        try:
            import requests
            
            response = requests.get(f"http://{self.host}:{self.port}/api/health", timeout=5)
            if response.status_code == 200:
                health_data = response.json()
                print(f"✅ Dashboard is running and healthy")
                print(f"📊 Overall status: {health_data.get('overall_status', 'Unknown')}")
                return True
            else:
                print(f"⚠️  Dashboard responded with status {response.status_code}")
                return False
                
        except ImportError:
            print("❌ requests library not available for health check")
            return False
        except Exception as e:
            print(f"❌ Dashboard health check failed: {e}")
            return False
    
    def install_dependencies(self) -> bool:
        """Install required dependencies for dashboard."""
        print("📦 Installing dashboard dependencies...")
        
        dependencies = [
            "fastapi",
            "uvicorn[standard]",
            "python-multipart",
            "requests"  # For health checks
        ]
        
        try:
            for dep in dependencies:
                print(f"Installing {dep}...")
                subprocess.run([
                    sys.executable, "-m", "pip", "install", dep
                ], check=True, capture_output=True)
            
            print("✅ All dependencies installed successfully")
            return True
            
        except subprocess.CalledProcessError as e:
            print(f"❌ Failed to install dependencies: {e}")
            return False


def main():
    """Main dashboard manager entry point."""
    parser = argparse.ArgumentParser(description="Paper Trading Dashboard Manager")
    
    parser.add_argument(
        "--config", "-c",
        default="config/paper_trading_config.yaml",
        help="Path to configuration file"
    )
    
    parser.add_argument(
        "--port", "-p",
        type=int,
        default=8000,
        help="Port to run dashboard on (default: 8000)"
    )
    
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0)"
    )
    
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Run in development mode with auto-reload"
    )
    
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check if dashboard is running and healthy"
    )
    
    parser.add_argument(
        "--install-deps",
        action="store_true",
        help="Install required dependencies"
    )
    
    args = parser.parse_args()
    
    # Change to the correct directory
    os.chdir(Path(__file__).parent.parent)
    
    manager = DashboardManager(
        config_path=args.config,
        port=args.port,
        host=args.host
    )
    
    try:
        if args.install_deps:
            success = manager.install_dependencies()
            sys.exit(0 if success else 1)
        
        elif args.check:
            healthy = manager.check_dashboard_health()
            sys.exit(0 if healthy else 1)
        
        else:
            manager.start_dashboard(development=args.dev)
    
    except KeyboardInterrupt:
        print("\n⏹️  Dashboard manager interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n💥 Dashboard manager error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
