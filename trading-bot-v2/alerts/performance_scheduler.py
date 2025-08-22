"""
Scheduled performance summary generation and distribution.
Runs daily and weekly performance reports using APScheduler.
"""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone, time, timedelta
from typing import Dict, Any, Optional, List
from dataclasses import dataclass

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    APSCHEDULER_AVAILABLE = True
except ImportError:
    APSCHEDULER_AVAILABLE = False

from .alert_manager import AlertManager, Alert, AlertType, AlertPriority

logger = logging.getLogger(__name__)


@dataclass
class PerformanceSummaryData:
    """Data structure for performance summary information."""
    period_type: str  # 'daily' or 'weekly'
    start_date: datetime
    end_date: datetime
    total_pnl: float
    total_return: float
    sharpe_ratio: Optional[float]
    sortino_ratio: Optional[float]
    max_drawdown: Optional[float]
    volatility: Optional[float]
    var_95: Optional[float]
    win_rate: Optional[float]
    total_trades: int
    best_trade: Optional[Dict[str, Any]]
    worst_trade: Optional[Dict[str, Any]]
    signal_performance: Optional[Dict[str, Any]]
    portfolio_value: float
    cash: float
    invested_value: float


class PerformanceScheduler:
    """
    Scheduled performance summary generation and distribution.
    
    This class handles:
    - Daily performance summary generation and distribution
    - Weekly performance summary generation
    - Configurable scheduling based on alert_config.yaml settings
    - Integration with AlertManager and PortfolioAccountant
    - Async scheduling functionality using APScheduler
    """
    
    def __init__(self, alert_manager: AlertManager, portfolio_accountant, config: Optional[Dict[str, Any]] = None):
        """
        Initialize performance scheduler.
        
        Args:
            alert_manager: AlertManager instance for sending summaries
            portfolio_accountant: PortfolioAccountant instance for metrics
            config: Optional configuration override (uses alert_manager.config if None)
        """
        if not APSCHEDULER_AVAILABLE:
            raise ImportError("APScheduler is required for PerformanceScheduler. Install with: pip install apscheduler")
        
        self.alert_manager = alert_manager
        self.portfolio_accountant = portfolio_accountant
        self.config = config or alert_manager.config.get('performance_alerts', {})
        
        # Initialize scheduler
        self.scheduler = AsyncIOScheduler()
        self.is_running = False
        
        # Configuration
        self.daily_summary_time = self.config.get('daily_summary_time', '23:59')
        self.weekly_summary_day = self.config.get('weekly_summary_day', 'sunday').lower()
        self.enabled = self.config.get('enabled', True)
        
        # Parse daily summary time
        try:
            hour, minute = map(int, self.daily_summary_time.split(':'))
            self.daily_hour = hour
            self.daily_minute = minute
        except (ValueError, AttributeError):
            logger.warning(f"Invalid daily_summary_time format: {self.daily_summary_time}, using 23:59")
            self.daily_hour = 23
            self.daily_minute = 59
        
        # Map day names to numbers (Monday=0, Sunday=6)
        day_mapping = {
            'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3,
            'friday': 4, 'saturday': 5, 'sunday': 6
        }
        self.weekly_day = day_mapping.get(self.weekly_summary_day, 6)  # Default to Sunday
        
        logger.info(f"PerformanceScheduler initialized - Enabled: {self.enabled}, "
                   f"Daily: {self.daily_hour:02d}:{self.daily_minute:02d} UTC, "
                   f"Weekly: {self.weekly_summary_day}")
    
    async def start_scheduler(self) -> bool:
        """
        Start the performance scheduler.
        
        Returns:
            bool: True if scheduler started successfully
        """
        if not self.enabled:
            logger.info("PerformanceScheduler disabled in configuration")
            return False
        
        if self.is_running:
            logger.warning("PerformanceScheduler is already running")
            return True
        
        try:
            # Add daily summary job
            self.scheduler.add_job(
                self.send_daily_summary,
                CronTrigger(hour=self.daily_hour, minute=self.daily_minute, timezone='UTC'),
                id='daily_performance_summary',
                name='Daily Performance Summary',
                replace_existing=True
            )
            
            # Add weekly summary job (runs on configured day at same time as daily)
            self.scheduler.add_job(
                self.send_weekly_summary,
                CronTrigger(
                    day_of_week=self.weekly_day,
                    hour=self.daily_hour,
                    minute=self.daily_minute,
                    timezone='UTC'
                ),
                id='weekly_performance_summary',
                name='Weekly Performance Summary',
                replace_existing=True
            )
            
            # Start the scheduler
            self.scheduler.start()
            self.is_running = True
            
            logger.info("PerformanceScheduler started successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start PerformanceScheduler: {e}")
            return False
    
    async def stop_scheduler(self) -> bool:
        """
        Stop the performance scheduler.
        
        Returns:
            bool: True if scheduler stopped successfully
        """
        if not self.is_running:
            logger.info("PerformanceScheduler is not running")
            return True
        
        try:
            self.scheduler.shutdown(wait=True)
            self.is_running = False
            logger.info("PerformanceScheduler stopped successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to stop PerformanceScheduler: {e}")
            return False
    
    async def send_daily_summary(self) -> bool:
        """
        Generate and send daily performance summary.
        
        Returns:
            bool: True if summary sent successfully
        """
        try:
            logger.info("Generating daily performance summary")
            
            # Get performance data for the last 24 hours
            summary_data = await self._generate_daily_summary_data()
            
            if not summary_data:
                logger.warning("No performance data available for daily summary")
                return False
            
            # Create alert for daily summary
            alert = self._create_daily_summary_alert(summary_data)
            
            # Send the alert
            success = await self.alert_manager.send_alert(alert)
            
            if success:
                logger.info("Daily performance summary sent successfully")
            else:
                logger.error("Failed to send daily performance summary")
            
            return success
            
        except Exception as e:
            logger.error(f"Error generating daily performance summary: {e}")
            return False
    
    async def send_weekly_summary(self) -> bool:
        """
        Generate and send weekly performance summary.
        
        Returns:
            bool: True if summary sent successfully
        """
        try:
            logger.info("Generating weekly performance summary")
            
            # Get performance data for the last 7 days
            summary_data = await self._generate_weekly_summary_data()
            
            if not summary_data:
                logger.warning("No performance data available for weekly summary")
                return False
            
            # Create alert for weekly summary
            alert = self._create_weekly_summary_alert(summary_data)
            
            # Send the alert
            success = await self.alert_manager.send_alert(alert)
            
            if success:
                logger.info("Weekly performance summary sent successfully")
            else:
                logger.error("Failed to send weekly performance summary")
            
            return success
            
        except Exception as e:
            logger.error(f"Error generating weekly performance summary: {e}")
            return False
    
    async def send_manual_summary(self, period_type: str = 'daily') -> bool:
        """
        Manually trigger a performance summary.

        Args:
            period_type: 'daily' or 'weekly'

        Returns:
            bool: True if summary sent successfully
        """
        if period_type == 'daily':
            return await self.send_daily_summary()
        elif period_type == 'weekly':
            return await self.send_weekly_summary()
        else:
            logger.error(f"Invalid period_type: {period_type}. Must be 'daily' or 'weekly'")
            return False

    async def _generate_daily_summary_data(self) -> Optional[PerformanceSummaryData]:
        """
        Generate performance summary data for the last 24 hours.

        Returns:
            PerformanceSummaryData or None if no data available
        """
        try:
            # Get current performance summary from portfolio accountant
            performance_summary = self.portfolio_accountant.get_performance_summary()

            if not performance_summary:
                return None

            # Calculate date range for daily summary
            end_date = datetime.now(timezone.utc)
            start_date = end_date - timedelta(days=1)

            # Get trade history for the last 24 hours
            daily_trades = self._get_trades_in_period(start_date, end_date)

            # Calculate best and worst trades
            best_trade, worst_trade = self._get_best_worst_trades(daily_trades)

            return PerformanceSummaryData(
                period_type='daily',
                start_date=start_date,
                end_date=end_date,
                total_pnl=performance_summary.get('total_return_percent', 0) * performance_summary.get('initial_capital', 10000) / 100,
                total_return=performance_summary.get('total_return_percent', 0),
                sharpe_ratio=performance_summary.get('sharpe_ratio'),
                sortino_ratio=performance_summary.get('sortino_ratio'),
                max_drawdown=performance_summary.get('max_drawdown'),
                volatility=performance_summary.get('volatility'),
                var_95=performance_summary.get('var_95'),
                win_rate=performance_summary.get('win_rate'),
                total_trades=len(daily_trades),
                best_trade=best_trade,
                worst_trade=worst_trade,
                signal_performance=performance_summary.get('signal_performance'),
                portfolio_value=performance_summary.get('current_value', 0),
                cash=0,  # Will be updated if available
                invested_value=0  # Will be updated if available
            )

        except Exception as e:
            logger.error(f"Error generating daily summary data: {e}")
            return None

    async def _generate_weekly_summary_data(self) -> Optional[PerformanceSummaryData]:
        """
        Generate performance summary data for the last 7 days.

        Returns:
            PerformanceSummaryData or None if no data available
        """
        try:
            # Get current performance summary from portfolio accountant
            performance_summary = self.portfolio_accountant.get_performance_summary()

            if not performance_summary:
                return None

            # Calculate date range for weekly summary
            end_date = datetime.now(timezone.utc)
            start_date = end_date - timedelta(days=7)

            # Get trade history for the last 7 days
            weekly_trades = self._get_trades_in_period(start_date, end_date)

            # Calculate best and worst trades
            best_trade, worst_trade = self._get_best_worst_trades(weekly_trades)

            return PerformanceSummaryData(
                period_type='weekly',
                start_date=start_date,
                end_date=end_date,
                total_pnl=performance_summary.get('total_return_percent', 0) * performance_summary.get('initial_capital', 10000) / 100,
                total_return=performance_summary.get('total_return_percent', 0),
                sharpe_ratio=performance_summary.get('sharpe_ratio'),
                sortino_ratio=performance_summary.get('sortino_ratio'),
                max_drawdown=performance_summary.get('max_drawdown'),
                volatility=performance_summary.get('volatility'),
                var_95=performance_summary.get('var_95'),
                win_rate=performance_summary.get('win_rate'),
                total_trades=len(weekly_trades),
                best_trade=best_trade,
                worst_trade=worst_trade,
                signal_performance=performance_summary.get('signal_performance'),
                portfolio_value=performance_summary.get('current_value', 0),
                cash=0,  # Will be updated if available
                invested_value=0  # Will be updated if available
            )

        except Exception as e:
            logger.error(f"Error generating weekly summary data: {e}")
            return None

    def _get_trades_in_period(self, start_date: datetime, end_date: datetime) -> List[Dict[str, Any]]:
        """
        Get trades executed within the specified period.

        Args:
            start_date: Start of the period
            end_date: End of the period

        Returns:
            List of trade records
        """
        try:
            trades_in_period = []

            for trade in self.portfolio_accountant.trade_history:
                # Convert trade timestamp to datetime if it's a string
                trade_time = trade.timestamp
                if isinstance(trade_time, str):
                    trade_time = datetime.fromisoformat(trade_time.replace('Z', '+00:00'))
                elif not trade_time.tzinfo:
                    trade_time = trade_time.replace(tzinfo=timezone.utc)

                if start_date <= trade_time <= end_date:
                    trades_in_period.append({
                        'symbol': trade.symbol,
                        'side': trade.side,
                        'quantity': trade.quantity,
                        'price': trade.price,
                        'pnl': trade.pnl,
                        'return_pct': (trade.pnl / (trade.price * trade.quantity)) * 100 if trade.price and trade.quantity else 0,
                        'timestamp': trade_time,
                        'signal_type': getattr(trade, 'signal_type', None)
                    })

            return trades_in_period

        except Exception as e:
            logger.error(f"Error getting trades in period: {e}")
            return []

    def _get_best_worst_trades(self, trades: List[Dict[str, Any]]) -> tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """
        Find the best and worst performing trades from a list.

        Args:
            trades: List of trade records

        Returns:
            Tuple of (best_trade, worst_trade)
        """
        if not trades:
            return None, None

        try:
            best_trade = max(trades, key=lambda t: t.get('pnl', 0))
            worst_trade = min(trades, key=lambda t: t.get('pnl', 0))

            return best_trade, worst_trade

        except Exception as e:
            logger.error(f"Error finding best/worst trades: {e}")
            return None, None

    def _create_daily_summary_alert(self, summary_data: PerformanceSummaryData) -> Alert:
        """
        Create an alert for daily performance summary.

        Args:
            summary_data: Performance summary data

        Returns:
            Alert object for daily summary
        """
        # Determine priority based on performance
        if summary_data.total_return < -2.0:  # Loss > 2%
            priority = AlertPriority.HIGH
        elif summary_data.total_return > 5.0:  # Gain > 5%
            priority = AlertPriority.MEDIUM
        else:
            priority = AlertPriority.LOW

        return Alert(
            alert_type=AlertType.PERFORMANCE,
            priority=priority,
            title=f"📊 Daily Performance Summary - {summary_data.total_return:+.2f}%",
            message=f"Daily P&L: ${summary_data.total_pnl:+.2f} ({summary_data.total_return:+.2f}%)",
            details={
                'summary_type': 'daily',
                'period_start': summary_data.start_date.isoformat(),
                'period_end': summary_data.end_date.isoformat(),
                'total_pnl': summary_data.total_pnl,
                'total_return': summary_data.total_return,
                'sharpe_ratio': summary_data.sharpe_ratio,
                'sortino_ratio': summary_data.sortino_ratio,
                'max_drawdown': summary_data.max_drawdown,
                'volatility': summary_data.volatility,
                'var_95': summary_data.var_95,
                'win_rate': summary_data.win_rate,
                'total_trades': summary_data.total_trades,
                'best_trade': summary_data.best_trade,
                'worst_trade': summary_data.worst_trade,
                'signal_performance': summary_data.signal_performance,
                'portfolio_value': summary_data.portfolio_value,
                'formatted_timestamp': summary_data.end_date.strftime('%Y-%m-%d %H:%M:%S UTC')
            },
            timestamp=datetime.now(timezone.utc)
        )

    def _create_weekly_summary_alert(self, summary_data: PerformanceSummaryData) -> Alert:
        """
        Create an alert for weekly performance summary.

        Args:
            summary_data: Performance summary data

        Returns:
            Alert object for weekly summary
        """
        # Determine priority based on performance
        if summary_data.total_return < -5.0:  # Loss > 5%
            priority = AlertPriority.HIGH
        elif summary_data.total_return > 10.0:  # Gain > 10%
            priority = AlertPriority.MEDIUM
        else:
            priority = AlertPriority.LOW

        return Alert(
            alert_type=AlertType.PERFORMANCE,
            priority=priority,
            title=f"📈 Weekly Performance Summary - {summary_data.total_return:+.2f}%",
            message=f"Weekly P&L: ${summary_data.total_pnl:+.2f} ({summary_data.total_return:+.2f}%)",
            details={
                'summary_type': 'weekly',
                'period_start': summary_data.start_date.isoformat(),
                'period_end': summary_data.end_date.isoformat(),
                'total_pnl': summary_data.total_pnl,
                'total_return': summary_data.total_return,
                'sharpe_ratio': summary_data.sharpe_ratio,
                'sortino_ratio': summary_data.sortino_ratio,
                'max_drawdown': summary_data.max_drawdown,
                'volatility': summary_data.volatility,
                'var_95': summary_data.var_95,
                'win_rate': summary_data.win_rate,
                'total_trades': summary_data.total_trades,
                'best_trade': summary_data.best_trade,
                'worst_trade': summary_data.worst_trade,
                'signal_performance': summary_data.signal_performance,
                'portfolio_value': summary_data.portfolio_value,
                'formatted_timestamp': summary_data.end_date.strftime('%Y-%m-%d %H:%M:%S UTC')
            },
            timestamp=datetime.now(timezone.utc)
        )

    def get_scheduler_status(self) -> Dict[str, Any]:
        """
        Get current scheduler status and configuration.

        Returns:
            Dictionary with scheduler status information
        """
        return {
            'enabled': self.enabled,
            'is_running': self.is_running,
            'daily_summary_time': f"{self.daily_hour:02d}:{self.daily_minute:02d} UTC",
            'weekly_summary_day': self.weekly_summary_day,
            'next_daily_run': None,  # Would need to query scheduler for actual next run time
            'next_weekly_run': None,  # Would need to query scheduler for actual next run time
            'apscheduler_available': APSCHEDULER_AVAILABLE
        }

    def __del__(self):
        """Cleanup scheduler on object destruction."""
        if hasattr(self, 'scheduler') and self.is_running:
            try:
                self.scheduler.shutdown(wait=False)
            except Exception:
                pass  # Ignore errors during cleanup
