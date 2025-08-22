"""
Alert Analytics and Metrics System.

Tracks alert frequency, patterns, response effectiveness, system performance impact,
and user engagement metrics to optimize the alert system.
"""

from __future__ import annotations

import json
import sqlite3
import statistics
from collections import defaultdict, Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional, Tuple
from enum import Enum
import logging

from .alert_manager import Alert, AlertType, AlertPriority

logger = logging.getLogger(__name__)

class MetricType(Enum):
    """Types of metrics to track."""
    FREQUENCY = "frequency"
    DELIVERY = "delivery"
    RESPONSE_TIME = "response_time"
    EFFECTIVENESS = "effectiveness"
    SYSTEM_IMPACT = "system_impact"
    USER_ENGAGEMENT = "user_engagement"

@dataclass
class AlertMetrics:
    """Comprehensive alert metrics."""
    total_alerts: int = 0
    successful_deliveries: int = 0
    failed_deliveries: int = 0
    avg_response_time_ms: float = 0.0
    delivery_success_rate: float = 0.0
    type_breakdown: Dict[str, int] = field(default_factory=dict)
    priority_breakdown: Dict[str, int] = field(default_factory=dict)
    hourly_distribution: Dict[int, int] = field(default_factory=dict)
    daily_distribution: Dict[str, int] = field(default_factory=dict)

@dataclass
class PerformanceMetrics:
    """System performance impact metrics."""
    avg_processing_time_ms: float = 0.0
    memory_usage_mb: float = 0.0
    cpu_usage_percent: float = 0.0
    queue_size: int = 0
    rate_limit_hits: int = 0
    batch_efficiency: float = 0.0

@dataclass
class EffectivenessMetrics:
    """Alert effectiveness metrics."""
    signal_accuracy: float = 0.0  # For signal alerts
    false_positive_rate: float = 0.0
    alert_fatigue_score: float = 0.0  # Based on frequency and user response
    optimal_frequency_score: float = 0.0
    user_satisfaction_score: float = 0.0

class AlertAnalytics:
    """Comprehensive alert analytics and metrics tracking."""
    
    def __init__(self, db_path: str = "database/paper_trading.db"):
        self.db_path = db_path
        self.metrics_cache = {}
        self.cache_ttl = 300  # 5 minutes
        self.last_cache_update = {}
    
    def get_database_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        return sqlite3.connect(self.db_path)
    
    def record_alert_metrics(self, alert: Alert, response_time_ms: int, 
                           delivery_success: bool, delivery_channels: List[str]):
        """Record metrics for an alert."""
        with self.get_database_connection() as conn:
            # Update daily statistics
            date_str = alert.timestamp.strftime('%Y-%m-%d')
            
            # Check if record exists
            cursor = conn.execute("""
                SELECT id, count, delivery_success_rate, avg_response_time_ms
                FROM alert_statistics
                WHERE date_utc = ? AND alert_type = ? AND priority = ?
            """, (date_str, alert.alert_type.value, alert.priority.value))
            
            existing = cursor.fetchone()
            
            if existing:
                # Update existing record
                record_id, current_count, current_success_rate, current_avg_time = existing
                new_count = current_count + 1
                
                # Calculate new success rate
                total_successful = int(current_count * current_success_rate) + (1 if delivery_success else 0)
                new_success_rate = total_successful / new_count
                
                # Calculate new average response time
                total_time = current_avg_time * current_count + response_time_ms
                new_avg_time = total_time / new_count
                
                conn.execute("""
                    UPDATE alert_statistics
                    SET count = ?, delivery_success_rate = ?, avg_response_time_ms = ?
                    WHERE id = ?
                """, (new_count, new_success_rate, new_avg_time, record_id))
            else:
                # Create new record
                conn.execute("""
                    INSERT INTO alert_statistics (
                        date_utc, alert_type, priority, count, 
                        delivery_success_rate, avg_response_time_ms, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    date_str, alert.alert_type.value, alert.priority.value, 1,
                    1.0 if delivery_success else 0.0, response_time_ms,
                    datetime.now(timezone.utc).isoformat()
                ))
            
            conn.commit()
    
    def get_alert_metrics(self, days: int = 30) -> AlertMetrics:
        """Get comprehensive alert metrics for the specified period."""
        cache_key = f"alert_metrics_{days}"
        
        # Check cache
        if self._is_cache_valid(cache_key):
            return self.metrics_cache[cache_key]
        
        with self.get_database_connection() as conn:
            start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime('%Y-%m-%d')
            
            # Get basic metrics
            cursor = conn.execute("""
                SELECT 
                    SUM(count) as total_alerts,
                    SUM(count * delivery_success_rate) as successful_deliveries,
                    AVG(avg_response_time_ms) as avg_response_time,
                    alert_type,
                    priority
                FROM alert_statistics
                WHERE date_utc >= ?
                GROUP BY alert_type, priority
            """, (start_date,))
            
            results = cursor.fetchall()
            
            total_alerts = sum(row[0] for row in results if row[0])
            successful_deliveries = sum(row[1] for row in results if row[1])
            failed_deliveries = total_alerts - successful_deliveries
            
            # Calculate averages
            avg_response_time = statistics.mean([row[2] for row in results if row[2]]) if results else 0.0
            delivery_success_rate = successful_deliveries / total_alerts if total_alerts > 0 else 0.0
            
            # Type and priority breakdowns
            type_breakdown = defaultdict(int)
            priority_breakdown = defaultdict(int)
            
            for row in results:
                if row[0]:  # total_alerts
                    type_breakdown[row[3]] += int(row[0])
                    priority_breakdown[row[4]] += int(row[0])
            
            # Get hourly distribution from alert_history
            cursor = conn.execute("""
                SELECT strftime('%H', timestamp_utc) as hour, COUNT(*) as count
                FROM alert_history
                WHERE date(timestamp_utc) >= ?
                GROUP BY hour
                ORDER BY hour
            """, (start_date,))
            
            hourly_distribution = {int(row[0]): row[1] for row in cursor.fetchall()}
            
            # Get daily distribution
            cursor = conn.execute("""
                SELECT date(timestamp_utc) as date, COUNT(*) as count
                FROM alert_history
                WHERE date(timestamp_utc) >= ?
                GROUP BY date
                ORDER BY date
            """, (start_date,))
            
            daily_distribution = {row[0]: row[1] for row in cursor.fetchall()}
            
            metrics = AlertMetrics(
                total_alerts=int(total_alerts),
                successful_deliveries=int(successful_deliveries),
                failed_deliveries=int(failed_deliveries),
                avg_response_time_ms=avg_response_time,
                delivery_success_rate=delivery_success_rate,
                type_breakdown=dict(type_breakdown),
                priority_breakdown=dict(priority_breakdown),
                hourly_distribution=hourly_distribution,
                daily_distribution=daily_distribution
            )
            
            # Cache the result
            self.metrics_cache[cache_key] = metrics
            self.last_cache_update[cache_key] = datetime.now(timezone.utc)
            
            return metrics
    
    def get_performance_metrics(self) -> PerformanceMetrics:
        """Get system performance impact metrics."""
        # This would typically integrate with system monitoring
        # For now, return basic metrics from database
        
        with self.get_database_connection() as conn:
            # Get recent performance data
            cursor = conn.execute("""
                SELECT AVG(avg_response_time_ms) as avg_processing_time
                FROM alert_statistics
                WHERE date_utc >= date('now', '-7 days')
            """)
            
            result = cursor.fetchone()
            avg_processing_time = result[0] if result and result[0] else 0.0
            
            # Calculate batch efficiency (placeholder)
            cursor = conn.execute("""
                SELECT COUNT(*) as batched_alerts
                FROM alert_history
                WHERE title LIKE '%Batch Summary%'
                AND date(timestamp_utc) >= date('now', '-7 days')
            """)
            
            batched_count = cursor.fetchone()[0] or 0
            
            cursor = conn.execute("""
                SELECT COUNT(*) as total_alerts
                FROM alert_history
                WHERE date(timestamp_utc) >= date('now', '-7 days')
            """)
            
            total_count = cursor.fetchone()[0] or 0
            batch_efficiency = batched_count / total_count if total_count > 0 else 0.0
            
            return PerformanceMetrics(
                avg_processing_time_ms=avg_processing_time,
                memory_usage_mb=0.0,  # Would need system monitoring integration
                cpu_usage_percent=0.0,  # Would need system monitoring integration
                queue_size=0,  # Would need queue monitoring integration
                rate_limit_hits=0,  # Would need rate limiter integration
                batch_efficiency=batch_efficiency
            )
    
    def get_effectiveness_metrics(self, days: int = 30) -> EffectivenessMetrics:
        """Get alert effectiveness metrics."""
        with self.get_database_connection() as conn:
            start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime('%Y-%m-%d')
            
            # Calculate alert fatigue score based on frequency
            cursor = conn.execute("""
                SELECT date_utc, SUM(count) as daily_count
                FROM alert_statistics
                WHERE date_utc >= ?
                GROUP BY date_utc
                ORDER BY date_utc
            """, (start_date,))
            
            daily_counts = [row[1] for row in cursor.fetchall()]
            
            if daily_counts:
                avg_daily_alerts = statistics.mean(daily_counts)
                max_daily_alerts = max(daily_counts)
                
                # Alert fatigue score: higher when there are many alerts or high variance
                alert_fatigue_score = min(avg_daily_alerts / 50, 1.0)  # Normalize to 0-1
                if len(daily_counts) > 1:
                    variance_factor = statistics.stdev(daily_counts) / avg_daily_alerts
                    alert_fatigue_score = min(alert_fatigue_score + variance_factor * 0.3, 1.0)
            else:
                alert_fatigue_score = 0.0
            
            # Calculate false positive rate (placeholder - would need user feedback)
            false_positive_rate = 0.1  # Assume 10% false positive rate
            
            # Calculate optimal frequency score
            optimal_frequency_score = max(0.0, 1.0 - alert_fatigue_score)
            
            return EffectivenessMetrics(
                signal_accuracy=0.85,  # Placeholder - would need trading outcome tracking
                false_positive_rate=false_positive_rate,
                alert_fatigue_score=alert_fatigue_score,
                optimal_frequency_score=optimal_frequency_score,
                user_satisfaction_score=0.8  # Placeholder - would need user feedback
            )
    
    def get_alert_patterns(self, days: int = 30) -> Dict[str, Any]:
        """Analyze alert patterns and trends."""
        with self.get_database_connection() as conn:
            start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime('%Y-%m-%d')
            
            # Get correlation patterns
            cursor = conn.execute("""
                SELECT correlation_id, COUNT(*) as count, alert_type
                FROM alert_history
                WHERE correlation_id IS NOT NULL
                AND date(timestamp_utc) >= ?
                GROUP BY correlation_id, alert_type
                HAVING count > 1
                ORDER BY count DESC
                LIMIT 10
            """, (start_date,))
            
            correlation_patterns = [
                {"correlation_id": row[0], "count": row[1], "alert_type": row[2]}
                for row in cursor.fetchall()
            ]
            
            # Get time-based patterns
            cursor = conn.execute("""
                SELECT 
                    strftime('%w', timestamp_utc) as day_of_week,
                    strftime('%H', timestamp_utc) as hour,
                    COUNT(*) as count
                FROM alert_history
                WHERE date(timestamp_utc) >= ?
                GROUP BY day_of_week, hour
                ORDER BY count DESC
                LIMIT 20
            """, (start_date,))
            
            time_patterns = [
                {"day_of_week": int(row[0]), "hour": int(row[1]), "count": row[2]}
                for row in cursor.fetchall()
            ]
            
            # Get alert type sequences
            cursor = conn.execute("""
                SELECT alert_type, priority, 
                       LAG(alert_type) OVER (ORDER BY timestamp_utc) as prev_type,
                       LAG(priority) OVER (ORDER BY timestamp_utc) as prev_priority
                FROM alert_history
                WHERE date(timestamp_utc) >= ?
                ORDER BY timestamp_utc
            """, (start_date,))
            
            sequences = []
            for row in cursor.fetchall():
                if row[2] and row[3]:  # Has previous alert
                    sequences.append({
                        "from": {"type": row[2], "priority": row[3]},
                        "to": {"type": row[0], "priority": row[1]}
                    })
            
            # Count sequence patterns
            sequence_counter = Counter(
                f"{seq['from']['type']}->{seq['to']['type']}" for seq in sequences
            )
            
            return {
                "correlation_patterns": correlation_patterns,
                "time_patterns": time_patterns,
                "sequence_patterns": [
                    {"sequence": seq, "count": count}
                    for seq, count in sequence_counter.most_common(10)
                ],
                "total_sequences": len(sequences)
            }
    
    def _is_cache_valid(self, cache_key: str) -> bool:
        """Check if cached data is still valid."""
        if cache_key not in self.metrics_cache:
            return False
        
        last_update = self.last_cache_update.get(cache_key)
        if not last_update:
            return False
        
        age = (datetime.now(timezone.utc) - last_update).total_seconds()
        return age < self.cache_ttl
    
    def generate_insights(self, days: int = 30) -> Dict[str, Any]:
        """Generate actionable insights from alert analytics."""
        metrics = self.get_alert_metrics(days)
        effectiveness = self.get_effectiveness_metrics(days)
        patterns = self.get_alert_patterns(days)
        
        insights = []
        
        # Delivery rate insights
        if metrics.delivery_success_rate < 0.9:
            insights.append({
                "type": "warning",
                "category": "delivery",
                "message": f"Low delivery success rate: {metrics.delivery_success_rate:.1%}",
                "recommendation": "Check email/SMS service configuration and network connectivity"
            })
        
        # Alert fatigue insights
        if effectiveness.alert_fatigue_score > 0.7:
            insights.append({
                "type": "warning",
                "category": "fatigue",
                "message": f"High alert fatigue score: {effectiveness.alert_fatigue_score:.2f}",
                "recommendation": "Consider increasing alert thresholds or implementing more aggressive batching"
            })
        
        # Frequency insights
        avg_daily = metrics.total_alerts / days if days > 0 else 0
        if avg_daily > 50:
            insights.append({
                "type": "info",
                "category": "frequency",
                "message": f"High alert frequency: {avg_daily:.1f} alerts/day",
                "recommendation": "Review alert thresholds and consider rate limiting adjustments"
            })
        
        # Pattern insights
        if patterns["correlation_patterns"]:
            top_correlation = patterns["correlation_patterns"][0]
            insights.append({
                "type": "info",
                "category": "patterns",
                "message": f"Most common correlation: {top_correlation['correlation_id']} ({top_correlation['count']} alerts)",
                "recommendation": "Investigate recurring issues causing correlated alerts"
            })
        
        return {
            "insights": insights,
            "summary": {
                "total_alerts": metrics.total_alerts,
                "success_rate": metrics.delivery_success_rate,
                "avg_response_time": metrics.avg_response_time_ms,
                "alert_fatigue": effectiveness.alert_fatigue_score,
                "days_analyzed": days
            }
        }
