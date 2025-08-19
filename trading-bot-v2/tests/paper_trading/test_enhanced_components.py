"""
Unit tests for enhanced paper trading components.
Tests the improved real-time features, execution engine, accounting, and decision engine.
"""
from __future__ import annotations

import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch

from trading.real_time_features import RealTimeFeatureEngine, get_feature_engine, compute_features
from trading.paper_execution import PaperExecution, OrderType, OrderStatus, ExecutionConfig
from trading.paper_accounting import PaperAccounting, PortfolioMetrics, PositionPnL
from trading.paper_decision_engine import PaperDecisionEngine, DecisionType, TradingDecision
from trading.signal_processor import Signal


class TestRealTimeFeatureEngine:
    """Test the enhanced real-time feature engine."""
    
    def test_initialization(self):
        """Test feature engine initialization."""
        engine = RealTimeFeatureEngine(sequence_length=50, max_history=100)
        
        assert engine.sequence_length == 50
        assert engine.max_history == 100
        assert len(engine.price_history) == 0
        assert len(engine.feature_cache) == 0
    
    def test_add_bar_basic(self):
        """Test adding bars to the feature engine."""
        engine = RealTimeFeatureEngine()
        
        bar = {
            'symbol': 'BTCUSD',
            'open': 50000.0,
            'high': 51000.0,
            'low': 49000.0,
            'close': 50500.0,
            'volume': 100.0,
            'end_time_utc': '2024-01-01T00:00:00+00:00'
        }
        
        engine.add_bar(bar)
        
        assert len(engine.price_history) == 1
        assert engine.price_history[0]['close'] == 50500.0
    
    def test_feature_computation_with_sufficient_history(self):
        """Test feature computation when enough history is available."""
        engine = RealTimeFeatureEngine()
        
        # Add 25 bars to trigger feature computation
        for i in range(25):
            bar = {
                'symbol': 'BTCUSD',
                'open': 50000.0 + i * 10,
                'high': 51000.0 + i * 10,
                'low': 49000.0 + i * 10,
                'close': 50500.0 + i * 10,
                'volume': 100.0,
                'end_time_utc': f'2024-01-01T{i:02d}:00:00+00:00'
            }
            engine.add_bar(bar)
        
        features = engine.get_current_features()
        
        # Should have computed features
        assert len(features) > 0
        assert 'sma_5' in features or 'momentum_10' in features
    
    def test_feature_sequence_generation(self):
        """Test sequence generation for model input."""
        engine = RealTimeFeatureEngine(sequence_length=10)
        
        # Add enough bars for sequence generation
        for i in range(30):
            bar = {
                'symbol': 'BTCUSD',
                'open': 50000.0 + i * 10,
                'high': 51000.0 + i * 10,
                'low': 49000.0 + i * 10,
                'close': 50500.0 + i * 10,
                'volume': 100.0,
                'end_time_utc': f'2024-01-01T{i:02d}:00:00+00:00'
            }
            engine.add_bar(bar)
        
        sequence = engine.get_feature_sequence()
        
        # Should return sequence when enough data
        if sequence is not None:
            assert sequence.shape[0] == 10  # sequence_length
            assert sequence.shape[1] > 0     # num_features
    
    def test_backward_compatibility(self):
        """Test backward compatibility function."""
        prices = [50000.0, 50100.0, 50200.0, 49900.0, 50300.0]
        features = compute_features(prices)
        
        assert 'momentum' in features
        assert 'price_change' in features
        assert isinstance(features['momentum'], float)


class TestEnhancedPaperExecution:
    """Test the enhanced paper execution engine."""
    
    def test_initialization(self):
        """Test execution engine initialization."""
        config = ExecutionConfig(base_slippage_bps=2.0, fee_bps=3.0)
        executor = PaperExecution(config=config)
        
        assert executor.config.base_slippage_bps == 2.0
        assert executor.config.fee_bps == 3.0
        assert len(executor.active_orders) == 0
    
    def test_market_order_execution(self):
        """Test basic market order execution."""
        executor = PaperExecution(slippage_bps=1.0, fee_bps=2.0)
        
        fill = executor.market_order('BTCUSD', 'BUY', 1.0, 50000.0)
        
        assert fill.order.symbol == 'BTCUSD'
        assert fill.order.side == 'BUY'
        assert fill.order.qty == 1.0
        assert fill.order.status == OrderStatus.FILLED
        assert fill.fill_price > 50000.0  # Should include slippage
        assert fill.fee > 0  # Should have fees
    
    def test_limit_order_placement(self):
        """Test limit order placement and execution."""
        executor = PaperExecution()
        
        # Place limit order above market (should not fill immediately)
        order = executor.limit_order('BTCUSD', 'BUY', 1.0, 49000.0, 50000.0)
        
        assert order.status == OrderStatus.PENDING
        assert order.order_id in executor.active_orders
        
        # Place limit order at market (should fill immediately)
        order2 = executor.limit_order('BTCUSD', 'BUY', 1.0, 50000.0, 50000.0)
        
        assert order2.status == OrderStatus.FILLED
    
    def test_twap_execution(self):
        """Test TWAP order execution."""
        executor = PaperExecution()
        
        fills = executor.twap_order('BTCUSD', 'BUY', 10.0, 50000.0, duration_ms=100.0)
        
        assert len(fills) >= 2  # Should be split into multiple fills
        total_qty = sum(fill.fill_qty for fill in fills)
        assert abs(total_qty - 10.0) < 0.01  # Should fill complete quantity
    
    def test_order_cancellation(self):
        """Test order cancellation."""
        executor = PaperExecution()
        
        order = executor.limit_order('BTCUSD', 'BUY', 1.0, 49000.0, 50000.0)
        order_id = order.order_id
        
        assert executor.cancel_order(order_id) == True
        assert order_id not in executor.active_orders
        assert executor.get_order_status(order_id) == OrderStatus.CANCELLED
    
    def test_execution_statistics(self):
        """Test execution statistics tracking."""
        executor = PaperExecution()
        
        # Execute some orders
        executor.market_order('BTCUSD', 'BUY', 1.0, 50000.0)
        executor.market_order('BTCUSD', 'SELL', 0.5, 50100.0)
        
        stats = executor.get_execution_stats()
        
        assert stats['total_fills'] == 2
        assert stats['total_volume'] == 1.5
        assert stats['total_fees'] > 0


class TestEnhancedPaperAccounting:
    """Test the enhanced paper accounting system."""
    
    def test_initialization(self):
        """Test accounting system initialization."""
        accounting = PaperAccounting(initial_capital=20000.0)
        
        assert accounting.initial_capital == 20000.0
        assert len(accounting.trade_history) == 0
        assert len(accounting.daily_returns) == 0
    
    def test_basic_mark_to_market(self):
        """Test basic mark-to-market calculation."""
        accounting = PaperAccounting()
        
        # Mock position object
        position = Mock()
        position.qty = 1.0
        position.avg_price = 50000.0
        
        positions = {'BTCUSD': position}
        prices = {'BTCUSD': 51000.0}
        
        unrealized_pnl = accounting.mark_to_market(positions, prices)
        
        assert unrealized_pnl == 1000.0  # (51000 - 50000) * 1.0
    
    def test_portfolio_metrics_calculation(self):
        """Test comprehensive portfolio metrics calculation."""
        accounting = PaperAccounting(initial_capital=10000.0)
        
        # Mock position
        position = Mock()
        position.qty = 1.0
        position.avg_price = 50000.0
        
        positions = {'BTCUSD': position}
        prices = {'BTCUSD': 51000.0}
        cash = 5000.0
        
        metrics = accounting.calculate_portfolio_metrics(positions, prices, cash)
        
        assert isinstance(metrics, PortfolioMetrics)
        assert metrics.cash == 5000.0
        assert metrics.unrealized_pnl == 1000.0
        assert metrics.total_value == 56000.0  # 5000 cash + 51000 position value
    
    def test_position_pnl_calculation(self):
        """Test detailed position P&L calculation."""
        accounting = PaperAccounting()
        
        # Mock position
        position = Mock()
        position.qty = 2.0
        position.avg_price = 50000.0
        
        positions = {'BTCUSD': position}
        prices = {'BTCUSD': 52000.0}
        
        position_pnls = accounting.calculate_position_pnl(positions, prices)
        
        assert len(position_pnls) == 1
        pnl = position_pnls[0]
        assert isinstance(pnl, PositionPnL)
        assert pnl.symbol == 'BTCUSD'
        assert pnl.unrealized_pnl == 4000.0  # (52000 - 50000) * 2.0
        assert pnl.pnl_percent == 4.0  # 4000 / 100000 * 100
    
    def test_trade_recording(self):
        """Test trade recording and performance tracking."""
        accounting = PaperAccounting()
        
        # Record some trades
        accounting.record_trade('BTCUSD', 'BUY', 1.0, 50000.0, fees=10.0, signal_type='LONG')
        accounting.record_trade('BTCUSD', 'SELL', 1.0, 51000.0, fees=10.0, signal_type='LONG')
        
        assert len(accounting.trade_history) == 2
        
        # Check signal performance
        signal_performance = accounting.get_signal_performance()
        assert 'LONG' in signal_performance
    
    def test_risk_metrics_calculation(self):
        """Test risk metrics calculation with sufficient data."""
        accounting = PaperAccounting()
        
        # Add some daily returns
        for i in range(50):
            accounting.daily_returns.append(0.01 * (1 if i % 2 == 0 else -1))
        
        sharpe = accounting._calculate_sharpe_ratio()
        sortino = accounting._calculate_sortino_ratio()
        volatility = accounting._calculate_volatility()
        
        assert sharpe is not None
        assert sortino is not None
        assert volatility is not None
        assert volatility > 0


class TestPaperDecisionEngine:
    """Test the paper decision engine."""
    
    def test_initialization(self):
        """Test decision engine initialization."""
        engine = PaperDecisionEngine(
            stop_loss_percent=0.03,
            take_profit_percent=0.06,
            max_position_size=0.15
        )
        
        assert engine.stop_loss_percent == 0.03
        assert engine.take_profit_percent == 0.06
        assert engine.max_position_size == 0.15
        assert len(engine.decision_history) == 0
    
    def test_entry_decision_making(self):
        """Test entry decision making."""
        engine = PaperDecisionEngine()
        
        # Create a mock signal
        signal = Signal(
            symbol='BTCUSD',
            signal_type='LONG',
            confidence=0.8,
            bar_end_time_utc='2024-01-01T00:00:00+00:00',
            position_size_fraction=0.1
        )
        
        current_positions = {}
        current_prices = {'BTCUSD': 50000.0}
        portfolio_value = 10000.0
        cash = 8000.0
        
        decision = engine.make_decision(signal, current_positions, current_prices, portfolio_value, cash)
        
        assert decision is not None
        assert decision.decision_type == DecisionType.ENTER_LONG
        assert decision.symbol == 'BTCUSD'
        assert decision.quantity > 0
        assert decision.stop_loss_price is not None
        assert decision.take_profit_price is not None
    
    def test_exit_decision_making(self):
        """Test exit decision making based on stop-loss."""
        engine = PaperDecisionEngine(stop_loss_percent=0.02)
        
        # Mock existing position
        position = Mock()
        position.qty = 1.0
        position.avg_price = 50000.0
        
        # Set up position tracking
        symbol = 'BTCUSD'
        engine.position_entries[symbol] = datetime.now(timezone.utc) - timedelta(hours=1)
        engine.position_stop_losses[symbol] = 49000.0  # 2% stop loss
        engine.position_take_profits[symbol] = 51000.0
        
        current_positions = {symbol: position}
        current_prices = {symbol: 48500.0}  # Below stop loss
        
        # Create dummy signal (won't be used for exit decision)
        signal = Signal(
            symbol=symbol,
            signal_type='LONG',
            confidence=0.5,
            bar_end_time_utc='2024-01-01T01:00:00+00:00'
        )
        
        decision = engine.make_decision(signal, current_positions, current_prices, 10000.0, 5000.0)
        
        assert decision is not None
        assert decision.decision_type == DecisionType.EXIT_LONG
        assert "Stop-loss triggered" in decision.rationale
    
    def test_portfolio_constraint_checking(self):
        """Test portfolio-level constraint checking."""
        engine = PaperDecisionEngine(max_portfolio_risk=0.05)
        
        # Mock large existing position (high risk)
        position = Mock()
        position.qty = 10.0
        position.avg_price = 50000.0
        
        current_positions = {'BTCUSD': position}
        portfolio_value = 10000.0
        cash = 1000.0  # Low cash
        
        # Should reject new positions due to constraints
        constraints_ok = engine._check_portfolio_constraints(portfolio_value, cash, current_positions)
        
        assert constraints_ok == False
    
    def test_decision_summary(self):
        """Test decision summary generation."""
        engine = PaperDecisionEngine()
        
        # Add some mock decisions
        for i in range(5):
            decision = TradingDecision(
                symbol='BTCUSD',
                decision_type=DecisionType.ENTER_LONG,
                quantity=1.0,
                confidence=0.8,
                rationale='Test decision',
                risk_score=0.3
            )
            engine.decision_history.append(decision)
        
        summary = engine.get_decision_summary()
        
        assert summary['total_decisions'] == 5
        assert summary['recent_decisions'] == 5
        assert 'ENTER_LONG' in summary['decision_breakdown']
        assert summary['average_confidence'] == 0.8


if __name__ == '__main__':
    pytest.main([__file__])
