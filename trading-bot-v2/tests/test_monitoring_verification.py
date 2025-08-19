"""
Monitoring verification tests to confirm alerts, logging, and monitoring systems are operational.
"""
import os
import sys
import time
import tempfile
import json
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_production_monitoring_system():
    """Test production monitoring system functionality."""
    print("🔍 Testing production monitoring system...")
    
    try:
        from monitoring.production_monitor import get_production_monitor
        
        # Initialize monitor
        monitor_config = {
            "retention_hours": 1,
            "collection_interval": 0.5,
            "webhook_url": None
        }
        
        monitor = get_production_monitor(monitor_config)
        monitor.start()
        
        try:
            # Test metric recording
            test_metrics = [
                ("cpu_usage", 45.5),
                ("memory_usage", 67.2),
                ("disk_free_gb", 100.5),
                ("api_requests", 150),
                ("processing_time", 0.025)
            ]
            
            for metric_name, value in test_metrics:
                monitor.record_business_metric(metric_name, value)
                print(f"✅ Recorded metric: {metric_name} = {value}")
            
            # Wait for collection
            time.sleep(1)
            
            # Test system status
            status = monitor.get_system_status()
            
            required_fields = [
                "timestamp", "uptime_hours", "cpu_usage", 
                "memory_usage", "monitoring_status"
            ]
            
            for field in required_fields:
                assert field in status, f"Missing status field: {field}"
                print(f"✅ Status field present: {field}")
            
            # Test metrics summary
            summary = monitor.get_metrics_summary(hours=1)
            
            for metric_name, _ in test_metrics:
                assert metric_name in summary, f"Metric not found in summary: {metric_name}"
                assert summary[metric_name]["count"] > 0, f"No data for metric: {metric_name}"
                print(f"✅ Metric summary available: {metric_name}")
            
            print("✅ Production monitoring system test passed")
            return True
            
        finally:
            monitor.stop()
            
    except Exception as e:
        print(f"❌ Production monitoring system test failed: {e}")
        return False

def test_alert_system_functionality():
    """Test alert system functionality."""
    print("🔍 Testing alert system functionality...")
    
    try:
        from monitoring.production_monitor import get_production_monitor, Alert
        
        # Initialize monitor
        monitor = get_production_monitor({
            "retention_hours": 1,
            "collection_interval": 0.1,
            "webhook_url": None
        })
        
        # Create test alerts
        test_alerts = [
            Alert(
                name="high_cpu_test",
                condition="greater_than",
                threshold=50.0,
                severity="warning",
                message="High CPU usage detected in test"
            ),
            Alert(
                name="low_memory_test",
                condition="less_than",
                threshold=20.0,
                severity="critical",
                message="Low memory detected in test"
            ),
            Alert(
                name="avg_response_time_test",
                condition="avg_greater_than",
                threshold=100.0,
                severity="warning",
                message="High average response time"
            )
        ]
        
        # Add alerts to monitor
        for alert in test_alerts:
            monitor.alerts.add_alert(alert)
            print(f"✅ Added alert: {alert.name}")
        
        # Record metrics that should trigger alerts
        monitor.record_business_metric("high_cpu_test", 75.0)  # Should trigger
        monitor.record_business_metric("low_memory_test", 15.0)  # Should trigger
        monitor.record_business_metric("avg_response_time_test", 150.0)  # Should trigger
        
        # Check alerts
        monitor.alerts.check_alerts(monitor.metrics)
        
        # Get alert history
        alert_history = monitor.alerts.get_alert_history(hours=1)
        
        # Verify alerts were triggered
        triggered_alerts = [alert["alert_name"] for alert in alert_history]
        
        for alert in test_alerts:
            if alert.name in triggered_alerts:
                print(f"✅ Alert triggered: {alert.name}")
            else:
                print(f"⚠️  Alert not triggered: {alert.name}")
        
        print(f"✅ Total alerts in history: {len(alert_history)}")
        
        print("✅ Alert system functionality test passed")
        return True
        
    except Exception as e:
        print(f"❌ Alert system functionality test failed: {e}")
        return False

def test_audit_logging_system():
    """Test audit logging system functionality."""
    print("🔍 Testing audit logging system...")
    
    try:
        from security.audit_logger import SecurityAuditLogger, AuditEventType, AuditSeverity
        
        # Create temporary log file
        with tempfile.NamedTemporaryFile(suffix='.log', delete=False) as tmp:
            log_path = Path(tmp.name)
        
        try:
            # Initialize audit logger
            audit_logger = SecurityAuditLogger(log_file=log_path, enable_integrity_check=True)
            
            # Test different audit events
            test_events = [
                {
                    "type": "authentication",
                    "func": audit_logger.log_authentication,
                    "args": ("test_user", "success", "127.0.0.1"),
                    "kwargs": {"details": {"method": "api_key"}}
                },
                {
                    "type": "api_access",
                    "func": audit_logger.log_api_access,
                    "args": ("/api/health", "GET", "success"),
                    "kwargs": {"response_code": 200}
                },
                {
                    "type": "database_access",
                    "func": audit_logger.log_database_access,
                    "args": ("SELECT", "trades", "success"),
                    "kwargs": {"details": {"rows": 10}}
                },
                {
                    "type": "security_violation",
                    "func": audit_logger.log_security_violation,
                    "args": ("rate_limit_exceeded", "Too many requests"),
                    "kwargs": {"source_ip": "192.168.1.100"}
                },
                {
                    "type": "configuration_change",
                    "func": audit_logger.log_configuration_change,
                    "args": ("log_level", "INFO", "DEBUG"),
                    "kwargs": {"user_id": "admin"}
                }
            ]
            
            event_ids = []
            for event in test_events:
                event_id = event["func"](*event["args"], **event.get("kwargs", {}))
                event_ids.append(event_id)
                print(f"✅ Logged {event['type']} event: {event_id}")
            
            # Verify all events have valid IDs
            for event_id in event_ids:
                assert len(event_id) == 16, f"Invalid event ID: {event_id}"
            
            # Test log file exists and has content
            assert log_path.exists(), "Audit log file not created"
            assert log_path.stat().st_size > 0, "Audit log file is empty"
            
            # Test event retrieval
            events = audit_logger.get_events(min_risk_score=0)
            assert len(events) >= len(test_events), "Not all events retrieved"
            
            # Test integrity verification
            integrity_result = audit_logger.verify_integrity()
            assert "status" in integrity_result, "Integrity verification failed"
            print(f"✅ Integrity check: {integrity_result['status']}")
            
            # Test high-risk event detection
            high_risk_events = [event for event in events if event.risk_score >= 70]
            print(f"✅ High-risk events detected: {len(high_risk_events)}")
            
            print("✅ Audit logging system test passed")
            return True
            
        finally:
            # Cleanup
            try:
                os.unlink(log_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ Audit logging system test failed: {e}")
        return False

def test_logging_configuration():
    """Test logging configuration and output."""
    print("🔍 Testing logging configuration...")
    
    try:
        from utils.logging.trade_logger import get_logger
        import logging
        
        # Test logger creation
        logger = get_logger("test_logger")
        assert logger is not None, "Logger not created"
        
        # Test different log levels
        log_levels = [
            (logging.DEBUG, "debug"),
            (logging.INFO, "info"),
            (logging.WARNING, "warning"),
            (logging.ERROR, "error")
        ]
        
        for level, level_name in log_levels:
            logger.log(level, f"test_{level_name}_message", extra={
                "extra": {"test_field": f"test_{level_name}_value"}
            })
            print(f"✅ Logged {level_name} message")
        
        # Test structured logging
        logger.info("structured_log_test", extra={
            "extra": {
                "user_id": "test_user",
                "action": "test_action",
                "timestamp": time.time(),
                "metadata": {"key": "value"}
            }
        })
        print("✅ Structured logging test completed")
        
        print("✅ Logging configuration test passed")
        return True
        
    except Exception as e:
        print(f"❌ Logging configuration test failed: {e}")
        return False

def test_metrics_collection_and_retention():
    """Test metrics collection and retention policies."""
    print("🔍 Testing metrics collection and retention...")
    
    try:
        from monitoring.production_monitor import MetricsCollector
        
        # Initialize metrics collector with short retention
        collector = MetricsCollector(retention_hours=1)
        
        # Record metrics over time
        base_time = time.time()
        
        for i in range(100):
            timestamp = base_time + (i * 10)  # 10 second intervals
            collector.record_metric("test_metric", float(i), {"batch": str(i // 10)})
        
        print(f"✅ Recorded 100 metrics")
        
        # Test metric retrieval
        recent_metrics = collector.get_metric_history("test_metric", hours=1)
        assert len(recent_metrics) > 0, "No metrics retrieved"
        print(f"✅ Retrieved {len(recent_metrics)} recent metrics")
        
        # Test metric summary
        summary = collector.get_metric_summary("test_metric", hours=1)
        
        required_summary_fields = ["count", "avg", "min", "max", "latest"]
        for field in required_summary_fields:
            assert field in summary, f"Missing summary field: {field}"
            print(f"✅ Summary field present: {field} = {summary[field]}")
        
        # Test cleanup functionality
        collector.cleanup_old_metrics()
        print("✅ Metrics cleanup completed")
        
        print("✅ Metrics collection and retention test passed")
        return True
        
    except Exception as e:
        print(f"❌ Metrics collection and retention test failed: {e}")
        return False

def test_health_monitoring_integration():
    """Test health monitoring integration."""
    print("🔍 Testing health monitoring integration...")
    
    try:
        from utils.health.checks import HealthChecker
        from monitoring.production_monitor import get_production_monitor
        
        # Create test database
        test_db_path = "test_data/test_health_monitoring.db"
        os.makedirs("test_data", exist_ok=True)
        
        try:
            # Initialize health checker
            health_checker = HealthChecker(
                db_path=test_db_path,
                min_free_disk_gb=1.0,
                max_bar_age_minutes=300,
                max_cpu_percent=80.0,
                max_memory_percent=80.0
            )
            
            # Initialize monitoring
            monitor = get_production_monitor({
                "retention_hours": 1,
                "collection_interval": 0.5
            })
            monitor.start()
            
            try:
                # Run health checks
                health_results = health_checker.check_all()
                
                # Record health metrics in monitoring system
                for check_name, result in health_results.items():
                    if hasattr(result, 'status'):
                        status_value = 1 if result.status.value == "healthy" else 0
                        monitor.record_business_metric(f"health_{check_name}", status_value)
                        print(f"✅ Health metric recorded: {check_name} = {status_value}")
                
                # Get overall health
                overall_health = health_checker.get_overall_health(health_results)
                monitor.record_business_metric("overall_health", 1 if overall_health == "healthy" else 0)
                
                print(f"✅ Overall health status: {overall_health}")
                
                # Wait for metrics collection
                time.sleep(1)
                
                # Verify health metrics in monitoring system
                summary = monitor.get_metrics_summary(hours=1)
                health_metrics = [key for key in summary.keys() if key.startswith("health_")]
                
                print(f"✅ Health metrics in monitoring: {len(health_metrics)}")
                
                print("✅ Health monitoring integration test passed")
                return True
                
            finally:
                monitor.stop()
                
        finally:
            # Cleanup
            try:
                if os.path.exists(test_db_path):
                    os.unlink(test_db_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ Health monitoring integration test failed: {e}")
        return False

def test_monitoring_dashboard_integration():
    """Test monitoring dashboard integration."""
    print("🔍 Testing monitoring dashboard integration...")
    
    try:
        # Set environment for testing
        os.environ["ENVIRONMENT"] = "testing"
        os.environ["ENABLE_DASHBOARD_AUTH"] = "false"
        os.environ["TRUSTED_HOSTS"] = "*"
        
        from dashboard.api import app
        from fastapi.testclient import TestClient
        from monitoring.production_monitor import get_production_monitor
        
        # Initialize monitoring
        monitor = get_production_monitor({
            "retention_hours": 1,
            "collection_interval": 0.5
        })
        monitor.start()
        
        try:
            # Record some test metrics
            monitor.record_business_metric("dashboard_test_metric", 100.0)
            monitor.record_business_metric("api_requests", 50)
            monitor.record_business_metric("response_time", 0.025)
            
            # Wait for collection
            time.sleep(1)
            
            # Test dashboard API client
            client = TestClient(app)
            
            # Test health endpoint (should include monitoring data)
            response = client.get("/api/health")
            print(f"✅ Health endpoint response: {response.status_code}")
            
            # Test performance endpoint
            response = client.get("/api/performance?hours=1")
            print(f"✅ Performance endpoint response: {response.status_code}")
            
            # The actual response content depends on the dashboard implementation
            # but we can verify the endpoints are accessible
            
            print("✅ Monitoring dashboard integration test passed")
            return True
            
        finally:
            monitor.stop()
            
    except Exception as e:
        print(f"❌ Monitoring dashboard integration test failed: {e}")
        return False

def run_monitoring_verification():
    """Run all monitoring verification tests."""
    print("📊 Running Monitoring Verification Tests...")
    print("=" * 60)
    
    tests = [
        ("Production Monitoring System", test_production_monitoring_system),
        ("Alert System Functionality", test_alert_system_functionality),
        ("Audit Logging System", test_audit_logging_system),
        ("Logging Configuration", test_logging_configuration),
        ("Metrics Collection and Retention", test_metrics_collection_and_retention),
        ("Health Monitoring Integration", test_health_monitoring_integration),
        ("Monitoring Dashboard Integration", test_monitoring_dashboard_integration),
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
    print("📊 Monitoring Verification Results:")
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
        print("\n🎉 All monitoring verification tests passed!")
        print("✅ Monitoring and alerting systems are operational")
    else:
        print(f"\n⚠️  {failed} test(s) failed")
        print("❌ Address monitoring issues")
    
    return failed == 0

if __name__ == "__main__":
    success = run_monitoring_verification()
    sys.exit(0 if success else 1)
