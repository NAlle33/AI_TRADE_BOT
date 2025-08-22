"""
Phase 6 Integration Example: Advanced Alert System Features

Demonstrates how to use the Alert Dashboard API, Rate Limiting, Batching, 
and Analytics components together in a production environment.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

# Import Phase 6 components
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from alerts import (
    AlertManager, Alert, AlertType, AlertPriority,
    AlertDashboardAPI, AdvancedAlertManager, AlertAnalytics,
    RateLimitConfig, BatchConfig, RateLimitStrategy,
    load_alert_config
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class Phase6AlertSystemDemo:
    """Demonstration of Phase 6 advanced alert system features."""
    
    def __init__(self):
        self.config_path = "config/alert_config.yaml"
        self.db_path = "database/paper_trading.db"
        
        # Initialize components
        self.alert_config = None
        self.base_alert_manager = None
        self.advanced_alert_manager = None
        self.dashboard_api = None
        self.analytics = None
    
    def _initialize_database(self):
        """Initialize database with required tables for Phase 6."""
        import sqlite3
        from pathlib import Path

        # Ensure database directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(self.db_path)

        # Create alert_history table if it doesn't exist
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alert_history (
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

        # Create alert_statistics table if it doesn't exist
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alert_statistics (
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
        logger.info("Database initialized with Phase 6 tables")

    async def initialize(self):
        """Initialize all Phase 6 components."""
        logger.info("Initializing Phase 6 Alert System...")

        # Initialize database first
        self._initialize_database()

        # Load configuration
        try:
            self.alert_config = load_alert_config(self.config_path)
            logger.info("Alert configuration loaded successfully")
        except Exception as e:
            logger.warning(f"Could not load alert config: {e}")
            self.alert_config = {"alerts": {"enabled": True}}
        
        # Initialize base alert manager
        self.base_alert_manager = AlertManager(self.alert_config.get('alerts', {}))
        
        # Configure advanced features
        rate_limit_config = RateLimitConfig(
            max_alerts_per_minute=10,
            max_alerts_per_hour=100,
            max_alerts_per_day=500,
            strategy=RateLimitStrategy.ADAPTIVE,
            cooldown_seconds={
                AlertType.SIGNAL: 60,
                AlertType.PERFORMANCE: 300,
                AlertType.ERROR: 30,
                AlertType.SYSTEM: 120
            }
        )
        
        batch_config = BatchConfig(
            enabled=True,
            batch_window_seconds=300,  # 5 minutes
            max_batch_size=10,
            similarity_threshold=0.8,
            batch_similar_alerts=True,
            batch_by_type=True
        )
        
        # Initialize advanced alert manager
        self.advanced_alert_manager = AdvancedAlertManager(
            self.base_alert_manager,
            rate_limit_config,
            batch_config
        )
        
        # Initialize dashboard API
        self.dashboard_api = AlertDashboardAPI(
            db_path=self.db_path,
            config_path=self.config_path
        )
        
        # Initialize analytics
        self.analytics = AlertAnalytics(self.db_path)
        
        logger.info("Phase 6 Alert System initialized successfully")
    
    async def demonstrate_advanced_alerting(self):
        """Demonstrate advanced alerting with rate limiting and batching."""
        logger.info("Demonstrating advanced alerting features...")
        
        # Create various test alerts
        test_alerts = [
            Alert(
                AlertType.SIGNAL, AlertPriority.HIGH,
                "High Confidence Signal", "BTC/USD LONG signal with 85% confidence",
                {"symbol": "BTC/USD", "confidence": 0.85, "signal": "LONG"},
                datetime.now(timezone.utc), "signal-001"
            ),
            Alert(
                AlertType.SIGNAL, AlertPriority.HIGH,
                "High Confidence Signal", "ETH/USD LONG signal with 82% confidence",
                {"symbol": "ETH/USD", "confidence": 0.82, "signal": "LONG"},
                datetime.now(timezone.utc), "signal-002"
            ),
            Alert(
                AlertType.PERFORMANCE, AlertPriority.MEDIUM,
                "Daily Performance Summary", "Portfolio gained 2.5% today",
                {"daily_pnl": 0.025, "total_trades": 15, "win_rate": 0.73},
                datetime.now(timezone.utc), "perf-001"
            ),
            Alert(
                AlertType.ERROR, AlertPriority.CRITICAL,
                "Database Connection Error", "Failed to connect to trading database",
                {"error": "Connection timeout", "retry_count": 3},
                datetime.now(timezone.utc), "error-001"
            ),
            Alert(
                AlertType.SYSTEM, AlertPriority.LOW,
                "System Health Check", "All systems operational",
                {"cpu_usage": 0.45, "memory_usage": 0.62, "disk_usage": 0.78},
                datetime.now(timezone.utc), "health-001"
            )
        ]
        
        # Send alerts through advanced manager
        for alert in test_alerts:
            success = await self.advanced_alert_manager.send_alert(alert)
            logger.info(f"Alert sent: {alert.title} - Success: {success}")
            
            # Small delay between alerts
            await asyncio.sleep(0.5)
        
        # Wait for batching to complete
        await asyncio.sleep(2)
        
        # Show statistics
        stats = self.advanced_alert_manager.get_statistics()
        logger.info(f"Advanced Alert Manager Statistics: {json.dumps(stats, indent=2)}")
    
    async def demonstrate_dashboard_api(self):
        """Demonstrate dashboard API functionality."""
        logger.info("Demonstrating Dashboard API features...")
        
        # Get alert history
        history = self.dashboard_api.get_alert_history(limit=10)
        logger.info(f"Retrieved {len(history)} alerts from history")
        
        # Get alert statistics
        statistics = self.dashboard_api.get_alert_statistics(days=7)
        logger.info(f"Retrieved statistics for {len(statistics)} alert types")
        
        # Send a test alert through the API
        from alerts.alert_api import ManualAlertRequest
        
        test_request = ManualAlertRequest(
            alert_type="system",
            priority="medium",
            title="API Test Alert",
            message="This is a test alert sent through the Dashboard API",
            details={"test": True, "api_version": "1.0"},
            test_mode=True
        )
        
        try:
            result = await self.dashboard_api.send_test_alert(test_request)
            logger.info(f"Test alert sent via API: {result}")
        except Exception as e:
            logger.error(f"Failed to send test alert: {e}")
        
        # Get configuration
        config = self.dashboard_api.get_alert_configuration()
        logger.info(f"Current alert configuration: {json.dumps(config, indent=2, default=str)}")
    
    async def demonstrate_analytics(self):
        """Demonstrate analytics and insights generation."""
        logger.info("Demonstrating Analytics features...")
        
        # Get comprehensive metrics
        metrics = self.analytics.get_alert_metrics(days=30)
        logger.info(f"Alert Metrics (30 days):")
        logger.info(f"  Total alerts: {metrics.total_alerts}")
        logger.info(f"  Success rate: {metrics.delivery_success_rate:.2%}")
        logger.info(f"  Avg response time: {metrics.avg_response_time_ms:.1f}ms")
        logger.info(f"  Type breakdown: {metrics.type_breakdown}")
        logger.info(f"  Priority breakdown: {metrics.priority_breakdown}")
        
        # Get performance metrics
        performance = self.analytics.get_performance_metrics()
        logger.info(f"Performance Metrics:")
        logger.info(f"  Avg processing time: {performance.avg_processing_time_ms:.1f}ms")
        logger.info(f"  Batch efficiency: {performance.batch_efficiency:.2%}")
        
        # Get effectiveness metrics
        effectiveness = self.analytics.get_effectiveness_metrics(days=30)
        logger.info(f"Effectiveness Metrics:")
        logger.info(f"  Alert fatigue score: {effectiveness.alert_fatigue_score:.2f}")
        logger.info(f"  Optimal frequency score: {effectiveness.optimal_frequency_score:.2f}")
        logger.info(f"  False positive rate: {effectiveness.false_positive_rate:.2%}")
        
        # Get alert patterns
        patterns = self.analytics.get_alert_patterns(days=30)
        logger.info(f"Alert Patterns:")
        logger.info(f"  Correlation patterns: {len(patterns['correlation_patterns'])}")
        logger.info(f"  Time patterns: {len(patterns['time_patterns'])}")
        logger.info(f"  Sequence patterns: {len(patterns['sequence_patterns'])}")
        
        # Generate insights
        insights = self.analytics.generate_insights(days=30)
        logger.info(f"Generated Insights:")
        for insight in insights['insights']:
            logger.info(f"  [{insight['type'].upper()}] {insight['category']}: {insight['message']}")
            logger.info(f"    Recommendation: {insight['recommendation']}")
        
        logger.info(f"Summary: {insights['summary']}")
    
    async def demonstrate_rate_limiting(self):
        """Demonstrate rate limiting in action."""
        logger.info("Demonstrating Rate Limiting...")
        
        # Create many similar alerts to trigger rate limiting
        spam_alerts = []
        for i in range(20):
            alert = Alert(
                AlertType.SIGNAL, AlertPriority.LOW,
                f"Spam Alert {i}", f"This is spam alert number {i}",
                {"spam_id": i}, datetime.now(timezone.utc)
            )
            spam_alerts.append(alert)
        
        # Send alerts rapidly
        sent_count = 0
        rate_limited_count = 0
        
        for alert in spam_alerts:
            success = await self.advanced_alert_manager.send_alert(alert)
            if success:
                sent_count += 1
            else:
                rate_limited_count += 1
            
            # Very small delay
            await asyncio.sleep(0.1)
        
        logger.info(f"Rate limiting results: {sent_count} sent, {rate_limited_count} rate limited")
        
        # Show final statistics
        stats = self.advanced_alert_manager.get_statistics()
        logger.info(f"Final statistics: {stats['processing_stats']}")
    
    async def run_complete_demo(self):
        """Run the complete Phase 6 demonstration."""
        logger.info("Starting Phase 6 Alert System Complete Demo")
        logger.info("=" * 60)
        
        try:
            # Initialize system
            await self.initialize()
            
            # Run demonstrations
            await self.demonstrate_advanced_alerting()
            await asyncio.sleep(1)
            
            await self.demonstrate_dashboard_api()
            await asyncio.sleep(1)
            
            await self.demonstrate_analytics()
            await asyncio.sleep(1)
            
            await self.demonstrate_rate_limiting()
            
            # Graceful shutdown
            if self.advanced_alert_manager:
                await self.advanced_alert_manager.flush_and_shutdown()
            
            logger.info("=" * 60)
            logger.info("Phase 6 Alert System Demo completed successfully!")
            
        except Exception as e:
            logger.error(f"Demo failed with error: {e}")
            raise

async def main():
    """Main entry point for the demo."""
    demo = Phase6AlertSystemDemo()
    await demo.run_complete_demo()

if __name__ == "__main__":
    # Run the demo
    asyncio.run(main())
