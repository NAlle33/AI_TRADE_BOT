"""
Trading Scheduler - Bar-close driven execution with idempotency and error handling.

This scheduler coordinates the trading pipeline execution when 4h bars are finalized.
It provides:
- Asynchronous bar processing with proper error handling
- Idempotency guards to prevent duplicate execution
- Graceful shutdown and recovery capabilities
- Health monitoring and alerting integration points
"""
from __future__ import annotations

import asyncio
import logging
from typing import Callable, Dict, Any, Optional, Set
from datetime import datetime, timezone
from dataclasses import dataclass
from enum import Enum

from utils.logging.trade_logger import get_logger

# Import for type hints only to avoid circular imports
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from alerts.alert_manager import AlertManager


class SchedulerState(Enum):
    """Scheduler operational states"""
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


@dataclass
class BarProcessingResult:
    """Result of processing a single bar"""
    bar_key: tuple  # (symbol, timeframe, end_time_utc)
    success: bool
    error_message: Optional[str] = None
    execution_time_ms: Optional[float] = None
    signal_generated: bool = False
    trade_executed: bool = False


class TradingScheduler:
    """
    Bar-close driven trading scheduler with async processing and idempotency.

    Coordinates the execution of the trading pipeline when finalized bars are received.
    Ensures each bar is processed exactly once and provides robust error handling.
    """

    def __init__(
        self,
        on_bar_close: Callable[[Dict[str, Any]], BarProcessingResult],
        max_concurrent_bars: int = 1,
        processing_timeout_seconds: float = 30.0,
        enable_health_checks: bool = True,
        alert_manager: Optional['AlertManager'] = None
    ):
        """
        Initialize the trading scheduler.

        Args:
            on_bar_close: Callback function to process finalized bars
            max_concurrent_bars: Maximum number of bars to process concurrently
            processing_timeout_seconds: Timeout for processing a single bar
            enable_health_checks: Whether to enable health monitoring
            alert_manager: Optional AlertManager for sending alerts on failures
        """
        self.on_bar_close = on_bar_close
        self.max_concurrent_bars = max_concurrent_bars
        self.processing_timeout_seconds = processing_timeout_seconds
        self.enable_health_checks = enable_health_checks
        self.alert_manager = alert_manager

        self.logger = get_logger()
        self.state = SchedulerState.STOPPED

        # Tracking processed bars for idempotency
        self._processed_bars: Set[tuple] = set()
        self._processing_bars: Set[tuple] = set()

        # Async coordination
        self._shutdown_event = asyncio.Event()
        self._processing_semaphore = asyncio.Semaphore(max_concurrent_bars)
        self._tasks: Set[asyncio.Task] = set()

        # Statistics
        self._stats = {
            'bars_processed': 0,
            'bars_failed': 0,
            'total_processing_time_ms': 0.0,
            'last_bar_time': None,
            'startup_time': None
        }

    async def start(self) -> None:
        """Start the scheduler"""
        if self.state != SchedulerState.STOPPED:
            raise RuntimeError(f"Cannot start scheduler in state: {self.state}")

        self.state = SchedulerState.STARTING
        self._stats['startup_time'] = datetime.now(timezone.utc)

        self.logger.info("scheduler_starting", extra={"extra": {
            "max_concurrent_bars": self.max_concurrent_bars,
            "processing_timeout": self.processing_timeout_seconds,
            "health_checks_enabled": self.enable_health_checks
        }})

        self.state = SchedulerState.RUNNING
        self.logger.info("scheduler_started")

    async def stop(self) -> None:
        """Stop the scheduler gracefully"""
        if self.state == SchedulerState.STOPPED:
            return

        self.state = SchedulerState.STOPPING
        self.logger.info("scheduler_stopping")

        # Signal shutdown
        self._shutdown_event.set()

        # Wait for all processing tasks to complete
        if self._tasks:
            self.logger.info("waiting_for_tasks", extra={"extra": {"task_count": len(self._tasks)}})
            await asyncio.gather(*self._tasks, return_exceptions=True)

        self.state = SchedulerState.STOPPED
        self.logger.info("scheduler_stopped", extra={"extra": self._get_stats()})

    def is_running(self) -> bool:
        """Check if scheduler is running"""
        return self.state == SchedulerState.RUNNING

    async def process_bar(self, bar: Dict[str, Any]) -> BarProcessingResult:
        """
        Process a finalized bar through the trading pipeline.

        Args:
            bar: Finalized bar data with symbol, timeframe, end_time_utc, OHLCV

        Returns:
            BarProcessingResult with processing outcome
        """
        if not self.is_running():
            return BarProcessingResult(
                bar_key=self._get_bar_key(bar),
                success=False,
                error_message=f"Scheduler not running (state: {self.state})"
            )

        bar_key = self._get_bar_key(bar)

        # Idempotency check
        if bar_key in self._processed_bars:
            self.logger.info("bar_already_processed", extra={"extra": {"bar_key": bar_key}})
            return BarProcessingResult(bar_key=bar_key, success=True)

        # Check if already processing
        if bar_key in self._processing_bars:
            self.logger.warning("bar_already_processing", extra={"extra": {"bar_key": bar_key}})
            return BarProcessingResult(
                bar_key=bar_key,
                success=False,
                error_message="Bar already being processed"
            )

        # Create processing task
        task = asyncio.create_task(self._process_bar_async(bar))
        self._tasks.add(task)

        # Clean up completed tasks
        task.add_done_callback(self._tasks.discard)

        return await task

    async def _process_bar_async(self, bar: Dict[str, Any]) -> BarProcessingResult:
        """Async wrapper for bar processing with timeout and error handling"""
        bar_key = self._get_bar_key(bar)
        start_time = datetime.now(timezone.utc)

        async with self._processing_semaphore:
            self._processing_bars.add(bar_key)

            try:
                # Process with timeout
                result = await asyncio.wait_for(
                    self._execute_bar_processing(bar),
                    timeout=self.processing_timeout_seconds
                )

                # Mark as processed
                self._processed_bars.add(bar_key)
                self._stats['bars_processed'] += 1

                processing_time = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

                # Debug: Check for None values
                if processing_time is None:
                    self.logger.error("processing_time_is_none", extra={"extra": {"start_time": start_time}})
                    processing_time = 0.0
                if self._stats['total_processing_time_ms'] is None:
                    self.logger.error("total_processing_time_ms_is_none")
                    self._stats['total_processing_time_ms'] = 0.0

                self._stats['total_processing_time_ms'] += processing_time
                self._stats['last_bar_time'] = bar['end_time_utc']

                result.execution_time_ms = processing_time

                self.logger.info("bar_processed_successfully", extra={"extra": {
                    "bar_key": bar_key,
                    "processing_time_ms": processing_time,
                    "signal_generated": result.signal_generated,
                    "trade_executed": result.trade_executed
                }})

                return result

            except asyncio.TimeoutError:
                error_msg = f"Bar processing timeout after {self.processing_timeout_seconds}s"
                self.logger.error("bar_processing_timeout", extra={"extra": {
                    "bar_key": bar_key,
                    "timeout_seconds": self.processing_timeout_seconds
                }})
                self._stats['bars_failed'] += 1

                # Send timeout alert
                asyncio.create_task(self._send_scheduler_alert(
                    alert_type="timeout",
                    title=f"Trading Scheduler Timeout",
                    message=f"Bar processing timed out after {self.processing_timeout_seconds}s",
                    details={
                        "bar_key": bar_key,
                        "timeout_seconds": self.processing_timeout_seconds,
                        "total_failures": self._stats['bars_failed']
                    }
                ))

                return BarProcessingResult(bar_key=bar_key, success=False, error_message=error_msg)

            except Exception as e:
                error_msg = f"Bar processing failed: {str(e)}"
                self.logger.error("bar_processing_error", extra={"extra": {
                    "bar_key": bar_key,
                    "error": str(e)
                }}, exc_info=True)
                self._stats['bars_failed'] += 1

                # Send error alert
                asyncio.create_task(self._send_scheduler_alert(
                    alert_type="error",
                    title=f"Trading Scheduler Processing Error",
                    message=f"Bar processing failed: {str(e)}",
                    details={
                        "bar_key": bar_key,
                        "error": str(e),
                        "error_type": type(e).__name__,
                        "total_failures": self._stats['bars_failed']
                    }
                ))

                return BarProcessingResult(bar_key=bar_key, success=False, error_message=error_msg)

            finally:
                self._processing_bars.discard(bar_key)

    async def _execute_bar_processing(self, bar: Dict[str, Any]) -> BarProcessingResult:
        """Execute the actual bar processing logic"""
        # This runs the trading pipeline synchronously within the async context
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None, self.on_bar_close, bar
            )
            return result
        except Exception as e:
            # If on_bar_close doesn't return BarProcessingResult, create one
            if not isinstance(result, BarProcessingResult):
                return BarProcessingResult(
                    bar_key=self._get_bar_key(bar),
                    success=True,  # Assume success if no exception and callback completed
                    signal_generated=True,  # Conservative assumption
                    trade_executed=True
                )
            return result

    def _get_bar_key(self, bar: Dict[str, Any]) -> tuple:
        """Extract unique bar key for idempotency"""
        return (bar['symbol'], bar['timeframe'], bar['end_time_utc'])

    def _get_stats(self) -> Dict[str, Any]:
        """Get scheduler statistics"""
        stats = dict(self._stats)
        stats.update({
            'state': self.state.value,
            'processed_bars_count': len(self._processed_bars),
            'processing_bars_count': len(self._processing_bars),
            'active_tasks_count': len(self._tasks)
        })

        if stats['bars_processed'] > 0:
            stats['avg_processing_time_ms'] = stats['total_processing_time_ms'] / stats['bars_processed']

        return stats

    def get_health_status(self) -> Dict[str, Any]:
        """Get health status for monitoring"""
        stats = self._get_stats()

        # Determine health status
        is_healthy = (
            self.state == SchedulerState.RUNNING and
            len(self._processing_bars) < self.max_concurrent_bars and
            stats['bars_failed'] == 0  # No recent failures
        )

        return {
            'healthy': is_healthy,
            'state': self.state.value,
            'stats': stats,
            'last_check': datetime.now(timezone.utc).isoformat()
        }

    async def _send_scheduler_alert(self, alert_type: str, title: str, message: str, details: Dict[str, Any]) -> None:
        """Send alert for scheduler issues"""
        if not self.alert_manager:
            return

        try:
            # Import here to avoid circular imports
            from alerts.alert_manager import Alert, AlertType, AlertPriority

            # Map alert types to priorities
            priority_map = {
                'timeout': AlertPriority.HIGH,
                'error': AlertPriority.HIGH,
                'failure_rate': AlertPriority.MEDIUM,
                'state_change': AlertPriority.LOW
            }

            alert = Alert(
                alert_type=AlertType.ERROR,
                priority=priority_map.get(alert_type, AlertPriority.MEDIUM),
                title=title,
                message=message,
                details=details,
                timestamp=datetime.now(timezone.utc)
            )

            await self.alert_manager.send_alert(alert)

        except Exception as e:
            self.logger.warning("failed_to_send_scheduler_alert", extra={"extra": {
                "error": str(e),
                "alert_type": alert_type
            }})

