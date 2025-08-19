"""
Deployment validation tests to verify deployment readiness.
"""
import os
import sys
import subprocess
import tempfile
import yaml
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_environment_variables():
    """Test that required environment variables are set."""
    print("🔍 Testing environment variables...")
    
    required_vars = [
        "DASHBOARD_API_KEY",
        "JWT_SECRET", 
        "TWELVE_DATA_API_KEY",
        "ALLOWED_ORIGINS",
        "TRUSTED_HOSTS"
    ]
    
    missing_vars = []
    for var in required_vars:
        if not os.getenv(var):
            missing_vars.append(var)
    
    if missing_vars:
        print(f"❌ Missing environment variables: {missing_vars}")
        return False
    
    # Validate key lengths
    api_key = os.getenv("DASHBOARD_API_KEY", "")
    jwt_secret = os.getenv("JWT_SECRET", "")
    
    if len(api_key) < 32:
        print(f"❌ DASHBOARD_API_KEY too short: {len(api_key)} chars (need 32+)")
        return False
    
    if len(jwt_secret) < 32:
        print(f"❌ JWT_SECRET too short: {len(jwt_secret)} chars (need 32+)")
        return False
    
    print("✅ All required environment variables are set and valid")
    return True

def test_configuration_loading():
    """Test configuration loading and validation."""
    print("🔍 Testing configuration loading...")
    
    try:
        from config.security_config import config_manager
        
        # Test configuration validation
        validation_result = config_manager.validate_configuration()
        
        if validation_result["status"] == "invalid":
            print(f"❌ Configuration validation failed: {validation_result['issues']}")
            return False
        
        # Test security configuration
        security_config = config_manager.get_security_config()
        db_config = config_manager.get_database_config()
        monitoring_config = config_manager.get_monitoring_config()
        
        # Validate configurations
        assert security_config.api_key is not None
        assert db_config.path is not None
        assert monitoring_config.log_level is not None
        
        print("✅ Configuration loading and validation passed")
        return True
        
    except Exception as e:
        print(f"❌ Configuration loading failed: {e}")
        return False

def test_database_initialization():
    """Test database initialization and schema creation."""
    print("🔍 Testing database initialization...")
    
    try:
        from database.database_manager import DatabaseManager
        
        # Create test database
        test_db_path = "test_data/test_deployment.db"
        os.makedirs("test_data", exist_ok=True)
        
        try:
            # Initialize database manager
            db_manager = DatabaseManager(test_db_path, use_pool=True, pool_size=3)
            
            # Test connection
            with db_manager.get_connection() as conn:
                # Create test table
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS test_deployment (
                        id INTEGER PRIMARY KEY,
                        timestamp REAL,
                        status TEXT
                    )
                """)
                conn.commit()
                
                # Insert test data
                conn.execute(
                    "INSERT INTO test_deployment (timestamp, status) VALUES (?, ?)",
                    (1234567890.0, "test")
                )
                conn.commit()
                
                # Verify data
                result = conn.execute("SELECT COUNT(*) FROM test_deployment").fetchone()
                assert result[0] == 1
            
            # Test pool statistics
            stats = db_manager.get_pool_stats()
            assert "total_connections" in stats
            
            print("✅ Database initialization test passed")
            return True
            
        finally:
            # Cleanup
            try:
                db_manager.shutdown()
                if os.path.exists(test_db_path):
                    os.unlink(test_db_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ Database initialization failed: {e}")
        return False

def test_api_imports_and_setup():
    """Test that API components can be imported and configured."""
    print("🔍 Testing API imports and setup...")

    try:
        # Set required environment variables for API
        import os
        os.environ.setdefault("ENVIRONMENT", "testing")
        os.environ.setdefault("DASHBOARD_API_KEY", "test-api-key-32-characters-long-secure")
        os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
        os.environ.setdefault("TRUSTED_HOSTS", "localhost,127.0.0.1")

        # Test FastAPI app import
        from dashboard.api import app

        # Test that app is configured
        assert app is not None
        assert hasattr(app, 'routes')

        # Check that security middleware is configured
        middleware_types = [type(middleware).__name__ for middleware in app.user_middleware]

        # Should have security-related middleware
        expected_middleware = ['SlowAPIMiddleware', 'TrustedHostMiddleware']
        for middleware in expected_middleware:
            if middleware not in middleware_types:
                print(f"⚠️  Warning: {middleware} not found in middleware stack")

        print("✅ API imports and setup test passed")
        return True

    except Exception as e:
        print(f"❌ API imports and setup failed: {e}")
        return False

def test_monitoring_initialization():
    """Test monitoring system initialization."""
    print("🔍 Testing monitoring initialization...")
    
    try:
        from monitoring.production_monitor import get_production_monitor
        
        # Initialize monitor with test config
        monitor_config = {
            "retention_hours": 1,
            "collection_interval": 5,
            "webhook_url": None
        }
        
        monitor = get_production_monitor(monitor_config)
        
        # Test that monitor can start and stop
        monitor.start()
        
        # Record test metrics
        monitor.record_business_metric("deployment_test", 1.0)
        
        # Get system status
        status = monitor.get_system_status()
        assert "uptime_hours" in status
        assert "monitoring_status" in status
        
        # Stop monitor
        monitor.stop()
        
        print("✅ Monitoring initialization test passed")
        return True
        
    except Exception as e:
        print(f"❌ Monitoring initialization failed: {e}")
        return False

def test_security_components():
    """Test security components initialization."""
    print("🔍 Testing security components...")
    
    try:
        from security.audit_logger import get_audit_logger, AuditEventType
        
        # Test audit logger
        audit_logger = get_audit_logger()
        
        # Log test event
        event_id = audit_logger.log_authentication(
            user_id="deployment_test",
            outcome="success",
            source_ip="127.0.0.1",
            details={"test": "deployment_validation"}
        )
        
        assert len(event_id) == 16  # Event ID should be 16 chars
        
        # Test configuration encryption
        from config.security_config import SecureConfigManager
        
        config_manager = SecureConfigManager("testing")
        
        # Test secret encryption/decryption
        test_secret = "test_secret_value"
        encrypted = config_manager.encrypt_secret(test_secret)
        decrypted = config_manager.decrypt_secret(encrypted)
        
        assert decrypted == test_secret
        
        print("✅ Security components test passed")
        return True
        
    except Exception as e:
        print(f"❌ Security components test failed: {e}")
        return False

def test_deployment_script_syntax():
    """Test that deployment script has valid syntax."""
    print("🔍 Testing deployment script syntax...")
    
    try:
        script_path = Path("scripts/deploy_production.sh")
        
        if not script_path.exists():
            print("⚠️  Deployment script not found, skipping syntax check")
            return True
        
        # Check if script is executable (in terms of syntax)
        result = subprocess.run(
            ["bash", "-n", str(script_path)],
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            print(f"❌ Deployment script syntax error: {result.stderr}")
            return False
        
        print("✅ Deployment script syntax is valid")
        return True
        
    except Exception as e:
        print(f"❌ Deployment script syntax check failed: {e}")
        return False

def test_production_config_template():
    """Test production configuration template."""
    print("🔍 Testing production configuration template...")
    
    try:
        config_path = Path("config/production_config_template.yaml")
        
        if not config_path.exists():
            print("❌ Production config template not found")
            return False
        
        # Load and validate YAML
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        # Check required sections
        required_sections = [
            "environment", "database", "security", "trading",
            "data", "monitoring", "dashboard", "logging"
        ]
        
        missing_sections = []
        for section in required_sections:
            if section not in config:
                missing_sections.append(section)
        
        if missing_sections:
            print(f"❌ Missing config sections: {missing_sections}")
            return False
        
        print("✅ Production configuration template is valid")
        return True
        
    except Exception as e:
        print(f"❌ Production config template test failed: {e}")
        return False

def run_deployment_validation():
    """Run all deployment validation tests."""
    print("🚀 Running Deployment Validation Tests...")
    print("=" * 60)
    
    tests = [
        ("Environment Variables", test_environment_variables),
        ("Configuration Loading", test_configuration_loading),
        ("Database Initialization", test_database_initialization),
        ("API Setup", test_api_imports_and_setup),
        ("Monitoring Initialization", test_monitoring_initialization),
        ("Security Components", test_security_components),
        ("Deployment Script Syntax", test_deployment_script_syntax),
        ("Production Config Template", test_production_config_template),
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
    print("📊 Deployment Validation Results:")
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
        print("\n🎉 All deployment validation tests passed!")
        print("✅ System is ready for deployment")
    else:
        print(f"\n⚠️  {failed} test(s) failed")
        print("❌ Address issues before deployment")
    
    return failed == 0

if __name__ == "__main__":
    success = run_deployment_validation()
    sys.exit(0 if success else 1)
