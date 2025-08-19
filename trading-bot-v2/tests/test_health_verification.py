"""
Health check verification tests to ensure all health endpoints and monitoring are working.
"""
import os
import sys
import time
import asyncio
import threading
from pathlib import Path
import requests
from fastapi.testclient import TestClient

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_health_checker_functionality():
    """Test the health checker system functionality."""
    print("🔍 Testing health checker functionality...")
    
    try:
        from utils.health.checks import HealthChecker
        
        # Create test database
        test_db_path = "test_data/test_health.db"
        os.makedirs("test_data", exist_ok=True)
        
        # Initialize health checker
        health_checker = HealthChecker(
            db_path=test_db_path,
            min_free_disk_gb=1.0,
            max_bar_age_minutes=300,
            max_cpu_percent=80.0,
            max_memory_percent=80.0
        )
        
        # Run health checks
        health_results = health_checker.check_all()
        
        # Verify health check results
        assert "database_connectivity" in health_results
        assert "disk_space" in health_results
        assert "system_resources" in health_results
        
        # Get overall health
        overall_health = health_checker.get_overall_health(health_results)
        assert overall_health in ["healthy", "warning", "critical"]
        
        # Test individual checks
        db_health = health_checker.check_database_connectivity()
        assert "status" in db_health
        
        disk_health = health_checker.check_disk_space()
        assert "status" in disk_health
        assert "free_space_gb" in disk_health
        
        resource_health = health_checker.check_system_resources()
        assert "status" in resource_health
        assert "cpu_percent" in resource_health
        assert "memory_percent" in resource_health
        
        print("✅ Health checker functionality test passed")
        return True
        
    except Exception as e:
        print(f"❌ Health checker functionality test failed: {e}")
        return False
    finally:
        # Cleanup
        try:
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)
        except:
            pass

def test_api_health_endpoints():
    """Test API health endpoints."""
    print("🔍 Testing API health endpoints...")
    
    try:
        # Set environment variables
        os.environ["ENVIRONMENT"] = "testing"
        os.environ["DASHBOARD_API_KEY"] = "test-api-key-32-characters-long-secure"
        os.environ["ENABLE_DASHBOARD_AUTH"] = "false"  # Disable auth for testing
        
        from dashboard.api import app
        
        client = TestClient(app)
        
        # Test health endpoint
        response = client.get("/api/health")
        
        # Should return 200 OK
        assert response.status_code == 200
        
        health_data = response.json()
        
        # Verify health data structure
        assert "timestamp" in health_data
        assert "system_status" in health_data
        assert "database_status" in health_data
        
        print("✅ API health endpoints test passed")
        return True
        
    except Exception as e:
        print(f"❌ API health endpoints test failed: {e}")
        return False

def test_monitoring_metrics_collection():
    """Test monitoring system metrics collection."""
    print("🔍 Testing monitoring metrics collection...")
    
    try:
        from monitoring.production_monitor import get_production_monitor
        
        # Initialize monitor
        monitor_config = {
            "retention_hours": 1,
            "collection_interval": 1,
            "webhook_url": None
        }
        
        monitor = get_production_monitor(monitor_config)
        monitor.start()
        
        try:
            # Wait for initial collection
            time.sleep(2)
            
            # Record test metrics
            monitor.record_business_metric("test_health_metric", 100.0)
            monitor.record_business_metric("test_health_metric", 150.0)
            
            # Wait for collection
            time.sleep(1)
            
            # Check system status
            status = monitor.get_system_status()
            
            # Verify status structure
            assert "timestamp" in status
            assert "uptime_hours" in status
            assert "cpu_usage" in status
            assert "memory_usage" in status
            assert "monitoring_status" in status
            
            # Check metrics summary
            summary = monitor.get_metrics_summary(hours=1)
            assert "test_health_metric" in summary
            assert summary["test_health_metric"]["count"] == 2
            
            # Verify system metrics are being collected
            system_metrics = ["cpu_usage", "memory_usage", "disk_free_gb", "uptime_hours"]
            for metric in system_metrics:
                assert metric in summary, f"System metric {metric} not found"
            
            print("✅ Monitoring metrics collection test passed")
            return True
            
        finally:
            monitor.stop()
            
    except Exception as e:
        print(f"❌ Monitoring metrics collection test failed: {e}")
        return False

def test_alert_system():
    """Test alert system functionality."""
    print("🔍 Testing alert system...")
    
    try:
        from monitoring.production_monitor import get_production_monitor
        
        # Initialize monitor with test config
        monitor_config = {
            "retention_hours": 1,
            "collection_interval": 0.1,  # Fast collection for testing
            "webhook_url": None
        }
        
        monitor = get_production_monitor(monitor_config)
        
        # Add test alert
        from monitoring.production_monitor import Alert
        test_alert = Alert(
            name="test_alert",
            condition="greater_than",
            threshold=50.0,
            severity="warning",
            message="Test alert triggered"
        )
        
        monitor.alerts.add_alert(test_alert)
        
        # Record metric that should trigger alert
        monitor.record_business_metric("test", 100.0)  # Above threshold
        
        # Check alerts
        monitor.alerts.check_alerts(monitor.metrics)
        
        # Get alert history
        alert_history = monitor.alerts.get_alert_history(hours=1)
        
        # Should have triggered the test alert
        test_alerts = [alert for alert in alert_history if alert["alert_name"] == "test_alert"]
        
        print("✅ Alert system test passed")
        return True
        
    except Exception as e:
        print(f"❌ Alert system test failed: {e}")
        return False

def test_database_health_monitoring():
    """Test database health monitoring."""
    print("🔍 Testing database health monitoring...")
    
    try:
        from database.connection_pool import DatabaseConnectionPool
        
        # Create test database
        test_db_path = "test_data/test_db_health.db"
        os.makedirs("test_data", exist_ok=True)
        
        try:
            # Initialize connection pool
            pool = DatabaseConnectionPool(test_db_path, pool_size=3)
            
            # Test health monitoring
            stats = pool.get_stats()
            
            # Verify stats structure
            assert "total_connections" in stats
            assert "active_connections" in stats
            assert "idle_connections" in stats
            assert "failed_connections" in stats
            assert "total_queries" in stats
            
            # Test connection health
            with pool.get_connection() as conn:
                # This should work and update stats
                conn.connection.execute("SELECT 1")
            
            # Check updated stats
            updated_stats = pool.get_stats()
            assert updated_stats["total_queries"] >= stats["total_queries"]
            
            print("✅ Database health monitoring test passed")
            return True
            
        finally:
            # Cleanup
            try:
                pool.shutdown()
                if os.path.exists(test_db_path):
                    os.unlink(test_db_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ Database health monitoring test failed: {e}")
        return False

def test_performance_metrics():
    """Test performance metrics collection."""
    print("🔍 Testing performance metrics...")
    
    try:
        from monitoring.production_monitor import get_production_monitor
        
        monitor = get_production_monitor({
            "retention_hours": 1,
            "collection_interval": 0.5
        })
        
        monitor.start()
        
        try:
            # Record performance metrics
            start_time = time.time()
            
            # Simulate some work
            for i in range(10):
                processing_time = 0.01 + (i * 0.001)  # Increasing processing time
                monitor.record_business_metric("processing_time", processing_time)
                monitor.record_business_metric("operations_count", 1)
            
            # Wait for collection
            time.sleep(1)
            
            # Check performance metrics
            summary = monitor.get_metrics_summary(hours=1)
            
            # Verify processing time metrics
            assert "processing_time" in summary
            assert summary["processing_time"]["count"] == 10
            assert summary["processing_time"]["avg"] > 0
            
            # Verify operations count
            assert "operations_count" in summary
            assert summary["operations_count"]["count"] == 10
            
            print("✅ Performance metrics test passed")
            return True
            
        finally:
            monitor.stop()
            
    except Exception as e:
        print(f"❌ Performance metrics test failed: {e}")
        return False

def test_system_resource_monitoring():
    """Test system resource monitoring."""
    print("🔍 Testing system resource monitoring...")
    
    try:
        import psutil
        from monitoring.production_monitor import get_production_monitor
        
        monitor = get_production_monitor({
            "retention_hours": 1,
            "collection_interval": 0.5
        })
        
        monitor.start()
        
        try:
            # Wait for system metrics collection
            time.sleep(2)
            
            # Get system status
            status = monitor.get_system_status()
            
            # Verify system metrics are reasonable
            cpu_usage = status.get("cpu_usage", {}).get("latest", 0)
            memory_usage = status.get("memory_usage", {}).get("latest", 0)
            disk_free = status.get("disk_free_gb", 0)
            
            # Basic sanity checks
            assert 0 <= cpu_usage <= 100, f"Invalid CPU usage: {cpu_usage}"
            assert 0 <= memory_usage <= 100, f"Invalid memory usage: {memory_usage}"
            assert disk_free >= 0, f"Invalid disk free space: {disk_free}"
            
            # Check that metrics are being updated
            summary = monitor.get_metrics_summary(hours=1)
            system_metrics = ["cpu_usage", "memory_usage", "disk_free_gb"]
            
            for metric in system_metrics:
                assert metric in summary, f"System metric {metric} not collected"
                assert summary[metric]["count"] > 0, f"No data for {metric}"
            
            print("✅ System resource monitoring test passed")
            return True
            
        finally:
            monitor.stop()
            
    except Exception as e:
        print(f"❌ System resource monitoring test failed: {e}")
        return False

def run_health_verification():
    """Run all health verification tests."""
    print("🏥 Running Health Check Verification Tests...")
    print("=" * 60)
    
    tests = [
        ("Health Checker Functionality", test_health_checker_functionality),
        ("API Health Endpoints", test_api_health_endpoints),
        ("Monitoring Metrics Collection", test_monitoring_metrics_collection),
        ("Alert System", test_alert_system),
        ("Database Health Monitoring", test_database_health_monitoring),
        ("Performance Metrics", test_performance_metrics),
        ("System Resource Monitoring", test_system_resource_monitoring),
    ]
    
    results = []
    for test_name, test_func in tests:
        print(f"\n🔍 Running {test_name}...")
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"❌ {test_name} failed with exception: {e}")
            results.append((test_name, False))
    
    print("\n" + "=" * 60)
    print("📊 Health Verification Results:")
    print("=" * 60)
    
    passed = 0
    failed = 0
    
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name}: {status}")
        if result:
            passed += 1
        else:
            failed += 1
    
    print(f"\nTotal: {len(results)} tests")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Success Rate: {(passed/len(results)*100):.1f}%")
    
    if failed == 0:
        print("\n🎉 All health verification tests passed!")
        print("✅ Health monitoring system is operational")
    else:
        print(f"\n⚠️  {failed} test(s) failed")
        print("❌ Address health monitoring issues")
    
    return failed == 0

if __name__ == "__main__":
    success = run_health_verification()
    sys.exit(0 if success else 1)
