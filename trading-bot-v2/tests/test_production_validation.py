"""
Simplified production validation tests to verify core functionality.
"""
import pytest
import os
import sys
import tempfile
import sqlite3
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_imports():
    """Test that all production modules can be imported."""
    try:
        from config.security_config import config_manager
        from monitoring.production_monitor import get_production_monitor
        from database.connection_pool import get_connection_pool
        from security.audit_logger import get_audit_logger
        print("✅ All production modules imported successfully")
        return True
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False

def test_security_config():
    """Test security configuration management."""
    try:
        # Set test environment variables
        os.environ["ENVIRONMENT"] = "testing"
        os.environ["DASHBOARD_API_KEY"] = "test-api-key-32-characters-long"
        os.environ["JWT_SECRET"] = "test-jwt-secret-32-characters-long"
        
        from config.security_config import config_manager
        
        # Test configuration validation
        validation_result = config_manager.validate_configuration()
        assert "status" in validation_result
        
        # Test security config
        security_config = config_manager.get_security_config()
        assert security_config.api_key == "test-api-key-32-characters-long"
        
        print("✅ Security configuration validation passed")
        return True
    except Exception as e:
        print(f"❌ Security config test failed: {e}")
        return False

def test_database_connection_pool():
    """Test database connection pool functionality."""
    try:
        from database.connection_pool import DatabaseConnectionPool
        import time

        # Create temporary database with unique name
        db_path = f"test_data/test_pool_{int(time.time())}.db"
        os.makedirs("test_data", exist_ok=True)

        try:
            # Initialize connection pool directly
            pool = DatabaseConnectionPool(db_path, pool_size=3, max_connections=5)

            # Test connection
            with pool.get_connection() as conn:
                conn.connection.execute("CREATE TABLE test (id INTEGER, value TEXT)")
                conn.connection.commit()

            # Test sequential connections (avoid concurrent access issues)
            with pool.get_connection() as conn:
                conn.connection.execute("INSERT INTO test (id, value) VALUES (1, 'test1')")
                conn.connection.commit()

            with pool.get_connection() as conn:
                conn.connection.execute("INSERT INTO test (id, value) VALUES (2, 'test2')")
                conn.connection.commit()

            # Verify data
            with pool.get_connection() as conn:
                result = conn.connection.execute("SELECT COUNT(*) FROM test").fetchone()
                assert result[0] == 2

            # Check pool stats
            stats = pool.get_stats()
            assert stats["total_connections"] <= 5

            print("✅ Database connection pool test passed")
            return True

        finally:
            # Cleanup
            try:
                pool.shutdown()
                if os.path.exists(db_path):
                    os.unlink(db_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ Database connection pool test failed: {e}")
        return False

def test_monitoring_system():
    """Test production monitoring system."""
    try:
        from monitoring.production_monitor import get_production_monitor
        
        monitor_config = {
            "retention_hours": 1,
            "collection_interval": 1,
            "webhook_url": None
        }
        
        monitor = get_production_monitor(monitor_config)
        
        # Test metric recording
        monitor.record_business_metric("test_metric", 100.0)
        monitor.record_business_metric("test_metric", 200.0)
        
        # Check metrics
        summary = monitor.get_metrics_summary(hours=1)
        assert "test_metric" in summary
        assert summary["test_metric"]["count"] == 2
        
        # Check system status
        status = monitor.get_system_status()
        assert "uptime_hours" in status
        assert "cpu_usage" in status
        
        print("✅ Monitoring system test passed")
        return True
        
    except Exception as e:
        print(f"❌ Monitoring system test failed: {e}")
        return False

def test_audit_logging():
    """Test security audit logging system."""
    try:
        from security.audit_logger import get_audit_logger, AuditEventType
        
        # Create temporary log file
        with tempfile.NamedTemporaryFile(suffix='.log', delete=False) as tmp:
            log_path = Path(tmp.name)
        
        try:
            from security.audit_logger import SecurityAuditLogger
            audit_logger = SecurityAuditLogger(log_file=log_path)
            
            # Test logging different event types
            auth_event_id = audit_logger.log_authentication(
                user_id="test_user",
                outcome="success",
                source_ip="127.0.0.1"
            )
            
            api_event_id = audit_logger.log_api_access(
                endpoint="/api/test",
                method="GET",
                outcome="success",
                response_code=200
            )
            
            # Verify events were logged
            assert len(auth_event_id) == 16  # Event ID length
            assert len(api_event_id) == 16
            
            # Check log file exists and has content
            assert log_path.exists()
            assert log_path.stat().st_size > 0
            
            print("✅ Audit logging test passed")
            return True
            
        finally:
            # Cleanup
            try:
                os.unlink(log_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ Audit logging test failed: {e}")
        return False

def test_environment_configuration():
    """Test environment-specific configuration."""
    try:
        from config.environment_manager import EnvironmentManager
        
        # Create temporary config directory
        with tempfile.TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir)
            
            # Create test config file
            test_config = {
                "test_value": 100,
                "nested": {"value": "test"}
            }
            
            import yaml
            config_file = config_dir / "paper_trading_config.yaml"
            with open(config_file, 'w') as f:
                yaml.dump(test_config, f)
            
            # Test environment manager
            env_manager = EnvironmentManager(config_dir)
            config = env_manager.get_config()
            
            assert config.config.get("test_value") == 100
            assert config.config.get("nested", {}).get("value") == "test"
            
            # Test validation
            validation_result = env_manager.validate_configuration()
            assert "status" in validation_result
            
            print("✅ Environment configuration test passed")
            return True
            
    except Exception as e:
        print(f"❌ Environment configuration test failed: {e}")
        return False

def run_all_tests():
    """Run all validation tests."""
    print("🧪 Running Production Validation Tests...")
    print("=" * 50)
    
    tests = [
        ("Import Test", test_imports),
        ("Security Config Test", test_security_config),
        ("Database Pool Test", test_database_connection_pool),
        ("Monitoring Test", test_monitoring_system),
        ("Audit Logging Test", test_audit_logging),
        ("Environment Config Test", test_environment_configuration),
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
    
    print("\n" + "=" * 50)
    print("📊 Test Results Summary:")
    print("=" * 50)
    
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
    
    return failed == 0

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
