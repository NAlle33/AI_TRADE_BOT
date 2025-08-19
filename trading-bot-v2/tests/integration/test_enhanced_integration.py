"""
Enhanced Integration Tests for Paper Trading System.

Tests database integration, health monitoring, configuration validation,
and system recovery scenarios.
"""
from __future__ import annotations

import pytest
import tempfile
import sqlite3
import yaml
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch

# Import system components
from database.database_manager import DatabaseManager
from database.repositories.bars_repository import BarsRepository
from database.repositories.signals_repository import SignalsRepository
from database.repositories.orders_repository import OrdersRepository
from database.repositories.fills_repository import FillsRepository
from database.repositories.positions_repository import PositionsRepository
from database.repositories.portfolio_repository import PortfolioRepository
from database.repositories.performance_repository import PerformanceRepository
from database.repositories.executions_repository import ExecutionsRepository

from utils.health.checks import HealthChecker
from utils.recovery.recovery_manager import RecoveryManager
from utils.logging.trade_logger import get_logger
from trading.paper_portfolio import PaperPortfolio
from trading.paper_accounting import PaperAccounting


class TestEnhancedIntegration:
    """Enhanced integration tests for system components."""
    
    @pytest.fixture
    def temp_db(self):
        """Create temporary database with full schema."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        conn = sqlite3.connect(db_path)
        with open('trading-bot-v2/database/schema.sql', 'r') as schema_file:
            conn.executescript(schema_file.read())
        conn.close()
        
        yield db_path
        Path(db_path).unlink(missing_ok=True)
    
    @pytest.fixture
    def test_config(self, temp_db):
        """Create comprehensive test configuration."""
        return {
            'database': {'path': temp_db},
            'symbol': 'BTCUSD',
            'timeframe': '4h',
            'initial_capital': 10000.0,
            'execution': {
                'slippage_bps': 1.0,
                'fee_bps': 2.0,
                'market_impact_factor': 0.1
            },
            'risk': {
                'kelly_fraction': 0.1,
                'max_daily_loss': 0.05,
                'use_kelly': True,
                'max_leverage': 2.0,
                'var_confidence': 0.95
            },
            'use_model_inference': False,
            'health_check': {
                'enabled': True,
                'check_interval_seconds': 60,
                'max_bar_age_hours': 8
            }
        }
    
    def test_database_integration_full_workflow(self, temp_db):
        """Test complete database integration with all repositories."""
        
        db = DatabaseManager(temp_db).connect()
        
        # Initialize all repositories
        bars_repo = BarsRepository(db)
        signals_repo = SignalsRepository(db)
        orders_repo = OrdersRepository(db)
        fills_repo = FillsRepository(db)
        positions_repo = PositionsRepository(db)
        portfolio_repo = PortfolioRepository(db)
        performance_repo = PerformanceRepository(db)
        executions_repo = ExecutionsRepository(db)
        
        # Test complete workflow
        
        # 1. Insert bar
        bar = {
            'symbol': 'BTCUSD',
            'timeframe': '4h',
            'open': 50000.0,
            'high': 51000.0,
            'low': 49000.0,
            'close': 50500.0,
            'volume': 100.0,
            'end_time_utc': '2024-01-01T04:00:00+00:00'
        }
        bar_id = bars_repo.insert(bar)
        assert bar_id is not None
        
        # 2. Insert signal
        signal_id = signals_repo.insert(
            bar_id=bar_id,
            signal_type='LONG',
            confidence=0.75,
            model_output_json='{"momentum": 0.05}',
            created_at_utc=datetime.now(timezone.utc).isoformat()
        )
        assert signal_id is not None
        
        # 3. Insert order
        order_id = orders_repo.insert(
            signal_id=signal_id,
            symbol='BTCUSD',
            side='BUY',
            qty=1.0,
            price=50500.0,
            status='FILLED',
            created_at_utc=datetime.now(timezone.utc).isoformat()
        )
        assert order_id is not None
        
        # 4. Insert fill
        fill_id = fills_repo.insert(
            order_id=order_id,
            qty=1.0,
            price=50500.0,
            fee=10.0,
            created_at_utc=datetime.now(timezone.utc).isoformat()
        )
        assert fill_id is not None
        
        # 5. Update position
        positions_repo.upsert_position('BTCUSD', 1.0, 50500.0)
        position = positions_repo.get_position('BTCUSD')
        assert position is not None
        assert position['qty'] == 1.0
        
        # 6. Insert portfolio snapshot
        portfolio_id = portfolio_repo.insert_snapshot(
            bar_id=bar_id,
            total_value=10000.0,
            cash=9489.5,  # 10000 - 50500 - 10 (fee)
            unrealized_pnl=0.0,
            exposure=50500.0,
            created_at_utc=datetime.now(timezone.utc).isoformat()
        )
        assert portfolio_id is not None
        
        # 7. Insert performance metrics
        perf_id = performance_repo.insert_metrics(
            bar_id=bar_id,
            total_return=0.0,
            sharpe_ratio=0.0,
            max_drawdown=0.0,
            var_95=0.0,
            created_at_utc=datetime.now(timezone.utc).isoformat()
        )
        assert perf_id is not None
        
        # 8. Mark execution complete
        executions_repo.mark_executed('BTCUSD', '4h', '2024-01-01T04:00:00+00:00', signal_id)
        assert executions_repo.already_executed('BTCUSD', '4h', '2024-01-01T04:00:00+00:00')
        
        # Verify data integrity with joins
        result = db.execute("""
            SELECT b.symbol, s.signal_type, o.side, f.qty, f.price
            FROM bars b
            JOIN signals s ON b.id = s.bar_id
            JOIN orders o ON s.id = o.signal_id
            JOIN fills f ON o.id = f.order_id
            WHERE b.symbol = 'BTCUSD'
        """).fetchone()
        
        assert result is not None
        assert result[0] == 'BTCUSD'
        assert result[1] == 'LONG'
        assert result[2] == 'BUY'
        assert result[3] == 1.0
        assert result[4] == 50500.0
        
        db.close()
    
    def test_health_monitoring_integration(self, temp_db, test_config):
        """Test health monitoring system integration."""
        
        # Create health checker
        health_checker = HealthChecker(
            db_path=temp_db,
            config=test_config.get('health_check', {})
        )
        
        # Test database health check
        db_health = health_checker.check_database_health()
        assert db_health['status'] == 'healthy'
        assert 'connection' in db_health
        assert 'disk_space' in db_health
        
        # Test system health check
        system_health = health_checker.check_system_health()
        assert system_health['status'] in ['healthy', 'warning']
        assert 'cpu_percent' in system_health
        assert 'memory_percent' in system_health
        
        # Test data freshness check (should fail with empty DB)
        data_health = health_checker.check_data_freshness()
        assert data_health['status'] == 'unhealthy'  # No recent data
        
        # Add recent data and recheck
        db = DatabaseManager(temp_db).connect()
        bars_repo = BarsRepository(db)
        
        recent_bar = {
            'symbol': 'BTCUSD',
            'timeframe': '4h',
            'open': 50000.0,
            'high': 51000.0,
            'low': 49000.0,
            'close': 50500.0,
            'volume': 100.0,
            'end_time_utc': datetime.now(timezone.utc).isoformat()
        }
        bars_repo.insert(recent_bar)
        db.close()
        
        # Recheck data freshness
        data_health = health_checker.check_data_freshness()
        assert data_health['status'] == 'healthy'
        
        # Test comprehensive health check
        overall_health = health_checker.comprehensive_health_check()
        assert 'database' in overall_health
        assert 'system' in overall_health
        assert 'data_freshness' in overall_health
        assert overall_health['overall_status'] in ['healthy', 'warning', 'unhealthy']
    
    def test_configuration_validation(self, temp_db):
        """Test configuration validation and error handling."""
        
        # Test valid configuration
        valid_config = {
            'database': {'path': temp_db},
            'symbol': 'BTCUSD',
            'timeframe': '4h',
            'initial_capital': 10000.0,
            'execution': {'slippage_bps': 1.0, 'fee_bps': 2.0},
            'risk': {'kelly_fraction': 0.1, 'max_daily_loss': 0.05}
        }
        
        # Save valid config
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml.dump(valid_config, f)
            valid_config_path = f.name
        
        try:
            # Test loading valid config
            with open(valid_config_path, 'r') as f:
                loaded_config = yaml.safe_load(f)
            
            assert loaded_config['symbol'] == 'BTCUSD'
            assert loaded_config['initial_capital'] == 10000.0
            
            # Test invalid configurations
            invalid_configs = [
                # Missing required fields
                {'symbol': 'BTCUSD'},
                # Invalid values
                {'symbol': 'BTCUSD', 'initial_capital': -1000},
                {'symbol': 'BTCUSD', 'initial_capital': 10000, 'risk': {'kelly_fraction': 2.0}},  # > 1.0
            ]
            
            for invalid_config in invalid_configs:
                with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
                    yaml.dump(invalid_config, f)
                    invalid_config_path = f.name
                
                try:
                    # Configuration validation would happen in the actual bot initialization
                    # Here we just test that we can detect invalid configs
                    with open(invalid_config_path, 'r') as f:
                        config = yaml.safe_load(f)
                    
                    # Test specific validation rules
                    if 'initial_capital' in config and config['initial_capital'] <= 0:
                        assert False, "Should detect negative initial capital"
                    
                    if 'risk' in config and 'kelly_fraction' in config['risk']:
                        if config['risk']['kelly_fraction'] > 1.0:
                            assert False, "Should detect invalid Kelly fraction"
                
                finally:
                    Path(invalid_config_path).unlink(missing_ok=True)
        
        finally:
            Path(valid_config_path).unlink(missing_ok=True)
    
    def test_recovery_system_integration(self, temp_db):
        """Test system recovery and state restoration."""
        
        recovery_manager = RecoveryManager(db_path=temp_db)
        
        # Test state persistence
        test_state = {
            'last_processed_bar': '2024-01-01T04:00:00+00:00',
            'portfolio_value': 10500.0,
            'active_positions': {'BTCUSD': 1.0},
            'processing_status': 'running'
        }
        
        # Save state
        recovery_manager.save_state('paper_trading_bot', test_state)
        
        # Restore state
        restored_state = recovery_manager.restore_state('paper_trading_bot')
        assert restored_state is not None
        assert restored_state['last_processed_bar'] == test_state['last_processed_bar']
        assert restored_state['portfolio_value'] == test_state['portfolio_value']
        
        # Test recovery from partial state
        partial_state = {'last_processed_bar': '2024-01-01T08:00:00+00:00'}
        recovery_manager.save_state('paper_trading_bot', partial_state)
        
        restored_partial = recovery_manager.restore_state('paper_trading_bot')
        assert restored_partial['last_processed_bar'] == '2024-01-01T08:00:00+00:00'
        
        # Test recovery with missing state
        missing_state = recovery_manager.restore_state('nonexistent_component')
        assert missing_state is None
    
    def test_portfolio_accounting_integration(self, temp_db):
        """Test portfolio and accounting system integration."""
        
        # Initialize portfolio and accounting
        portfolio = PaperPortfolio(initial_cash=10000.0)
        accounting = PaperAccounting()
        
        # Test position management
        portfolio.open_or_add('BTCUSD', 1.0, 50000.0)
        portfolio.withdraw(50000.0)  # Pay for position
        
        assert portfolio.state.cash == 10000.0 - 50000.0
        assert portfolio.state.positions['BTCUSD']['qty'] == 1.0
        
        # Test mark-to-market
        current_prices = {'BTCUSD': 51000.0}  # Price increased
        unrealized_pnl = accounting.mark_to_market(portfolio.state.positions, current_prices)
        
        assert unrealized_pnl == 1000.0  # 1.0 * (51000 - 50000)
        
        # Test portfolio value calculation
        total_value = portfolio.state.cash + unrealized_pnl
        assert total_value == 11000.0  # 10000 initial + 1000 unrealized gain
        
        # Test position closing
        portfolio.reduce_or_close('BTCUSD', 0.5)  # Close half
        portfolio.deposit(0.5 * 51000.0)  # Receive proceeds
        
        assert portfolio.state.positions['BTCUSD']['qty'] == 0.5
        assert portfolio.state.cash == 10000.0 - 50000.0 + 25500.0
        
        # Test performance metrics
        returns = [0.01, 0.02, -0.005, 0.015, -0.01]  # Sample returns
        sharpe = accounting.calculate_sharpe_ratio(returns)
        sortino = accounting.calculate_sortino_ratio(returns)
        max_dd = accounting.calculate_max_drawdown([10000, 10100, 10302, 10250, 10404, 10300])
        
        assert isinstance(sharpe, float)
        assert isinstance(sortino, float)
        assert isinstance(max_dd, float)
        assert max_dd >= 0  # Max drawdown should be positive
    
    def test_logging_integration(self, temp_db):
        """Test logging system integration."""
        
        logger = get_logger()
        
        # Test structured logging
        test_data = {
            'symbol': 'BTCUSD',
            'signal_type': 'LONG',
            'confidence': 0.75,
            'portfolio_value': 10500.0
        }
        
        # Test different log levels
        logger.info("test_info_message", extra={"extra": test_data})
        logger.warning("test_warning_message", extra={"extra": test_data})
        logger.error("test_error_message", extra={"extra": test_data})
        
        # Test correlation ID generation
        import uuid
        correlation_id = str(uuid.uuid4())
        
        logger.info("correlated_message_1", extra={"extra": {
            "correlation_id": correlation_id,
            "step": "signal_generation"
        }})
        
        logger.info("correlated_message_2", extra={"extra": {
            "correlation_id": correlation_id,
            "step": "order_execution"
        }})
        
        # Test exception logging
        try:
            raise ValueError("Test exception for logging")
        except Exception as e:
            logger.error("exception_occurred", extra={"extra": {
                "error_type": type(e).__name__,
                "error_message": str(e)
            }}, exc_info=True)
        
        # Logging integration test passes if no exceptions are raised
        assert True
