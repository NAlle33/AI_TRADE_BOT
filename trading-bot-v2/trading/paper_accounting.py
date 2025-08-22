"""
Enhanced portfolio accounting with comprehensive P&L calculations, risk metrics, and performance attribution.
Provides authoritative valuation and analysis for paper trading portfolios.
Includes alert trigger detection for performance monitoring.
"""
from __future__ import annotations
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
from collections import defaultdict, deque
import logging
import asyncio

logger = logging.getLogger(__name__)

@dataclass
class PositionPnL:
    """P&L breakdown for a single position."""
    symbol: str
    quantity: float
    avg_price: float
    current_price: float
    market_value: float
    unrealized_pnl: float
    realized_pnl: float
    total_pnl: float
    pnl_percent: float

@dataclass
class PortfolioMetrics:
    """Comprehensive portfolio performance metrics."""
    total_value: float
    cash: float
    invested_value: float
    unrealized_pnl: float
    realized_pnl: float
    total_pnl: float
    total_return_percent: float

    # Risk metrics
    sharpe_ratio: Optional[float] = None
    sortino_ratio: Optional[float] = None
    max_drawdown: Optional[float] = None
    volatility: Optional[float] = None
    var_95: Optional[float] = None

    # Performance attribution
    best_position: Optional[str] = None
    worst_position: Optional[str] = None
    win_rate: Optional[float] = None

@dataclass
class TradeRecord:
    """Record of a completed trade for performance analysis."""
    symbol: str
    side: str  # BUY/SELL
    quantity: float
    price: float
    timestamp: datetime
    pnl: float = 0.0
    fees: float = 0.0
    signal_type: Optional[str] = None
    hold_duration: Optional[timedelta] = None

class PaperAccounting:
    """
    Enhanced portfolio accounting system with comprehensive P&L tracking,
    risk metrics calculation, performance attribution, and alert trigger detection.
    """

    def __init__(self, initial_capital: float = 10000.0, alert_manager=None):
        """
        Initialize accounting system.

        Args:
            initial_capital: Starting portfolio value
            alert_manager: Optional AlertManager instance for performance alerts
        """
        self.initial_capital = initial_capital
        self.alert_manager = alert_manager

        # Trade and P&L tracking
        self.trade_history: List[TradeRecord] = []
        self.daily_returns: deque = deque(maxlen=252)  # 1 year of daily returns
        self.portfolio_values: deque = deque(maxlen=252)  # 1 year of portfolio values

        # Performance attribution
        self.position_pnl_history: Dict[str, List[float]] = defaultdict(list)
        self.signal_performance: Dict[str, List[float]] = defaultdict(list)

        # Risk tracking
        self.drawdown_history: deque = deque(maxlen=252)
        self.peak_value = initial_capital

        # Alert tracking
        self.last_alert_date = None
        self.last_performance_metrics = None
        self._pending_alerts = []

        logger.info(f"PaperAccounting initialized with capital: ${initial_capital:,.2f}, "
                   f"alerts enabled: {alert_manager is not None}")

    def mark_to_market(self, positions: Dict[str, Any], prices: Dict[str, float]) -> float:
        """
        Calculate total unrealized P&L given current prices.

        Args:
            positions: Dictionary of positions {symbol: position_object}
            prices: Dictionary of current prices {symbol: price}

        Returns:
            Total unrealized P&L
        """
        unrealized = 0.0
        for sym, pos in positions.items():
            if hasattr(pos, 'qty') and pos.qty != 0:
                px = prices.get(sym)
                if px is not None:
                    unrealized += (px - pos.avg_price) * pos.qty
        return unrealized

    def calculate_portfolio_metrics(self,
                                  positions: Dict[str, Any],
                                  prices: Dict[str, float],
                                  cash: float) -> PortfolioMetrics:
        """
        Calculate comprehensive portfolio metrics and check for alert triggers.

        Args:
            positions: Current positions
            prices: Current market prices
            cash: Available cash

        Returns:
            PortfolioMetrics object with all calculated metrics
        """
        # Basic portfolio values
        unrealized_pnl = self.mark_to_market(positions, prices)
        invested_value = sum(pos.qty * prices.get(sym, pos.avg_price)
                           for sym, pos in positions.items()
                           if hasattr(pos, 'qty') and pos.qty != 0)
        total_value = cash + invested_value

        # Calculate realized P&L from trade history
        realized_pnl = sum(trade.pnl for trade in self.trade_history)
        total_pnl = realized_pnl + unrealized_pnl
        total_return_percent = (total_pnl / self.initial_capital) * 100

        # Update portfolio value history
        self.portfolio_values.append(total_value)

        # Calculate daily return if we have previous value
        daily_return = None
        if len(self.portfolio_values) > 1:
            prev_value = self.portfolio_values[-2]
            if prev_value > 0:
                daily_return = (total_value - prev_value) / prev_value
                self.daily_returns.append(daily_return)

        # Calculate risk metrics
        sharpe_ratio = self._calculate_sharpe_ratio()
        sortino_ratio = self._calculate_sortino_ratio()
        max_drawdown = self._calculate_max_drawdown(total_value)
        volatility = self._calculate_volatility()
        var_95 = self._calculate_var_95()

        # Performance attribution
        best_position, worst_position = self._get_best_worst_positions(positions, prices)
        win_rate = self._calculate_win_rate()

        metrics = PortfolioMetrics(
            total_value=total_value,
            cash=cash,
            invested_value=invested_value,
            unrealized_pnl=unrealized_pnl,
            realized_pnl=realized_pnl,
            total_pnl=total_pnl,
            total_return_percent=total_return_percent,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            max_drawdown=max_drawdown,
            volatility=volatility,
            var_95=var_95,
            best_position=best_position,
            worst_position=worst_position,
            win_rate=win_rate
        )

        # Check for alert triggers
        if self.alert_manager:
            self._check_performance_alerts(metrics, daily_return)

        # Store metrics for comparison
        self.last_performance_metrics = metrics

        return metrics

    def calculate_position_pnl(self, positions: Dict[str, Any], prices: Dict[str, float]) -> List[PositionPnL]:
        """
        Calculate detailed P&L for each position.

        Args:
            positions: Current positions
            prices: Current market prices

        Returns:
            List of PositionPnL objects
        """
        position_pnls = []

        for symbol, pos in positions.items():
            if not hasattr(pos, 'qty') or pos.qty == 0:
                continue

            current_price = prices.get(symbol, pos.avg_price)
            market_value = pos.qty * current_price
            unrealized_pnl = (current_price - pos.avg_price) * pos.qty

            # Get realized P&L for this symbol
            realized_pnl = sum(trade.pnl for trade in self.trade_history
                             if trade.symbol == symbol)

            total_pnl = realized_pnl + unrealized_pnl

            # Calculate percentage return
            cost_basis = abs(pos.qty * pos.avg_price)
            pnl_percent = (total_pnl / cost_basis * 100) if cost_basis > 0 else 0.0

            position_pnl = PositionPnL(
                symbol=symbol,
                quantity=pos.qty,
                avg_price=pos.avg_price,
                current_price=current_price,
                market_value=market_value,
                unrealized_pnl=unrealized_pnl,
                realized_pnl=realized_pnl,
                total_pnl=total_pnl,
                pnl_percent=pnl_percent
            )

            position_pnls.append(position_pnl)

            # Track position P&L history for attribution
            self.position_pnl_history[symbol].append(total_pnl)

        return position_pnls

    def record_trade(self, symbol: str, side: str, quantity: float, price: float,
                    fees: float = 0.0, signal_type: Optional[str] = None) -> None:
        """
        Record a completed trade for performance tracking.

        Args:
            symbol: Trading symbol
            side: BUY or SELL
            quantity: Trade quantity
            price: Execution price
            fees: Trading fees
            signal_type: Type of signal that generated the trade
        """
        # Calculate P&L for closing trades
        pnl = 0.0
        if side == "SELL":
            # For sells, calculate P&L based on previous buys
            # This is simplified - in practice you'd need more sophisticated position tracking
            buy_trades = [t for t in self.trade_history
                         if t.symbol == symbol and t.side == "BUY"]
            if buy_trades:
                avg_buy_price = np.mean([t.price for t in buy_trades])
                pnl = (price - avg_buy_price) * quantity - fees

        trade = TradeRecord(
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            timestamp=datetime.now(timezone.utc),
            pnl=pnl,
            fees=fees,
            signal_type=signal_type
        )

        self.trade_history.append(trade)

        # Track signal performance
        if signal_type:
            self.signal_performance[signal_type].append(pnl)

    def get_signal_performance(self) -> Dict[str, Dict[str, float]]:
        """
        Get performance statistics by signal type.

        Returns:
            Dictionary with signal performance metrics
        """
        signal_stats = {}

        for signal_type, pnls in self.signal_performance.items():
            if not pnls:
                continue

            total_pnl = sum(pnls)
            avg_pnl = np.mean(pnls)
            win_rate = len([p for p in pnls if p > 0]) / len(pnls) * 100
            best_trade = max(pnls)
            worst_trade = min(pnls)

            signal_stats[signal_type] = {
                'total_pnl': total_pnl,
                'average_pnl': avg_pnl,
                'win_rate': win_rate,
                'trade_count': len(pnls),
                'best_trade': best_trade,
                'worst_trade': worst_trade
            }

        return signal_stats

    def _calculate_sharpe_ratio(self, risk_free_rate: float = 0.02) -> Optional[float]:
        """Calculate Sharpe ratio from daily returns."""
        if len(self.daily_returns) < 30:  # Need at least 30 days
            return None

        returns = np.array(self.daily_returns)
        excess_returns = returns - (risk_free_rate / 252)  # Daily risk-free rate

        if np.std(excess_returns) == 0:
            return None

        return np.mean(excess_returns) / np.std(excess_returns) * np.sqrt(252)

    def _calculate_sortino_ratio(self, risk_free_rate: float = 0.02) -> Optional[float]:
        """Calculate Sortino ratio (downside deviation only)."""
        if len(self.daily_returns) < 30:
            return None

        returns = np.array(self.daily_returns)
        excess_returns = returns - (risk_free_rate / 252)

        # Only consider negative returns for downside deviation
        downside_returns = excess_returns[excess_returns < 0]

        if len(downside_returns) == 0:
            return float('inf')  # No downside

        downside_deviation = np.std(downside_returns)
        if downside_deviation == 0:
            return None

        return np.mean(excess_returns) / downside_deviation * np.sqrt(252)

    def _calculate_max_drawdown(self, current_value: float) -> Optional[float]:
        """Calculate maximum drawdown."""
        if current_value > self.peak_value:
            self.peak_value = current_value

        current_drawdown = (self.peak_value - current_value) / self.peak_value
        self.drawdown_history.append(current_drawdown)

        if len(self.drawdown_history) == 0:
            return None

        return max(self.drawdown_history)

    def _calculate_volatility(self) -> Optional[float]:
        """Calculate annualized volatility."""
        if len(self.daily_returns) < 30:
            return None

        return np.std(self.daily_returns) * np.sqrt(252)

    def _calculate_var_95(self) -> Optional[float]:
        """Calculate 95% Value at Risk."""
        if len(self.daily_returns) < 30:
            return None

        return np.percentile(self.daily_returns, 5)

    def _get_best_worst_positions(self, positions: Dict[str, Any],
                                prices: Dict[str, float]) -> Tuple[Optional[str], Optional[str]]:
        """Get best and worst performing positions."""
        if not positions:
            return None, None

        position_pnls = self.calculate_position_pnl(positions, prices)

        if not position_pnls:
            return None, None

        best_position = max(position_pnls, key=lambda p: p.pnl_percent)
        worst_position = min(position_pnls, key=lambda p: p.pnl_percent)

        return best_position.symbol, worst_position.symbol

    def _calculate_win_rate(self) -> Optional[float]:
        """Calculate overall win rate from trade history."""
        if not self.trade_history:
            return None

        profitable_trades = len([trade for trade in self.trade_history if trade.pnl > 0])
        total_trades = len(self.trade_history)

        return (profitable_trades / total_trades * 100) if total_trades > 0 else None

    def get_performance_summary(self) -> Dict[str, Any]:
        """Get a comprehensive performance summary."""
        if not self.portfolio_values:
            return {}

        current_value = self.portfolio_values[-1]
        total_return = (current_value - self.initial_capital) / self.initial_capital * 100

        summary = {
            'initial_capital': self.initial_capital,
            'current_value': current_value,
            'total_return_percent': total_return,
            'total_trades': len(self.trade_history),
            'sharpe_ratio': self._calculate_sharpe_ratio(),
            'sortino_ratio': self._calculate_sortino_ratio(),
            'max_drawdown': self._calculate_max_drawdown(current_value),
            'volatility': self._calculate_volatility(),
            'var_95': self._calculate_var_95(),
            'win_rate': self._calculate_win_rate()
        }

        # Add signal performance
        signal_performance = self.get_signal_performance()
        if signal_performance:
            summary['signal_performance'] = signal_performance

        return summary

    def _check_performance_alerts(self, metrics: PortfolioMetrics, daily_return: Optional[float] = None):
        """
        Check portfolio metrics against alert thresholds and trigger alerts if needed.

        Args:
            metrics: Current portfolio metrics
            daily_return: Daily return percentage (if available)
        """
        if not self.alert_manager:
            return

        try:
            # Get alert configuration
            alert_config = self.alert_manager.config.get('performance_alerts', {})
            if not alert_config.get('enabled', True):
                return

            current_date = datetime.now(timezone.utc).date()

            # Avoid duplicate alerts on the same day
            if self.last_alert_date == current_date:
                return

            alerts_triggered = []

            # Check daily loss/gain thresholds
            if daily_return is not None:
                loss_threshold = alert_config.get('loss_threshold', -0.02)  # -2%
                gain_threshold = alert_config.get('gain_threshold', 0.05)   # 5%

                if daily_return <= loss_threshold:
                    alerts_triggered.append(self._create_loss_alert(daily_return, loss_threshold, metrics))
                elif daily_return >= gain_threshold:
                    alerts_triggered.append(self._create_gain_alert(daily_return, gain_threshold, metrics))

            # Check drawdown threshold
            drawdown_threshold = alert_config.get('drawdown_threshold', -0.05)  # -5%
            if metrics.max_drawdown and metrics.max_drawdown >= abs(drawdown_threshold):
                alerts_triggered.append(self._create_drawdown_alert(metrics.max_drawdown, drawdown_threshold, metrics))

            # Check Sharpe ratio threshold
            sharpe_threshold = alert_config.get('sharpe_threshold', 1.0)
            if metrics.sharpe_ratio and metrics.sharpe_ratio < sharpe_threshold:
                alerts_triggered.append(self._create_sharpe_alert(metrics.sharpe_ratio, sharpe_threshold, metrics))

            # Store alerts for async sending
            self._pending_alerts = alerts_triggered

            # Log alert triggers
            for alert in alerts_triggered:
                logger.info(f"Performance alert triggered: {alert.title}")

            if alerts_triggered:
                self.last_alert_date = current_date

        except Exception as e:
            logger.error(f"Error checking performance alerts: {e}")

    def _create_loss_alert(self, daily_return: float, threshold: float, metrics: PortfolioMetrics):
        """Create alert for daily loss threshold breach."""
        from alerts.alert_manager import Alert, AlertType, AlertPriority

        return Alert(
            alert_type=AlertType.PERFORMANCE,
            priority=AlertPriority.HIGH,
            title=f"Daily Loss Alert: {daily_return:.2%}",
            message=f"Portfolio daily loss of {daily_return:.2%} exceeds threshold of {threshold:.2%}",
            details={
                'alert_type': 'daily_loss',
                'daily_return': daily_return,
                'threshold': threshold,
                'total_value': metrics.total_value,
                'total_return': metrics.total_return_percent,
                'unrealized_pnl': metrics.unrealized_pnl,
                'realized_pnl': metrics.realized_pnl,
                'max_drawdown': metrics.max_drawdown,
                'sharpe_ratio': metrics.sharpe_ratio,
                'timestamp': datetime.now(timezone.utc).isoformat()
            },
            timestamp=datetime.now(timezone.utc)
        )

    def _create_gain_alert(self, daily_return: float, threshold: float, metrics: PortfolioMetrics):
        """Create alert for daily gain threshold breach."""
        from alerts.alert_manager import Alert, AlertType, AlertPriority

        return Alert(
            alert_type=AlertType.PERFORMANCE,
            priority=AlertPriority.MEDIUM,
            title=f"Daily Gain Alert: {daily_return:.2%}",
            message=f"Portfolio daily gain of {daily_return:.2%} exceeds threshold of {threshold:.2%}",
            details={
                'alert_type': 'daily_gain',
                'daily_return': daily_return,
                'threshold': threshold,
                'total_value': metrics.total_value,
                'total_return': metrics.total_return_percent,
                'unrealized_pnl': metrics.unrealized_pnl,
                'realized_pnl': metrics.realized_pnl,
                'best_position': metrics.best_position,
                'win_rate': metrics.win_rate,
                'timestamp': datetime.now(timezone.utc).isoformat()
            },
            timestamp=datetime.now(timezone.utc)
        )

    def _create_drawdown_alert(self, drawdown: float, threshold: float, metrics: PortfolioMetrics):
        """Create alert for drawdown threshold breach."""
        from alerts.alert_manager import Alert, AlertType, AlertPriority

        return Alert(
            alert_type=AlertType.PERFORMANCE,
            priority=AlertPriority.HIGH,
            title=f"Drawdown Alert: {drawdown:.2%}",
            message=f"Portfolio drawdown of {drawdown:.2%} exceeds threshold of {threshold:.2%}",
            details={
                'alert_type': 'drawdown',
                'drawdown': drawdown,
                'threshold': threshold,
                'total_value': metrics.total_value,
                'peak_value': self.peak_value,
                'total_return': metrics.total_return_percent,
                'volatility': metrics.volatility,
                'var_95': metrics.var_95,
                'worst_position': metrics.worst_position,
                'timestamp': datetime.now(timezone.utc).isoformat()
            },
            timestamp=datetime.now(timezone.utc)
        )

    def _create_sharpe_alert(self, sharpe_ratio: float, threshold: float, metrics: PortfolioMetrics):
        """Create alert for Sharpe ratio threshold breach."""
        from alerts.alert_manager import Alert, AlertType, AlertPriority

        return Alert(
            alert_type=AlertType.PERFORMANCE,
            priority=AlertPriority.MEDIUM,
            title=f"Sharpe Ratio Alert: {sharpe_ratio:.2f}",
            message=f"Portfolio Sharpe ratio of {sharpe_ratio:.2f} below threshold of {threshold:.2f}",
            details={
                'alert_type': 'sharpe_ratio',
                'sharpe_ratio': sharpe_ratio,
                'threshold': threshold,
                'sortino_ratio': metrics.sortino_ratio,
                'volatility': metrics.volatility,
                'total_return': metrics.total_return_percent,
                'max_drawdown': metrics.max_drawdown,
                'win_rate': metrics.win_rate,
                'timestamp': datetime.now(timezone.utc).isoformat()
            },
            timestamp=datetime.now(timezone.utc)
        )

    async def send_pending_alerts(self):
        """Send any pending performance alerts asynchronously."""
        if not self.alert_manager or not self._pending_alerts:
            return

        for alert in self._pending_alerts:
            try:
                await self.alert_manager.send_alert(alert)
                logger.info(f"Performance alert sent: {alert.title}")
            except Exception as e:
                logger.error(f"Failed to send performance alert: {e}")

        # Clear pending alerts after sending
        self._pending_alerts.clear()

    def get_pending_alerts(self):
        """Get list of pending alerts without sending them."""
        return self._pending_alerts.copy()
