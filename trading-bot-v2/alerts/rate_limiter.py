"""
Alert Rate Limiting and Batching System.

Provides intelligent rate limiting, alert batching, and priority-based queuing
to prevent alert spam and optimize notification delivery.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional, Callable, Set
from enum import Enum
import hashlib
import logging

from .alert_manager import Alert, AlertType, AlertPriority

logger = logging.getLogger(__name__)

class RateLimitStrategy(Enum):
    """Rate limiting strategies."""
    FIXED_WINDOW = "fixed_window"
    SLIDING_WINDOW = "sliding_window"
    TOKEN_BUCKET = "token_bucket"
    ADAPTIVE = "adaptive"

@dataclass
class RateLimitConfig:
    """Configuration for rate limiting."""
    max_alerts_per_minute: int = 10
    max_alerts_per_hour: int = 100
    max_alerts_per_day: int = 500
    strategy: RateLimitStrategy = RateLimitStrategy.SLIDING_WINDOW
    cooldown_seconds: Dict[AlertType, int] = field(default_factory=lambda: {
        AlertType.SIGNAL: 60,
        AlertType.PERFORMANCE: 300,
        AlertType.ERROR: 30,
        AlertType.SYSTEM: 120
    })
    priority_multipliers: Dict[AlertPriority, float] = field(default_factory=lambda: {
        AlertPriority.LOW: 0.5,
        AlertPriority.MEDIUM: 1.0,
        AlertPriority.HIGH: 2.0,
        AlertPriority.CRITICAL: 5.0
    })

@dataclass
class BatchConfig:
    """Configuration for alert batching."""
    enabled: bool = True
    batch_window_seconds: int = 300  # 5 minutes
    max_batch_size: int = 10
    similarity_threshold: float = 0.8
    batch_similar_alerts: bool = True
    batch_by_type: bool = True
    batch_by_priority: bool = False

@dataclass
class QueuedAlert:
    """Alert in the processing queue."""
    alert: Alert
    queued_at: datetime
    priority_score: float
    batch_key: Optional[str] = None
    retry_count: int = 0

class AlertSimilarityCalculator:
    """Calculate similarity between alerts for batching."""
    
    @staticmethod
    def calculate_similarity(alert1: Alert, alert2: Alert) -> float:
        """Calculate similarity score between two alerts (0.0 to 1.0)."""
        score = 0.0
        
        # Type similarity (40% weight)
        if alert1.alert_type == alert2.alert_type:
            score += 0.4
        
        # Priority similarity (20% weight)
        if alert1.priority == alert2.priority:
            score += 0.2
        
        # Title similarity (25% weight)
        title_similarity = AlertSimilarityCalculator._text_similarity(alert1.title, alert2.title)
        score += 0.25 * title_similarity
        
        # Message similarity (15% weight)
        message_similarity = AlertSimilarityCalculator._text_similarity(alert1.message, alert2.message)
        score += 0.15 * message_similarity
        
        return min(score, 1.0)
    
    @staticmethod
    def _text_similarity(text1: str, text2: str) -> float:
        """Calculate text similarity using simple word overlap."""
        if not text1 or not text2:
            return 0.0
        
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union) if union else 0.0
    
    @staticmethod
    def generate_batch_key(alert: Alert, config: BatchConfig) -> str:
        """Generate a key for batching similar alerts."""
        key_parts = []
        
        if config.batch_by_type:
            key_parts.append(f"type:{alert.alert_type.value}")
        
        if config.batch_by_priority:
            key_parts.append(f"priority:{alert.priority.value}")
        
        if config.batch_similar_alerts:
            # Create a simplified version of the title for grouping
            title_words = alert.title.lower().split()[:3]  # First 3 words
            key_parts.append(f"title:{'_'.join(title_words)}")
        
        key = "|".join(key_parts)
        return hashlib.md5(key.encode()).hexdigest()[:8]

class AlertRateLimiter:
    """Advanced rate limiter with multiple strategies and priority handling."""
    
    def __init__(self, config: RateLimitConfig):
        self.config = config
        self.alert_history: deque = deque(maxlen=10000)  # Keep last 10k alerts
        self.last_alert_times: Dict[str, datetime] = {}
        self.token_buckets: Dict[str, Dict[str, Any]] = {}
        self.adaptive_limits: Dict[AlertType, int] = {}
        
        # Initialize adaptive limits
        for alert_type in AlertType:
            self.adaptive_limits[alert_type] = config.max_alerts_per_hour
    
    def is_rate_limited(self, alert: Alert) -> bool:
        """Check if alert should be rate limited."""
        current_time = datetime.now(timezone.utc)
        
        # Check cooldown period
        if self._is_in_cooldown(alert, current_time):
            return True
        
        # Apply rate limiting strategy
        if self.config.strategy == RateLimitStrategy.FIXED_WINDOW:
            return self._fixed_window_check(alert, current_time)
        elif self.config.strategy == RateLimitStrategy.SLIDING_WINDOW:
            return self._sliding_window_check(alert, current_time)
        elif self.config.strategy == RateLimitStrategy.TOKEN_BUCKET:
            return self._token_bucket_check(alert, current_time)
        elif self.config.strategy == RateLimitStrategy.ADAPTIVE:
            return self._adaptive_check(alert, current_time)
        
        return False
    
    def record_alert(self, alert: Alert, success: bool = True):
        """Record an alert for rate limiting tracking."""
        current_time = datetime.now(timezone.utc)
        
        # Update last alert time
        alert_key = f"{alert.alert_type.value}:{alert.priority.value}"
        self.last_alert_times[alert_key] = current_time
        
        # Add to history
        self.alert_history.append({
            'timestamp': current_time,
            'alert_type': alert.alert_type,
            'priority': alert.priority,
            'success': success
        })
        
        # Update adaptive limits based on success rate
        if self.config.strategy == RateLimitStrategy.ADAPTIVE:
            self._update_adaptive_limits(alert.alert_type, success)
    
    def _is_in_cooldown(self, alert: Alert, current_time: datetime) -> bool:
        """Check if alert is in cooldown period."""
        cooldown = self.config.cooldown_seconds.get(alert.alert_type, 60)
        alert_key = f"{alert.alert_type.value}:{alert.priority.value}"
        
        if alert_key in self.last_alert_times:
            time_diff = (current_time - self.last_alert_times[alert_key]).total_seconds()
            
            # Apply priority multiplier to cooldown
            priority_multiplier = self.config.priority_multipliers.get(alert.priority, 1.0)
            effective_cooldown = cooldown / priority_multiplier
            
            return time_diff < effective_cooldown
        
        return False
    
    def _sliding_window_check(self, alert: Alert, current_time: datetime) -> bool:
        """Sliding window rate limiting check."""
        # Count alerts in the last minute, hour, and day
        minute_ago = current_time - timedelta(minutes=1)
        hour_ago = current_time - timedelta(hours=1)
        day_ago = current_time - timedelta(days=1)
        
        minute_count = sum(1 for record in self.alert_history 
                          if record['timestamp'] >= minute_ago)
        hour_count = sum(1 for record in self.alert_history 
                        if record['timestamp'] >= hour_ago)
        day_count = sum(1 for record in self.alert_history 
                       if record['timestamp'] >= day_ago)
        
        # Apply priority multiplier (higher priority = higher effective limits)
        priority_multiplier = self.config.priority_multipliers.get(alert.priority, 1.0)

        return (minute_count >= self.config.max_alerts_per_minute * priority_multiplier or
                hour_count >= self.config.max_alerts_per_hour * priority_multiplier or
                day_count >= self.config.max_alerts_per_day * priority_multiplier)
    
    def _fixed_window_check(self, alert: Alert, current_time: datetime) -> bool:
        """Fixed window rate limiting check."""
        # Simple implementation - count alerts in current hour
        current_hour = current_time.replace(minute=0, second=0, microsecond=0)
        hour_count = sum(1 for record in self.alert_history 
                        if record['timestamp'] >= current_hour)
        
        priority_multiplier = self.config.priority_multipliers.get(alert.priority, 1.0)
        return hour_count >= self.config.max_alerts_per_hour * priority_multiplier
    
    def _token_bucket_check(self, alert: Alert, current_time: datetime) -> bool:
        """Token bucket rate limiting check."""
        bucket_key = f"{alert.alert_type.value}:{alert.priority.value}"
        
        if bucket_key not in self.token_buckets:
            self.token_buckets[bucket_key] = {
                'tokens': self.config.max_alerts_per_hour,
                'last_refill': current_time,
                'capacity': self.config.max_alerts_per_hour
            }
        
        bucket = self.token_buckets[bucket_key]
        
        # Refill tokens based on time elapsed
        time_elapsed = (current_time - bucket['last_refill']).total_seconds()
        tokens_to_add = time_elapsed * (bucket['capacity'] / 3600)  # Refill rate per second
        bucket['tokens'] = min(bucket['capacity'], bucket['tokens'] + tokens_to_add)
        bucket['last_refill'] = current_time
        
        # Check if we have tokens available
        if bucket['tokens'] >= 1:
            bucket['tokens'] -= 1
            return False
        
        return True
    
    def _adaptive_check(self, alert: Alert, current_time: datetime) -> bool:
        """Adaptive rate limiting based on success rates."""
        # Use sliding window with adaptive limits
        hour_ago = current_time - timedelta(hours=1)
        type_alerts = [record for record in self.alert_history 
                      if record['timestamp'] >= hour_ago and 
                      record['alert_type'] == alert.alert_type]
        
        current_limit = self.adaptive_limits.get(alert.alert_type, self.config.max_alerts_per_hour)
        priority_multiplier = self.config.priority_multipliers.get(alert.priority, 1.0)
        
        return len(type_alerts) >= current_limit * priority_multiplier
    
    def _update_adaptive_limits(self, alert_type: AlertType, success: bool):
        """Update adaptive limits based on success rates."""
        # Calculate success rate for this alert type in the last hour
        current_time = datetime.now(timezone.utc)
        hour_ago = current_time - timedelta(hours=1)
        
        type_alerts = [record for record in self.alert_history 
                      if record['timestamp'] >= hour_ago and 
                      record['alert_type'] == alert_type]
        
        if len(type_alerts) >= 10:  # Need sufficient data
            success_rate = sum(1 for record in type_alerts if record['success']) / len(type_alerts)
            
            # Adjust limits based on success rate
            base_limit = self.config.max_alerts_per_hour
            if success_rate > 0.9:
                # High success rate - allow more alerts
                self.adaptive_limits[alert_type] = min(base_limit * 1.5, base_limit * 2)
            elif success_rate < 0.7:
                # Low success rate - reduce alerts
                self.adaptive_limits[alert_type] = max(base_limit * 0.5, base_limit // 4)
            else:
                # Normal success rate - use base limit
                self.adaptive_limits[alert_type] = base_limit

class AlertBatcher:
    """Batch similar alerts to reduce notification spam."""
    
    def __init__(self, config: BatchConfig):
        self.config = config
        self.pending_batches: Dict[str, List[Alert]] = defaultdict(list)
        self.batch_timers: Dict[str, asyncio.Task] = {}
        self.similarity_calculator = AlertSimilarityCalculator()
    
    async def add_alert(self, alert: Alert, send_callback: Callable[[List[Alert]], None]) -> bool:
        """Add alert to batching system."""
        if not self.config.enabled:
            # Batching disabled - send immediately
            await send_callback([alert])
            return True
        
        batch_key = self.similarity_calculator.generate_batch_key(alert, self.config)
        
        # Add to pending batch
        self.pending_batches[batch_key].append(alert)
        
        # Check if we should send the batch immediately
        if (len(self.pending_batches[batch_key]) >= self.config.max_batch_size or
            alert.priority == AlertPriority.CRITICAL):
            # Send batch immediately
            await self._send_batch(batch_key, send_callback)
            return True
        
        # Set timer for batch if not already set
        if batch_key not in self.batch_timers:
            self.batch_timers[batch_key] = asyncio.create_task(
                self._batch_timer(batch_key, send_callback)
            )
        
        return True
    
    async def _batch_timer(self, batch_key: str, send_callback: Callable[[List[Alert]], None]):
        """Timer for sending batched alerts."""
        try:
            await asyncio.sleep(self.config.batch_window_seconds)
            await self._send_batch(batch_key, send_callback)
        except asyncio.CancelledError:
            pass
    
    async def _send_batch(self, batch_key: str, send_callback: Callable[[List[Alert]], None]):
        """Send a batch of alerts."""
        if batch_key in self.pending_batches and self.pending_batches[batch_key]:
            alerts = self.pending_batches[batch_key].copy()
            self.pending_batches[batch_key].clear()
            
            # Cancel timer if exists
            if batch_key in self.batch_timers:
                self.batch_timers[batch_key].cancel()
                del self.batch_timers[batch_key]
            
            # Send the batch
            await send_callback(alerts)
    
    async def flush_all_batches(self, send_callback: Callable[[List[Alert]], None]):
        """Flush all pending batches."""
        for batch_key in list(self.pending_batches.keys()):
            await self._send_batch(batch_key, send_callback)

class PriorityAlertQueue:
    """Priority-based alert queue with intelligent processing."""

    def __init__(self, rate_limiter: AlertRateLimiter, batcher: AlertBatcher):
        self.rate_limiter = rate_limiter
        self.batcher = batcher
        self.queue: List[QueuedAlert] = []
        self.processing = False
        self.max_queue_size = 1000
        self.retry_delays = [1, 5, 15, 60, 300]  # Exponential backoff

    async def enqueue_alert(self, alert: Alert, send_callback: Callable[[List[Alert]], None]) -> bool:
        """Add alert to priority queue."""
        # Check queue size
        if len(self.queue) >= self.max_queue_size:
            logger.warning(f"Alert queue full ({self.max_queue_size}), dropping oldest alerts")
            # Remove oldest low-priority alerts
            self.queue = [qa for qa in self.queue if qa.alert.priority in [AlertPriority.HIGH, AlertPriority.CRITICAL]]

        # Calculate priority score
        priority_score = self._calculate_priority_score(alert)

        # Create queued alert
        queued_alert = QueuedAlert(
            alert=alert,
            queued_at=datetime.now(timezone.utc),
            priority_score=priority_score,
            batch_key=AlertSimilarityCalculator.generate_batch_key(alert, self.batcher.config)
        )

        # Insert in priority order
        self._insert_by_priority(queued_alert)

        # Start processing if not already running
        if not self.processing:
            asyncio.create_task(self._process_queue(send_callback))

        return True

    def _calculate_priority_score(self, alert: Alert) -> float:
        """Calculate priority score for queue ordering."""
        base_scores = {
            AlertPriority.LOW: 1.0,
            AlertPriority.MEDIUM: 2.0,
            AlertPriority.HIGH: 4.0,
            AlertPriority.CRITICAL: 10.0
        }

        score = base_scores.get(alert.priority, 1.0)

        # Boost score for certain alert types
        if alert.alert_type == AlertType.ERROR:
            score *= 1.5
        elif alert.alert_type == AlertType.SYSTEM:
            score *= 1.3

        # Time-based boost (older alerts get higher priority)
        age_minutes = (datetime.now(timezone.utc) - alert.timestamp).total_seconds() / 60
        age_boost = min(age_minutes / 60, 2.0)  # Max 2x boost after 1 hour

        return score * (1 + age_boost)

    def _insert_by_priority(self, queued_alert: QueuedAlert):
        """Insert alert in queue maintaining priority order."""
        inserted = False
        for i, existing in enumerate(self.queue):
            if queued_alert.priority_score > existing.priority_score:
                self.queue.insert(i, queued_alert)
                inserted = True
                break

        if not inserted:
            self.queue.append(queued_alert)

    async def _process_queue(self, send_callback: Callable[[List[Alert]], None]):
        """Process alerts in the queue."""
        self.processing = True

        try:
            while self.queue:
                # Get highest priority alert
                queued_alert = self.queue.pop(0)

                # Check rate limiting
                if self.rate_limiter.is_rate_limited(queued_alert.alert):
                    # Re-queue with delay
                    if queued_alert.retry_count < len(self.retry_delays):
                        delay = self.retry_delays[queued_alert.retry_count]
                        queued_alert.retry_count += 1

                        logger.info(f"Rate limited alert re-queued with {delay}s delay")
                        await asyncio.sleep(delay)
                        self._insert_by_priority(queued_alert)
                        continue
                    else:
                        logger.warning("Alert dropped after max retries due to rate limiting")
                        continue

                # Try to send through batcher
                try:
                    success = await self.batcher.add_alert(queued_alert.alert, send_callback)

                    # Record the attempt
                    self.rate_limiter.record_alert(queued_alert.alert, success)

                    if not success and queued_alert.retry_count < len(self.retry_delays):
                        # Re-queue for retry
                        delay = self.retry_delays[queued_alert.retry_count]
                        queued_alert.retry_count += 1

                        logger.info(f"Failed alert re-queued with {delay}s delay")
                        await asyncio.sleep(delay)
                        self._insert_by_priority(queued_alert)

                except Exception as e:
                    logger.error(f"Error processing alert: {e}")

                    # Re-queue if retries available
                    if queued_alert.retry_count < len(self.retry_delays):
                        delay = self.retry_delays[queued_alert.retry_count]
                        queued_alert.retry_count += 1

                        await asyncio.sleep(delay)
                        self._insert_by_priority(queued_alert)

                # Small delay between processing
                await asyncio.sleep(0.1)

        finally:
            self.processing = False

    def get_queue_status(self) -> Dict[str, Any]:
        """Get current queue status."""
        priority_counts = defaultdict(int)
        type_counts = defaultdict(int)

        for queued_alert in self.queue:
            priority_counts[queued_alert.alert.priority.value] += 1
            type_counts[queued_alert.alert.alert_type.value] += 1

        return {
            "total_queued": len(self.queue),
            "processing": self.processing,
            "priority_breakdown": dict(priority_counts),
            "type_breakdown": dict(type_counts),
            "oldest_alert_age_minutes": (
                (datetime.now(timezone.utc) - self.queue[-1].queued_at).total_seconds() / 60
                if self.queue else 0
            )
        }

class AdvancedAlertManager:
    """Enhanced alert manager with rate limiting, batching, and priority queuing."""

    def __init__(self,
                 base_alert_manager,
                 rate_limit_config: Optional[RateLimitConfig] = None,
                 batch_config: Optional[BatchConfig] = None):
        self.base_manager = base_alert_manager

        # Initialize components
        self.rate_limiter = AlertRateLimiter(rate_limit_config or RateLimitConfig())
        self.batcher = AlertBatcher(batch_config or BatchConfig())
        self.priority_queue = PriorityAlertQueue(self.rate_limiter, self.batcher)

        # Statistics
        self.stats = {
            'total_alerts': 0,
            'rate_limited': 0,
            'batched': 0,
            'sent': 0,
            'failed': 0
        }

    async def send_alert(self, alert: Alert) -> bool:
        """Send alert through the advanced processing pipeline."""
        self.stats['total_alerts'] += 1

        try:
            # Add to priority queue for processing
            success = await self.priority_queue.enqueue_alert(alert, self._send_batch)
            return success
        except Exception as e:
            logger.error(f"Error in advanced alert manager: {e}")
            self.stats['failed'] += 1
            return False

    async def _send_batch(self, alerts: List[Alert]):
        """Send a batch of alerts through the base manager."""
        if len(alerts) == 1:
            # Single alert
            success = await self.base_manager.send_alert(alerts[0])
            if success:
                self.stats['sent'] += 1
            else:
                self.stats['failed'] += 1
        else:
            # Batched alerts
            self.stats['batched'] += len(alerts)

            # Create a summary alert for the batch
            batch_alert = self._create_batch_alert(alerts)
            success = await self.base_manager.send_alert(batch_alert)

            if success:
                self.stats['sent'] += 1
            else:
                self.stats['failed'] += 1

    def _create_batch_alert(self, alerts: List[Alert]) -> Alert:
        """Create a summary alert for a batch of alerts."""
        # Group by type and priority
        type_counts = defaultdict(int)
        priority_counts = defaultdict(int)

        for alert in alerts:
            type_counts[alert.alert_type.value] += 1
            priority_counts[alert.priority.value] += 1

        # Determine batch priority (highest in batch)
        batch_priority = max(alert.priority for alert in alerts)

        # Create summary
        type_summary = ", ".join([f"{count} {type_}" for type_, count in type_counts.items()])

        return Alert(
            alert_type=AlertType.SYSTEM,
            priority=batch_priority,
            title=f"Alert Batch Summary ({len(alerts)} alerts)",
            message=f"Batched alerts: {type_summary}",
            details={
                'batch_size': len(alerts),
                'type_breakdown': dict(type_counts),
                'priority_breakdown': dict(priority_counts),
                'time_range': {
                    'start': min(alert.timestamp for alert in alerts).isoformat(),
                    'end': max(alert.timestamp for alert in alerts).isoformat()
                },
                'individual_alerts': [
                    {
                        'type': alert.alert_type.value,
                        'priority': alert.priority.value,
                        'title': alert.title,
                        'timestamp': alert.timestamp.isoformat()
                    }
                    for alert in alerts
                ]
            },
            timestamp=datetime.now(timezone.utc),
            correlation_id=f"batch-{int(time.time())}"
        )

    def get_statistics(self) -> Dict[str, Any]:
        """Get comprehensive statistics."""
        queue_status = self.priority_queue.get_queue_status()

        return {
            'processing_stats': self.stats.copy(),
            'queue_status': queue_status,
            'rate_limiter_config': {
                'strategy': self.rate_limiter.config.strategy.value,
                'max_per_minute': self.rate_limiter.config.max_alerts_per_minute,
                'max_per_hour': self.rate_limiter.config.max_alerts_per_hour,
                'max_per_day': self.rate_limiter.config.max_alerts_per_day
            },
            'batch_config': {
                'enabled': self.batcher.config.enabled,
                'window_seconds': self.batcher.config.batch_window_seconds,
                'max_batch_size': self.batcher.config.max_batch_size,
                'similarity_threshold': self.batcher.config.similarity_threshold
            }
        }

    async def flush_and_shutdown(self):
        """Flush all pending alerts and shutdown gracefully."""
        logger.info("Flushing pending alerts and shutting down...")

        # Flush all batches
        await self.batcher.flush_all_batches(self._send_batch)

        # Wait for queue to empty (with timeout)
        timeout = 30  # 30 seconds
        start_time = time.time()

        while self.priority_queue.queue and (time.time() - start_time) < timeout:
            await asyncio.sleep(0.5)

        if self.priority_queue.queue:
            logger.warning(f"Shutdown timeout reached with {len(self.priority_queue.queue)} alerts still queued")

        logger.info("Advanced alert manager shutdown complete")
