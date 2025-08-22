"""
Test suite for Phase 6 advanced alert system features.

Tests the Alert Dashboard API, Rate Limiting, Batching, and Analytics components.
"""

import asyncio
import json
import pytest
import sqlite3
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch

# Import Phase 6 components
from .alert_api import AlertDashboardAPI, ManualAlertRequest
from .rate_limiter import (
    AlertRateLimiter, AlertBatcher, PriorityAlertQueue, AdvancedAlertManager,
    RateLimitConfig, BatchConfig, RateLimitStrategy
)
from .analytics import AlertAnalytics, MetricType
from .alert_manager import Alert, AlertType, AlertPriority

class TestAlertDashboardAPI:
    """Test the Alert Dashboard API functionality."""
    
    @pytest.fixture
    def temp_db(self):
        """Create a temporary database for testing."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        # Initialize database with schema
        conn = sqlite3.connect(db_path)
        
        # Create alert_history table
        conn.execute("""
            CREATE TABLE alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_type TEXT NOT NULL,
                priority TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                details_json TEXT,
                correlation_id TEXT,
                timestamp_utc TEXT NOT NULL,
                sent_via_email BOOLEAN DEFAULT 0,
                sent_via_sms BOOLEAN DEFAULT 0,
                delivery_status TEXT DEFAULT 'pending',
                created_at_utc TEXT NOT NULL
            )
        """)
        
        # Create alert_statistics table
        conn.execute("""
            CREATE TABLE alert_statistics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date_utc TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                priority TEXT NOT NULL,
                count INTEGER DEFAULT 0,
                delivery_success_rate REAL DEFAULT 0.0,
                avg_response_time_ms INTEGER DEFAULT 0,
                created_at_utc TEXT NOT NULL
            )
        """)
        
        conn.commit()
        conn.close()
        
        yield db_path
        
        # Cleanup
        Path(db_path).unlink(missing_ok=True)
    
    @pytest.fixture
    def dashboard_api(self, temp_db):
        """Create AlertDashboardAPI instance with test database."""
        return AlertDashboardAPI(db_path=temp_db)
    
    def test_store_alert_history(self, dashboard_api):
        """Test storing alert history."""
        alert = Alert(
            alert_type=AlertType.SIGNAL,
            priority=AlertPriority.HIGH,
            title="Test Signal Alert",
            message="Test message",
            details={"confidence": 0.85},
            timestamp=datetime.now(timezone.utc),
            correlation_id="test-123"
        )
        
        alert_id = dashboard_api.store_alert_history(
            alert, 
            delivery_status="sent",
            sent_via_email=True,
            sent_via_sms=False
        )
        
        assert alert_id > 0
        
        # Verify stored data
        history = dashboard_api.get_alert_history(limit=1)
        assert len(history) == 1
        assert history[0].alert_type == "signal"
        assert history[0].priority == "high"
        assert history[0].title == "Test Signal Alert"
        assert history[0].delivery_status == "sent"
        assert history[0].sent_via_email is True
        assert history[0].sent_via_sms is False
    
    def test_get_alert_history_filtering(self, dashboard_api):
        """Test alert history filtering and pagination."""
        # Create test alerts
        alerts = [
            Alert(AlertType.SIGNAL, AlertPriority.HIGH, "Signal 1", "Message 1", {}, datetime.now(timezone.utc)),
            Alert(AlertType.ERROR, AlertPriority.CRITICAL, "Error 1", "Message 2", {}, datetime.now(timezone.utc)),
            Alert(AlertType.SIGNAL, AlertPriority.MEDIUM, "Signal 2", "Message 3", {}, datetime.now(timezone.utc))
        ]
        
        for alert in alerts:
            dashboard_api.store_alert_history(alert, "sent", True, False)
        
        # Test type filtering
        signal_alerts = dashboard_api.get_alert_history(alert_type="signal")
        assert len(signal_alerts) == 2
        
        # Test priority filtering
        high_alerts = dashboard_api.get_alert_history(priority="high")
        assert len(high_alerts) == 1
        
        # Test pagination
        page1 = dashboard_api.get_alert_history(limit=2, offset=0)
        assert len(page1) == 2
        
        page2 = dashboard_api.get_alert_history(limit=2, offset=2)
        assert len(page2) == 1
    
    @pytest.mark.asyncio
    async def test_send_test_alert(self, dashboard_api):
        """Test manual alert sending."""
        # Mock alert manager
        mock_alert_manager = AsyncMock()
        mock_alert_manager.send_alert.return_value = True
        mock_alert_manager.email_service = Mock()
        mock_alert_manager.sms_service = None
        
        dashboard_api.alert_manager = mock_alert_manager
        
        request = ManualAlertRequest(
            alert_type="signal",
            priority="high",
            title="Test Alert",
            message="Test message",
            details={"test": True},
            test_mode=True
        )
        
        result = await dashboard_api.send_test_alert(request)
        
        assert result["success"] is True
        assert result["alert_id"] > 0
        assert result["delivery_status"] == "sent"
        assert "response_time_ms" in result
        
        # Verify alert was sent
        mock_alert_manager.send_alert.assert_called_once()

class TestRateLimiter:
    """Test the rate limiting functionality."""
    
    def test_rate_limit_config(self):
        """Test rate limit configuration."""
        config = RateLimitConfig(
            max_alerts_per_minute=5,
            max_alerts_per_hour=50,
            strategy=RateLimitStrategy.SLIDING_WINDOW
        )
        
        rate_limiter = AlertRateLimiter(config)
        assert rate_limiter.config.max_alerts_per_minute == 5
        assert rate_limiter.config.strategy == RateLimitStrategy.SLIDING_WINDOW
    
    def test_cooldown_period(self):
        """Test cooldown period enforcement."""
        config = RateLimitConfig(cooldown_seconds={AlertType.SIGNAL: 10})
        rate_limiter = AlertRateLimiter(config)
        
        alert = Alert(
            AlertType.SIGNAL, AlertPriority.MEDIUM, "Test", "Test", {},
            datetime.now(timezone.utc)
        )
        
        # First alert should not be rate limited
        assert not rate_limiter.is_rate_limited(alert)
        
        # Record the alert
        rate_limiter.record_alert(alert, True)
        
        # Second alert immediately should be rate limited
        assert rate_limiter.is_rate_limited(alert)
    
    def test_priority_multipliers(self):
        """Test priority-based rate limiting."""
        config = RateLimitConfig(
            max_alerts_per_hour=10,
            strategy=RateLimitStrategy.SLIDING_WINDOW,
            cooldown_seconds={AlertType.ERROR: 0, AlertType.SIGNAL: 0},  # Disable cooldown for test
            priority_multipliers={
                AlertPriority.LOW: 0.5,
                AlertPriority.CRITICAL: 2.0
            }
        )
        rate_limiter = AlertRateLimiter(config)

        # Test low priority alerts first (should be limited at 5 alerts)
        low_alert = Alert(
            AlertType.SIGNAL, AlertPriority.LOW, "Low", "Low", {},
            datetime.now(timezone.utc)
        )

        # Record 6 low priority alerts (exceeds 10 * 0.5 = 5)
        for _ in range(6):
            rate_limiter.record_alert(low_alert, True)

        # Low priority should be limited
        assert rate_limiter.is_rate_limited(low_alert)

        # Create a fresh rate limiter for critical alerts
        rate_limiter_critical = AlertRateLimiter(config)

        critical_alert = Alert(
            AlertType.ERROR, AlertPriority.CRITICAL, "Critical", "Critical", {},
            datetime.now(timezone.utc)
        )

        # Record 15 critical alerts (still under 10 * 2.0 = 20)
        for _ in range(15):
            rate_limiter_critical.record_alert(critical_alert, True)

        # Critical should still be allowed
        assert not rate_limiter_critical.is_rate_limited(critical_alert)

class TestAlertBatcher:
    """Test the alert batching functionality."""
    
    @pytest.mark.asyncio
    async def test_batch_similar_alerts(self):
        """Test batching of similar alerts."""
        config = BatchConfig(
            enabled=True,
            batch_window_seconds=1,  # Short window for testing
            max_batch_size=3
        )
        
        batcher = AlertBatcher(config)
        sent_batches = []
        
        async def mock_send_callback(alerts):
            sent_batches.append(alerts)
        
        # Create similar alerts
        alerts = [
            Alert(AlertType.SIGNAL, AlertPriority.MEDIUM, "Signal Alert", "Message", {}, datetime.now(timezone.utc)),
            Alert(AlertType.SIGNAL, AlertPriority.MEDIUM, "Signal Alert", "Message", {}, datetime.now(timezone.utc)),
            Alert(AlertType.SIGNAL, AlertPriority.MEDIUM, "Signal Alert", "Message", {}, datetime.now(timezone.utc))
        ]
        
        # Add alerts to batcher
        for alert in alerts:
            await batcher.add_alert(alert, mock_send_callback)
        
        # Should trigger batch send due to max_batch_size
        assert len(sent_batches) == 1
        assert len(sent_batches[0]) == 3
    
    @pytest.mark.asyncio
    async def test_critical_alert_immediate_send(self):
        """Test that critical alerts are sent immediately."""
        config = BatchConfig(
            enabled=True,
            batch_window_seconds=10,  # Long window
            max_batch_size=5
        )
        
        batcher = AlertBatcher(config)
        sent_batches = []
        
        async def mock_send_callback(alerts):
            sent_batches.append(alerts)
        
        # Add critical alert
        critical_alert = Alert(
            AlertType.ERROR, AlertPriority.CRITICAL, "Critical Error", "Critical", {},
            datetime.now(timezone.utc)
        )
        
        await batcher.add_alert(critical_alert, mock_send_callback)
        
        # Should be sent immediately
        assert len(sent_batches) == 1
        assert len(sent_batches[0]) == 1
        assert sent_batches[0][0].priority == AlertPriority.CRITICAL

class TestAlertAnalytics:
    """Test the alert analytics functionality."""
    
    @pytest.fixture
    def temp_db_with_data(self):
        """Create a temporary database with test data."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        conn = sqlite3.connect(db_path)
        
        # Create tables
        conn.execute("""
            CREATE TABLE alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_type TEXT NOT NULL,
                priority TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                details_json TEXT,
                correlation_id TEXT,
                timestamp_utc TEXT NOT NULL,
                sent_via_email BOOLEAN DEFAULT 0,
                sent_via_sms BOOLEAN DEFAULT 0,
                delivery_status TEXT DEFAULT 'pending',
                created_at_utc TEXT NOT NULL
            )
        """)
        
        conn.execute("""
            CREATE TABLE alert_statistics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date_utc TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                priority TEXT NOT NULL,
                count INTEGER DEFAULT 0,
                delivery_success_rate REAL DEFAULT 0.0,
                avg_response_time_ms INTEGER DEFAULT 0,
                created_at_utc TEXT NOT NULL
            )
        """)
        
        # Insert test data
        test_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        
        conn.execute("""
            INSERT INTO alert_statistics 
            (date_utc, alert_type, priority, count, delivery_success_rate, avg_response_time_ms, created_at_utc)
            VALUES (?, 'signal', 'high', 10, 0.9, 150, ?)
        """, (test_date, datetime.now(timezone.utc).isoformat()))
        
        conn.execute("""
            INSERT INTO alert_statistics 
            (date_utc, alert_type, priority, count, delivery_success_rate, avg_response_time_ms, created_at_utc)
            VALUES (?, 'error', 'critical', 5, 0.8, 200, ?)
        """, (test_date, datetime.now(timezone.utc).isoformat()))
        
        # Insert alert history
        for i in range(15):
            timestamp = (datetime.now(timezone.utc) - timedelta(hours=i)).isoformat()
            conn.execute("""
                INSERT INTO alert_history 
                (alert_type, priority, title, message, timestamp_utc, delivery_status, created_at_utc)
                VALUES ('signal', 'high', 'Test Alert', 'Test message', ?, 'sent', ?)
            """, (timestamp, datetime.now(timezone.utc).isoformat()))
        
        conn.commit()
        conn.close()
        
        yield db_path
        
        Path(db_path).unlink(missing_ok=True)
    
    def test_get_alert_metrics(self, temp_db_with_data):
        """Test getting alert metrics."""
        analytics = AlertAnalytics(temp_db_with_data)
        metrics = analytics.get_alert_metrics(days=1)
        
        assert metrics.total_alerts == 15  # 10 + 5 from statistics
        assert metrics.delivery_success_rate > 0
        assert metrics.avg_response_time_ms > 0
        assert 'signal' in metrics.type_breakdown
        assert 'error' in metrics.type_breakdown
        assert 'high' in metrics.priority_breakdown
        assert 'critical' in metrics.priority_breakdown
    
    def test_record_alert_metrics(self, temp_db_with_data):
        """Test recording alert metrics."""
        analytics = AlertAnalytics(temp_db_with_data)
        
        alert = Alert(
            AlertType.PERFORMANCE, AlertPriority.MEDIUM, "Performance Alert", "Test", {},
            datetime.now(timezone.utc)
        )
        
        analytics.record_alert_metrics(alert, 100, True, ["email"])
        
        # Verify the metric was recorded
        metrics = analytics.get_alert_metrics(days=1)
        assert 'performance' in metrics.type_breakdown
    
    def test_generate_insights(self, temp_db_with_data):
        """Test generating actionable insights."""
        analytics = AlertAnalytics(temp_db_with_data)
        insights = analytics.generate_insights(days=1)
        
        assert 'insights' in insights
        assert 'summary' in insights
        assert insights['summary']['total_alerts'] > 0
        assert 'success_rate' in insights['summary']
        assert 'avg_response_time' in insights['summary']

class TestAdvancedAlertManager:
    """Test the advanced alert manager integration."""
    
    @pytest.mark.asyncio
    async def test_advanced_alert_manager_integration(self):
        """Test the complete advanced alert manager."""
        # Mock base alert manager
        mock_base_manager = AsyncMock()
        mock_base_manager.send_alert.return_value = True
        
        # Create advanced manager
        rate_config = RateLimitConfig(max_alerts_per_minute=5)
        batch_config = BatchConfig(enabled=True, batch_window_seconds=1)
        
        advanced_manager = AdvancedAlertManager(
            mock_base_manager, rate_config, batch_config
        )
        
        # Send test alert
        alert = Alert(
            AlertType.SIGNAL, AlertPriority.HIGH, "Test Alert", "Test", {},
            datetime.now(timezone.utc)
        )
        
        success = await advanced_manager.send_alert(alert)
        assert success
        
        # Check statistics
        stats = advanced_manager.get_statistics()
        assert stats['processing_stats']['total_alerts'] == 1
        assert 'queue_status' in stats
        assert 'rate_limiter_config' in stats
        assert 'batch_config' in stats

if __name__ == "__main__":
    # Run basic tests
    pytest.main([__file__, "-v"])
