"""
Async Paper Trading Orchestrator with Scheduler Integration.

This is the enhanced version of the paper trading bot that uses:
- TradingScheduler for bar-close driven execution
- BarProcessor for coordinated trading pipeline
- Proper async/await patterns for production readiness
- Graceful shutdown and error recovery
"""
from __future__ import annotations

import asyncio
import signal
import sys
import time
import uuid
from pathlib import Path
from datetime import timezone, datetime
import yaml
import argparse

from database.database_manager import DatabaseManager
from database.repositories.bars_repository import BarsRepository
from database.repositories.executions_repository import ExecutionsRepository
from database.repositories.signals_repository import SignalsRepository
from database.repositories.orders_repository import OrdersRepository
from database.repositories.fills_repository import FillsRepository
from database.repositories.positions_repository import PositionsRepository
from database.repositories.portfolio_repository import PortfolioRepository

from dataset.real_time_client import RealTimeClient
from dataset.replayer import ReplayMarketDataProvider
from dataset.bar_aggregator import BarAggregator

from trading.signal_processor import SignalProcessor
from trading.paper_execution import PaperExecution
from trading.paper_portfolio import PaperPortfolio
from trading.paper_accounting import PaperAccounting

from scheduler.trading_scheduler import TradingScheduler
from scheduler.bar_processor import BarProcessor

from utils.logging.trade_logger import get_logger
from utils.time_provider import SystemTimeProvider
from utils.health.checks import HealthChecker
from utils.integrated_health_monitor import IntegratedHealthMonitor
from utils.environment_loader import get_environment_loader
from config.security_config import config_manager
from config.environment_manager import get_environment_manager
from monitoring.production_monitor import get_production_monitor
from database.connection_pool import shutdown_connection_pool

# Alert system imports
from alerts.config_loader import load_alert_config
from alerts.alert_manager import AlertManager
from alerts.error_monitor import ErrorMonitor
from alerts.performance_scheduler import PerformanceScheduler

CONFIG_PATH = Path('config/paper_trading_config.yaml')
SCHEMA_PATH = Path('database/schema.sql')


class AsyncPaperTradingBot:
    """
    Async Paper Trading Bot with scheduler-driven execution.
    
    This bot coordinates:
    1. Real-time data streaming (WebSocket or replay)
    2. Bar aggregation into 4h periods
    3. Scheduled trading pipeline execution on bar close
    4. Graceful shutdown and error recovery
    """
    
    def __init__(self, config_path: Path = CONFIG_PATH):
        self.config_path = config_path
        self.config = None

        # Load environment variables early, before any other initialization
        self._load_environment()

        self.logger = get_logger()

        # Core components
        self.db = None
        self.scheduler = None
        self.bar_processor = None
        self.aggregator = None
        self.client = None
        self.health_checker = None
        self.integrated_health_monitor = None
        self.monitor = None

        # Alert system components
        self.alert_manager = None
        self.error_monitor = None
        self.performance_scheduler = None

        # Async coordination
        self.shutdown_event = asyncio.Event()
        self.running = False

        # Error tracking with correlation
        self.error_count = 0
        self.last_error_time = None
        self.session_id = str(uuid.uuid4())[:8]  # Short session identifier
        self.max_errors_per_hour = 10

    def _load_environment(self) -> None:
        """Load environment variables early in initialization process"""
        try:
            # Use the environment loader to ensure .env file is loaded
            env_loader = get_environment_loader()

            # Log successful environment loading
            if hasattr(env_loader, 'loaded_vars') and env_loader.loaded_vars:
                print(f"Loaded {len(env_loader.loaded_vars)} environment variables from .env file")

        except Exception as e:
            print(f"Warning: Failed to load environment variables: {e}")
            # Continue execution as environment variables might be set by other means

        # Production configuration
        self.security_config = config_manager.get_security_config()
        self.db_config = config_manager.get_database_config()
        self.monitoring_config = config_manager.get_monitoring_config()

    async def initialize(self, **kwargs) -> None:
        """Initialize all components"""
        self.logger.info("initializing_async_paper_trading_bot")
        
        # Load configuration
        self.config = self._load_config()
        
        # Initialize database
        await self._initialize_database()

        # Initialize alert system (before trading components that need it)
        await self._initialize_alert_system()

        # Initialize trading components
        await self._initialize_trading_components()

        # Initialize data pipeline
        await self._initialize_data_pipeline(**kwargs)

        # Initialize scheduler
        await self._initialize_scheduler()

        # Initialize health checker
        await self._initialize_health_checker()

        # Initialize production monitoring
        await self._initialize_production_monitoring()

        # Initialize performance scheduler (after all components are ready)
        await self._initialize_performance_scheduler()

        # Perform state recovery
        await self._perform_state_recovery()

        self.logger.info("async_paper_trading_bot_initialized", extra={"extra": {
            "session_id": self.session_id,
            "symbol": self.config['symbol'],
            "timeframe": self.config['timeframe'],
            "initial_capital": self.config['initial_capital']
        }})

    async def run(self) -> None:
        """Run the async paper trading bot"""
        if not self.scheduler or not self.client:
            raise RuntimeError("Bot not properly initialized")
        
        self.running = True
        self.logger.info("starting_async_paper_trading_bot")
        
        try:
            # Start scheduler
            await self.scheduler.start()

            # Start integrated health monitoring
            if self.integrated_health_monitor:
                await self.integrated_health_monitor.start()
            health_task = asyncio.create_task(self._run_health_monitoring())

            # Start data streaming and processing
            data_task = asyncio.create_task(self._run_data_pipeline())

            # Wait for either task to complete (or fail)
            done, pending = await asyncio.wait(
                [health_task, data_task],
                return_when=asyncio.FIRST_EXCEPTION
            )

            # Cancel pending tasks
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

            # Check if any task failed
            for task in done:
                if task.exception():
                    raise task.exception()

        except Exception as e:
            self.logger.error("bot_run_error", extra={"extra": {"error": str(e)}}, exc_info=True)
            await self._handle_critical_error(e)
            raise
        finally:
            await self.shutdown()

    async def shutdown(self) -> None:
        """Graceful shutdown with proper resource cleanup"""
        if not self.running:
            return

        self.logger.info("shutting_down_async_paper_trading_bot")
        self.running = False
        self.shutdown_event.set()

        try:
            # Stop scheduler
            if self.scheduler:
                await self.scheduler.stop()

            # Clean up bar processor resources
            if self.bar_processor:
                self.bar_processor.cleanup()

            # Stop integrated health monitoring
            if self.integrated_health_monitor:
                await self.integrated_health_monitor.stop()

            # Stop production monitoring
            if self.monitor:
                self.monitor.stop()

            # Stop alert system components
            if self.performance_scheduler:
                await self.performance_scheduler.stop_scheduler()

            if self.error_monitor:
                self.error_monitor.stop()

            # Close database connection
            if self.db:
                self.db.close()

            # Shutdown connection pool
            shutdown_connection_pool()

            self.logger.info("async_paper_trading_bot_shutdown_complete")

        except Exception as e:
            self.logger.error("shutdown_error", extra={"extra": {
                "error": str(e)
            }}, exc_info=True)

    async def _run_data_pipeline(self) -> None:
        """Run the data streaming and bar processing pipeline"""
        events = self.client.stream()

        try:
            for bar in self.aggregator.process(events):
                if self.shutdown_event.is_set():
                    break

                # Process bar through scheduler
                start_time = time.time()
                result = await self.scheduler.process_bar(bar)
                processing_time = time.time() - start_time

                # Record performance metrics with error handling
                try:
                    if self.monitor:
                        self.monitor.record_business_metric("bar_processing_time", processing_time)
                        self.monitor.record_business_metric("bars_processed_total", 1)
                except Exception as metric_error:
                    self.logger.warning(f"Failed to record metrics: {metric_error}")

                if not result.success:
                    try:
                        if self.monitor:
                            self.monitor.record_business_metric("bar_processing_errors", 1)
                    except Exception as metric_error:
                        self.logger.warning(f"Failed to record error metrics: {metric_error}")
                    await self._handle_processing_error(result)
                else:
                    # Reset error count on successful processing
                    if self.error_count > 0:
                        self.error_count = max(0, self.error_count - 1)

        except Exception as e:
            self.logger.error("data_pipeline_error", extra={"extra": {"error": str(e)}}, exc_info=True)
            await self._handle_critical_error(e)
            raise

    async def _run_health_monitoring(self) -> None:
        """Run periodic health monitoring"""
        health_check_interval = 300  # 5 minutes

        while not self.shutdown_event.is_set():
            try:
                await asyncio.sleep(health_check_interval)

                if self.shutdown_event.is_set():
                    break

                # Run health checks
                health_results = self.health_checker.check_all()
                overall_status = self.health_checker.get_overall_health(health_results)

                # Log health status
                self.logger.info("health_check_completed", extra={"extra": {
                    "overall_status": overall_status,  # overall_status is already a string
                    "check_count": len(health_results)
                }})

                # Handle critical health issues
                critical_checks = [
                    name for name, result in health_results.items()
                    if result.status.value == "critical"
                ]

                if critical_checks:
                    self.logger.error("critical_health_issues", extra={"extra": {
                        "critical_checks": critical_checks
                    }})

                    # Consider shutdown if too many critical issues
                    if len(critical_checks) >= 2:
                        self.logger.error("multiple_critical_health_issues_shutdown_initiated")
                        self.shutdown_event.set()
                        break

            except Exception as e:
                self.logger.error("health_monitoring_error", extra={"extra": {"error": str(e)}}, exc_info=True)
                # Don't break the health monitoring loop for non-critical errors
                await asyncio.sleep(60)  # Wait 1 minute before retrying

    async def _handle_processing_error(self, result) -> None:
        """Handle bar processing errors with exponential backoff and rate limiting"""
        self.error_count += 1
        current_time = datetime.now(timezone.utc)

        # Reset error count if it's been more than an hour
        if (self.last_error_time and
            (current_time - self.last_error_time).total_seconds() > 3600):
            self.error_count = 1

        self.last_error_time = current_time

        self.logger.error("bar_processing_failed", extra={"extra": {
            "bar_key": result.bar_key,
            "error": result.error_message,
            "error_count": self.error_count
        }})

        # Implement exponential backoff for transient errors
        if self.error_count <= 3:
            backoff_delay = min(2 ** (self.error_count - 1), 30)  # Max 30 seconds
            self.logger.info("applying_backoff_delay", extra={"extra": {
                "delay_seconds": backoff_delay,
                "error_count": self.error_count
            }})
            await asyncio.sleep(backoff_delay)

        # Shutdown if too many errors
        if self.error_count >= self.max_errors_per_hour:
            self.logger.error("too_many_errors_shutdown_initiated", extra={"extra": {
                "error_count": self.error_count,
                "max_errors": self.max_errors_per_hour
            }})
            self.shutdown_event.set()

    async def _handle_critical_error(self, error: Exception) -> None:
        """Handle critical system errors"""
        self.logger.error("critical_system_error", extra={"extra": {
            "error_type": type(error).__name__,
            "error_message": str(error)
        }}, exc_info=True)

        # Attempt to save current state before shutdown
        try:
            if self.bar_processor:
                portfolio_state = self.bar_processor.get_portfolio_state()
                self.logger.info("saving_portfolio_state_on_error", extra={"extra": portfolio_state})
        except Exception as save_error:
            self.logger.error("failed_to_save_state_on_error", extra={"extra": {
                "save_error": str(save_error)
            }})

        self.shutdown_event.set()

    def _load_config(self) -> dict:
        """Load and validate configuration from YAML file"""
        try:
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)

            # Validate required configuration fields
            self._validate_config(config)
            return config

        except FileNotFoundError:
            raise RuntimeError(f"Configuration file not found: {self.config_path}")
        except yaml.YAMLError as e:
            raise RuntimeError(f"Invalid YAML configuration: {e}")

    def _validate_config(self, config: dict) -> None:
        """Validate configuration structure and required fields"""
        required_fields = {
            'database': {'path'},
            'symbol': str,
            'timeframe': str,
            'initial_capital': (int, float),
            'risk': {'kelly_fraction'},
            'execution': {'slippage_bps', 'fee_bps'}
        }

        for field, field_type in required_fields.items():
            if field not in config:
                raise ValueError(f"Missing required configuration field: {field}")

            if isinstance(field_type, set):
                # Nested configuration validation
                if not isinstance(config[field], dict):
                    raise ValueError(f"Configuration field '{field}' must be a dictionary")

                for subfield in field_type:
                    if subfield not in config[field]:
                        raise ValueError(f"Missing required configuration field: {field}.{subfield}")

            elif isinstance(field_type, tuple):
                # Type validation for multiple allowed types
                if not isinstance(config[field], field_type):
                    raise ValueError(f"Configuration field '{field}' must be of type {field_type}")

            elif field_type == str:
                if not isinstance(config[field], str) or not config[field].strip():
                    raise ValueError(f"Configuration field '{field}' must be a non-empty string")

        # Validate specific value ranges
        if config['risk']['kelly_fraction'] <= 0 or config['risk']['kelly_fraction'] > 1:
            raise ValueError("kelly_fraction must be between 0 and 1")

        if config['initial_capital'] <= 0:
            raise ValueError("initial_capital must be positive")

        # Additional validation using environment manager
        env_manager = get_environment_manager()
        validation_result = env_manager.validate_configuration()

        if validation_result['status'] == 'invalid':
            self.logger.warning("environment_configuration_issues", extra={"extra": {
                "issues": validation_result['issues'],
                "warnings": validation_result.get('warnings', []),
                "session_id": self.session_id
            }})

        self.logger.info("configuration_validated", extra={"extra": {
            "symbol": config['symbol'],
            "timeframe": config['timeframe'],
            "initial_capital": config['initial_capital'],
            "session_id": self.session_id
        }})

    async def _initialize_database(self) -> None:
        """Initialize database and repositories with retry logic"""
        db_path = self.config['database']['path']
        max_retries = 3
        retry_delay = 1.0

        for attempt in range(max_retries):
            try:
                self._ensure_schema(db_path)
                self.db = DatabaseManager(db_path).connect()

                # Test database connectivity
                self._test_database_connection()

                self.logger.info("database_initialized", extra={"extra": {
                    "db_path": db_path,
                    "attempt": attempt + 1
                }})
                return

            except Exception as e:
                self.logger.warning("database_initialization_failed", extra={"extra": {
                    "attempt": attempt + 1,
                    "max_retries": max_retries,
                    "error": str(e)
                }})

                if attempt == max_retries - 1:
                    raise RuntimeError(f"Failed to initialize database after {max_retries} attempts: {e}")

                await asyncio.sleep(retry_delay * (2 ** attempt))  # Exponential backoff

    def _test_database_connection(self) -> None:
        """Test database connection and basic operations"""
        try:
            # Test basic query
            cursor = self.db.cursor()
            cursor.execute("SELECT COUNT(*) FROM bars")
            cursor.fetchone()

            # Test write capability
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute("SELECT 1")
            cursor.execute("ROLLBACK")

        except Exception as e:
            raise RuntimeError(f"Database connection test failed: {e}")

    def _ensure_schema(self, db_path: str) -> None:
        """Ensure database schema is created"""
        import sqlite3
        schema_sql = SCHEMA_PATH.read_text(encoding='utf-8')
        conn = sqlite3.connect(db_path)
        try:
            conn.executescript(schema_sql)
            conn.commit()
        finally:
            conn.close()

    async def _initialize_trading_components(self) -> None:
        """Initialize trading stack components"""
        # Initialize repositories
        bars_repo = BarsRepository(self.db)
        exec_repo = ExecutionsRepository(self.db)
        sig_repo = SignalsRepository(self.db)
        ord_repo = OrdersRepository(self.db)
        fill_repo = FillsRepository(self.db)
        pos_repo = PositionsRepository(self.db)
        port_repo = PortfolioRepository(self.db)
        
        # Initialize signal processor with model inference
        use_model_inference = self.config.get('use_model_inference', True)
        model_configs = self.config.get('model_configs', None)
        risk_config = {
            'max_daily_loss': self.config.get('risk', {}).get('max_daily_loss', 0.05),
            'use_kelly_criterion': self.config.get('risk', {}).get('use_kelly', True),
            'max_leverage': self.config.get('risk', {}).get('max_leverage', 2.0)
        }
        
        signal_proc = SignalProcessor(
            kelly_fraction=self.config['risk']['kelly_fraction'],
            use_model_inference=use_model_inference,
            model_configs=model_configs,
            risk_config=risk_config
        )
        
        # Initialize execution and portfolio components
        executor = PaperExecution(
            slippage_bps=self.config['execution']['slippage_bps'],
            fee_bps=self.config['execution']['fee_bps']
        )
        portfolio = PaperPortfolio(initial_cash=self.config['initial_capital'])
        accounting = PaperAccounting(
            initial_capital=self.config['initial_capital'],
            alert_manager=self.alert_manager
        )
        
        # Create bar processor
        self.bar_processor = BarProcessor(
            bars_repo=bars_repo,
            exec_repo=exec_repo,
            sig_repo=sig_repo,
            ord_repo=ord_repo,
            fill_repo=fill_repo,
            pos_repo=pos_repo,
            port_repo=port_repo,
            signal_processor=signal_proc,
            executor=executor,
            portfolio=portfolio,
            accounting=accounting,
            symbol=self.config['symbol']
        )
        
        self.logger.info("trading_components_initialized", extra={"extra": {
            "use_model_inference": use_model_inference,
            "kelly_fraction": self.config['risk']['kelly_fraction'],
            "initial_capital": self.config['initial_capital']
        }})

    async def _initialize_data_pipeline(self, **kwargs) -> None:
        """Initialize data streaming and aggregation"""
        symbol = self.config['symbol']
        timeframe = self.config['timeframe']
        
        # Initialize bar aggregator
        self.aggregator = BarAggregator(timeframe=timeframe)
        
        # Initialize data client (replay or live)
        use_replay = kwargs.get('use_replay', True)
        
        if use_replay:
            # Replay mode for testing - handle None values properly
            duration_minutes = kwargs.get('duration_minutes') or 4*60 + 5
            start_price = kwargs.get('start_price') or 50000.0
            step = kwargs.get('step') or 5.0
            start_time_utc = kwargs.get('start_time_utc') or "2024-01-01T00:00:00+00:00"
            
            self.client = ReplayMarketDataProvider(
                symbol=symbol,
                duration_minutes=duration_minutes,
                start_price=start_price,
                step=step,
                start_time_utc=start_time_utc
            )
        else:
            # Live WebSocket mode - use centralized environment management
            env_manager = get_environment_manager()
            api_key = env_manager.get_value("data.api_key", "")

            # Fallback to direct environment variable if not in config
            if not api_key:
                import os
                api_key = os.getenv("TWELVE_DATA_API_KEY", "")

            if not api_key:
                self.logger.warning("TWELVE_DATA_API_KEY missing; WS may fall back to REST polling")

            self.client = RealTimeClient(api_key=api_key)
            self.client.subscribe([symbol])

    async def _initialize_scheduler(self) -> None:
        """Initialize the trading scheduler"""
        self.scheduler = TradingScheduler(
            on_bar_close=self.bar_processor.process_bar,
            max_concurrent_bars=1,  # Process bars sequentially for paper trading
            processing_timeout_seconds=30.0,
            enable_health_checks=True,
            alert_manager=self.alert_manager
        )

    async def _initialize_alert_system(self) -> None:
        """Initialize the alert system components"""
        try:
            # Load alert configuration
            alert_config = load_alert_config('config/alert_config.yaml')

            # Initialize AlertManager
            self.alert_manager = AlertManager(alert_config['alerts'])

            # Initialize ErrorMonitor
            error_config = alert_config['alerts'].get('error_alerts', {})
            if error_config.get('enabled', True):
                self.error_monitor = ErrorMonitor(self.alert_manager, error_config)
                self.error_monitor.start()

            self.logger.info("alert_system_initialized", extra={"extra": {
                "email_enabled": self.alert_manager.email_service is not None,
                "sms_enabled": self.alert_manager.sms_service is not None,
                "error_monitor_enabled": self.error_monitor is not None
            }})

        except Exception as e:
            self.logger.warning("alert_system_initialization_failed", extra={"extra": {
                "error": str(e)
            }})
            # Continue without alerts rather than failing startup
            self.alert_manager = None
            self.error_monitor = None

    async def _initialize_health_checker(self) -> None:
        """Initialize the health monitoring system"""
        db_path = self.config.get('database', {}).get('path')

        # Get alert configuration for health checks
        alert_config = None
        if self.alert_manager:
            alert_config = self.alert_manager.config.get('error_alerts', {})

        # Get health configuration from config file
        health_config = self.config.get('health', {})

        self.health_checker = HealthChecker(
            db_path=db_path,
            min_free_disk_gb=health_config.get('min_free_disk_gb', 50.0),  # Default to 50GB
            max_bar_age_minutes=health_config.get('max_bar_age_minutes', 300),  # 5 hours (4h bar + 1h buffer)
            max_cpu_percent=health_config.get('max_cpu_percent', 80.0),
            max_memory_percent=health_config.get('max_memory_percent', 80.0)
        )

        # Initialize integrated health monitor with alert integration
        check_interval = health_config.get('check_interval_seconds', 300)  # 5 minutes
        self.integrated_health_monitor = IntegratedHealthMonitor(
            health_checker=self.health_checker,
            alert_manager=self.alert_manager,
            check_interval=check_interval,
            alert_config=alert_config
        )

    async def _initialize_production_monitoring(self) -> None:
        """Initialize production monitoring and metrics collection"""
        monitor_config = {
            "retention_hours": 24,
            "collection_interval": 30,
            "webhook_url": self.monitoring_config.alert_webhook_url
        }

        self.monitor = get_production_monitor(monitor_config)
        self.monitor.start()

        self.logger.info("production_monitoring_initialized", extra={"extra": {
            "retention_hours": monitor_config["retention_hours"],
            "collection_interval": monitor_config["collection_interval"],
            "webhook_enabled": bool(monitor_config["webhook_url"])
        }})

        # Run initial health check
        try:
            health_results = self.health_checker.check_all()
            overall_status = self.health_checker.get_overall_health(health_results)

            self.logger.info("initial_health_check", extra={"extra": {
                "overall_status": overall_status,  # overall_status is already a string
                "check_results": {
                    name: result.status.value
                    for name, result in health_results.items()
                }
            }})

            # Warn about critical issues but don't prevent startup
            critical_checks = [
                name for name, result in health_results.items()
                if result.status.value == "critical"
            ]

            if critical_checks:
                self.logger.warning("startup_with_critical_health_issues", extra={"extra": {
                    "critical_checks": critical_checks
                }})

        except Exception as e:
            self.logger.warning("initial_health_check_failed", extra={"extra": {
                "error": str(e)
            }})

    async def _initialize_performance_scheduler(self) -> None:
        """Initialize the performance scheduler for automated summaries"""
        if not self.alert_manager or not self.bar_processor:
            self.logger.info("performance_scheduler_skipped", extra={"extra": {
                "reason": "alert_manager or bar_processor not available"
            }})
            return

        try:
            # Get the accounting component from the bar processor
            accounting = self.bar_processor.accounting

            # Initialize performance scheduler
            perf_config = self.alert_manager.config.get('performance_alerts', {})
            if perf_config.get('enabled', True):
                self.performance_scheduler = PerformanceScheduler(
                    self.alert_manager,
                    accounting,
                    config=perf_config
                )

                # Start the scheduler
                scheduler_started = await self.performance_scheduler.start_scheduler()

                self.logger.info("performance_scheduler_initialized", extra={"extra": {
                    "scheduler_started": scheduler_started,
                    "daily_summary_time": perf_config.get('daily_summary_time', '23:59'),
                    "weekly_summary_day": perf_config.get('weekly_summary_day', 'sunday')
                }})
            else:
                self.logger.info("performance_scheduler_disabled")

        except Exception as e:
            self.logger.warning("performance_scheduler_initialization_failed", extra={"extra": {
                "error": str(e)
            }})
            self.performance_scheduler = None

    async def _perform_state_recovery(self) -> None:
        """Perform system state recovery after restart"""
        if not self.bar_processor:
            self.logger.warning("cannot_perform_recovery_no_bar_processor")
            return

        self.logger.info("performing_state_recovery")

        try:
            # Attempt to recover state
            recovery_successful = self.bar_processor.recover_state()

            if recovery_successful:
                self.logger.info("state_recovery_successful")
            else:
                self.logger.warning("state_recovery_failed_using_defaults")

        except Exception as e:
            self.logger.error("state_recovery_error", extra={"extra": {
                "error": str(e)
            }}, exc_info=True)


async def main():
    """Main entry point for async paper trading bot"""
    parser = argparse.ArgumentParser(description="Async Paper Trading Bot")
    parser.add_argument("--duration-minutes", type=int, default=None, help="Replay duration in minutes")
    parser.add_argument("--start-price", type=float, default=None, help="Replay start price")
    parser.add_argument("--step", type=float, default=None, help="Replay price step per minute")
    parser.add_argument("--start-time-utc", type=str, default=None, help="Replay start time ISO (UTC)")
    parser.add_argument("--live", action="store_true", help="Use live WebSocket client instead of replay")
    args = parser.parse_args()
    
    # Create bot instance
    bot = AsyncPaperTradingBot()
    
    # Setup signal handlers for graceful shutdown
    def signal_handler(signum, frame):
        """Handle shutdown signals gracefully"""
        signal_name = signal.Signals(signum).name
        print(f"\nReceived {signal_name} signal, initiating graceful shutdown...")

        # Create shutdown task in the event loop
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(bot.shutdown())
        else:
            # If loop is not running, set shutdown event directly
            bot.shutdown_event.set()

    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Initialize with command line arguments
        await bot.initialize(
            duration_minutes=args.duration_minutes,
            start_price=args.start_price,
            step=args.step,
            start_time_utc=args.start_time_utc,
            use_replay=not args.live
        )
        
        # Run the bot
        await bot.run()
        
    except KeyboardInterrupt:
        print("\nReceived interrupt signal, shutting down...")
    except Exception as e:
        print(f"Bot failed with error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
