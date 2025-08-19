"""
Production integration tests for validating system integration under load conditions.
Tests the complete system with all production optimizations enabled.
"""
import pytest
import asyncio
import time
import threading
import sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch
import psutil
import os

# Import system components
import sys
sys.path.append(str(Path(__file__).parent.parent.parent))

from paper_trading_bot_async import AsyncPaperTradingBot
from config.security_config import config_manager
from monitoring.production_monitor import get_production_monitor
from database.connection_pool import get_connection_pool, shutdown_connection_pool
from security.audit_logger import get_audit_logger, AuditEventType
from dashboard.api import app
from fastapi.testclient import TestClient

class TestProductionIntegration:
    """Integration tests for production-ready system."""
    
    @pytest.fixture(autouse=True)
    def setup_test_environment(self):
        """Setup test environment with production configurations."""
        # Set test environment
        os.environ["ENVIRONMENT"] = "testing"
        os.environ["DASHBOARD_API_KEY"] = "test-api-key-32-characters-long"
        os.environ["JWT_SECRET"] = "test-jwt-secret-32-characters-long"
        os.environ["TWELVE_DATA_API_KEY"] = "test-twelve-data-key"
        
        # Create test directories
        test_dir = Path("test_data")
        test_dir.mkdir(exist_ok=True)
        
        yield
        
        # Cleanup
        shutdown_connection_pool()
        if test_dir.exists():
            import shutil
            shutil.rmtree(test_dir)
    
    def test_security_configuration_validation(self):
        """Test security configuration validation."""
        # Test configuration validation
        validation_result = config_manager.validate_configuration()
        
        assert validation_result["status"] in ["valid", "invalid"]
        assert "issues" in validation_result
        assert "warnings" in validation_result
        
        # Test security config
        security_config = config_manager.get_security_config()
        assert security_config.api_key == "test-api-key-32-characters-long"
        assert security_config.jwt_secret == "test-jwt-secret-32-characters-long"
    
    def test_database_connection_pool_performance(self):
        """Test database connection pool under load."""
        db_path = "test_data/test_pool.db"
        
        # Initialize connection pool
        pool = get_connection_pool(db_path, pool_size=5, max_connections=10)
        
        # Create test table
        with pool.get_connection() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS test_table (id INTEGER, value TEXT)")
            conn.commit()
        
        # Test concurrent access
        def worker_function(worker_id, iterations=100):
            for i in range(iterations):
                with pool.get_connection() as conn:
                    conn.execute("INSERT INTO test_table (id, value) VALUES (?, ?)", 
                               (worker_id * 1000 + i, f"worker_{worker_id}_value_{i}"))
                    conn.commit()
        
        # Run concurrent workers
        threads = []
        start_time = time.time()
        
        for worker_id in range(5):
            thread = threading.Thread(target=worker_function, args=(worker_id, 50))
            threads.append(thread)
            thread.start()
        
        for thread in threads:
            thread.join()
        
        end_time = time.time()
        
        # Verify results
        with pool.get_connection() as conn:
            result = conn.execute("SELECT COUNT(*) FROM test_table").fetchone()
            assert result[0] == 250  # 5 workers * 50 iterations
        
        # Check performance
        total_time = end_time - start_time
        assert total_time < 10.0, f"Connection pool performance too slow: {total_time:.2f}s"
        
        # Check pool statistics
        stats = pool.get_stats()
        assert stats["total_connections"] <= 10
        assert stats["failed_connections"] == 0
    
    def test_production_monitoring_system(self):
        """Test production monitoring system functionality."""
        monitor_config = {
            "retention_hours": 1,
            "collection_interval": 1,
            "webhook_url": None
        }
        
        monitor = get_production_monitor(monitor_config)
        monitor.start()
        
        try:
            # Record test metrics
            monitor.record_business_metric("test_metric", 100.0)
            monitor.record_business_metric("test_metric", 150.0)
            monitor.record_business_metric("test_metric", 200.0)
            
            # Wait for collection
            time.sleep(2)
            
            # Check metrics
            summary = monitor.get_metrics_summary(hours=1)
            assert "test_metric" in summary
            assert summary["test_metric"]["count"] == 3
            assert summary["test_metric"]["avg"] == 150.0
            
            # Check system status
            status = monitor.get_system_status()
            assert "uptime_hours" in status
            assert "cpu_usage" in status
            assert "memory_usage" in status
            assert status["monitoring_status"] == "active"
            
        finally:
            monitor.stop()
    
    def test_audit_logging_system(self):
        """Test security audit logging system."""
        audit_logger = get_audit_logger()
        
        # Test different event types
        auth_event_id = audit_logger.log_authentication(
            user_id="test_user",
            outcome="success",
            source_ip="127.0.0.1",
            details={"method": "api_key"}
        )
        
        api_event_id = audit_logger.log_api_access(
            endpoint="/api/health",
            method="GET",
            outcome="success",
            user_id="test_user",
            source_ip="127.0.0.1",
            response_code=200
        )
        
        violation_event_id = audit_logger.log_security_violation(
            violation_type="rate_limit_exceeded",
            description="Too many requests from IP",
            source_ip="192.168.1.100"
        )
        
        # Verify events were logged
        assert len(auth_event_id) == 16  # Event ID length
        assert len(api_event_id) == 16
        assert len(violation_event_id) == 16
        
        # Test event retrieval
        events = audit_logger.get_events(min_risk_score=0)
        assert len(events) >= 3
        
        # Test integrity verification
        integrity_result = audit_logger.verify_integrity()
        assert "status" in integrity_result
    
    def test_dashboard_api_security(self):
        """Test dashboard API security features."""
        client = TestClient(app)
        
        # Test without authentication (should fail if auth enabled)
        response = client.get("/api/health")
        # Response depends on auth configuration
        
        # Test with authentication
        headers = {"Authorization": "Bearer test-api-key-32-characters-long"}
        response = client.get("/api/health", headers=headers)
        
        # Test rate limiting
        responses = []
        for i in range(35):  # Exceed rate limit
            response = client.get("/api/health", headers=headers)
            responses.append(response.status_code)
        
        # Should have some rate limited responses
        rate_limited = [r for r in responses if r == 429]
        assert len(rate_limited) > 0, "Rate limiting not working"
        
        # Test CORS headers
        response = client.options("/api/health")
        assert "access-control-allow-origin" in response.headers
    
    @pytest.mark.asyncio
    async def test_async_bot_integration(self):
        """Test async bot integration with all production components."""
        # Create test configuration
        test_config = {
            "database": {"path": "test_data/test_bot.db"},
            "trading": {
                "initial_capital": 10000.0,
                "symbol": "BTCUSD",
                "timeframe": "4h",
                "risk": {"kelly_fraction": 0.25}
            },
            "data": {"api_key": "test-key"}
        }
        
        # Create config file
        config_path = Path("test_data/test_config.yaml")
        import yaml
        with open(config_path, 'w') as f:
            yaml.dump(test_config, f)
        
        # Initialize bot
        bot = AsyncPaperTradingBot(config_path)
        
        try:
            # Test initialization
            await bot.initialize(use_replay=True, duration_minutes=10)
            
            # Verify components are initialized
            assert bot.db is not None
            assert bot.scheduler is not None
            assert bot.bar_processor is not None
            assert bot.health_checker is not None
            assert bot.monitor is not None
            
            # Test configuration loading
            assert bot.config["trading"]["initial_capital"] == 10000.0
            
            # Test health check
            health_results = bot.health_checker.check_all()
            overall_health = bot.health_checker.get_overall_health(health_results)
            assert overall_health in ["healthy", "warning", "critical"]
            
        finally:
            await bot.shutdown()
    
    def test_memory_usage_under_load(self):
        """Test memory usage stability under load conditions."""
        import psutil
        import gc
        
        process = psutil.Process()
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB
        
        # Simulate load with database operations
        db_path = "test_data/test_memory.db"
        pool = get_connection_pool(db_path, pool_size=10)
        
        # Create test data
        with pool.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS load_test (
                    id INTEGER PRIMARY KEY,
                    data TEXT,
                    timestamp REAL
                )
            """)
            conn.commit()
        
        # Perform intensive operations
        for batch in range(10):
            with pool.get_connection() as conn:
                for i in range(1000):
                    conn.execute(
                        "INSERT INTO load_test (data, timestamp) VALUES (?, ?)",
                        (f"test_data_{batch}_{i}", time.time())
                    )
                conn.commit()
            
            # Force garbage collection
            gc.collect()
            
            # Check memory usage
            current_memory = process.memory_info().rss / 1024 / 1024
            memory_growth = current_memory - initial_memory
            
            # Memory growth should be reasonable
            assert memory_growth < 100, f"Excessive memory growth: {memory_growth:.1f}MB"
        
        # Final memory check
        final_memory = process.memory_info().rss / 1024 / 1024
        total_growth = final_memory - initial_memory
        assert total_growth < 150, f"Total memory growth too high: {total_growth:.1f}MB"
    
    def test_error_recovery_and_resilience(self):
        """Test system error recovery and resilience."""
        # Test database connection recovery
        db_path = "test_data/test_recovery.db"
        pool = get_connection_pool(db_path, pool_size=3)
        
        # Create test table
        with pool.get_connection() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS recovery_test (id INTEGER, value TEXT)")
            conn.commit()
        
        # Simulate connection failures
        original_create_connection = pool._create_connection
        
        def failing_create_connection():
            raise sqlite3.OperationalError("Simulated connection failure")
        
        # Test recovery mechanism
        pool._create_connection = failing_create_connection
        
        with pytest.raises(sqlite3.OperationalError):
            with pool.get_connection() as conn:
                conn.execute("SELECT 1")
        
        # Restore connection creation
        pool._create_connection = original_create_connection
        
        # Verify recovery
        with pool.get_connection() as conn:
            result = conn.execute("SELECT 1").fetchone()
            assert result[0] == 1
    
    def test_configuration_hot_reload(self):
        """Test configuration hot reload functionality."""
        # Create initial config
        config_path = Path("test_data/hot_reload_config.yaml")
        initial_config = {
            "test_value": 100,
            "nested": {"value": "initial"}
        }
        
        import yaml
        with open(config_path, 'w') as f:
            yaml.dump(initial_config, f)
        
        # Load configuration
        from config.environment_manager import EnvironmentManager
        env_manager = EnvironmentManager(config_path.parent)
        
        # Verify initial load
        config = env_manager.get_config()
        assert config.config.get("test_value") == 100
        
        # Modify configuration
        updated_config = {
            "test_value": 200,
            "nested": {"value": "updated"}
        }
        
        with open(config_path, 'w') as f:
            yaml.dump(updated_config, f)
        
        # Reload configuration
        env_manager._load_configurations()
        updated_config_obj = env_manager.get_config()
        
        # Verify update
        assert updated_config_obj.config.get("test_value") == 200
        assert updated_config_obj.config.get("nested", {}).get("value") == "updated"
    
    def test_graceful_degradation(self):
        """Test system graceful degradation under adverse conditions."""
        # Test with limited resources
        monitor = get_production_monitor({"collection_interval": 0.1})
        monitor.start()
        
        try:
            # Simulate high CPU usage
            def cpu_intensive_task():
                end_time = time.time() + 2
                while time.time() < end_time:
                    _ = sum(i * i for i in range(1000))
            
            # Run CPU intensive task
            thread = threading.Thread(target=cpu_intensive_task)
            thread.start()
            thread.join()
            
            # Check if monitoring detected high CPU
            time.sleep(1)  # Allow monitoring to collect data
            
            status = monitor.get_system_status()
            cpu_usage = status.get("cpu_usage", {}).get("latest", 0)
            
            # System should continue functioning despite high CPU
            assert status["monitoring_status"] == "active"
            
        finally:
            monitor.stop()

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
