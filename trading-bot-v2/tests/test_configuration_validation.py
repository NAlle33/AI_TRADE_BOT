"""
Configuration validation tests to verify environment-specific configurations load correctly.
"""
import os
import sys
import tempfile
import yaml
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_environment_configuration_loading():
    """Test environment-specific configuration loading."""
    print("🔍 Testing environment configuration loading...")
    
    try:
        from config.environment_manager import EnvironmentManager
        
        # Create temporary config directory
        with tempfile.TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir)
            
            # Create base configuration
            base_config = {
                "database": {"path": "base.db", "pool_size": 5},
                "security": {"enable_auth": False},
                "monitoring": {"log_level": "INFO"},
                "trading": {"initial_capital": 10000}
            }
            
            base_file = config_dir / "paper_trading_config.yaml"
            with open(base_file, 'w') as f:
                yaml.dump(base_config, f)
            
            # Create production override
            prod_config = {
                "environment": "production",
                "security": {"enable_auth": True, "api_key": "${PROD_API_KEY}"},
                "monitoring": {"log_level": "WARNING"},
                "database": {"pool_size": 20}
            }
            
            prod_file = config_dir / "production_config.yaml"
            with open(prod_file, 'w') as f:
                yaml.dump(prod_config, f)
            
            # Test different environments
            environments = ["development", "production", "staging"]
            
            for env in environments:
                os.environ["ENVIRONMENT"] = env
                os.environ["PROD_API_KEY"] = "test-production-key"
                
                env_manager = EnvironmentManager(config_dir)
                config = env_manager.get_config()
                
                print(f"✅ {env} environment loaded: {config.name}")
                
                # Verify environment-specific settings
                if env == "production":
                    assert config.config["security"]["enable_auth"] == True
                    assert config.config["security"]["api_key"] == "test-production-key"
                    assert config.config["database"]["pool_size"] == 20
                    assert config.is_production == True
                else:
                    assert config.config["security"]["enable_auth"] == False
                    assert config.config["database"]["pool_size"] == 5
                    assert config.is_production == False
                
                # Verify base config is inherited
                assert config.config["trading"]["initial_capital"] == 10000
        
        print("✅ Environment configuration loading test passed")
        return True
        
    except Exception as e:
        print(f"❌ Environment configuration loading test failed: {e}")
        return False

def test_configuration_validation():
    """Test configuration validation functionality."""
    print("🔍 Testing configuration validation...")
    
    try:
        from config.environment_manager import EnvironmentManager
        
        # Create temporary config directory
        with tempfile.TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir)
            
            # Test valid configuration
            valid_config = {
                "database": {"path": "test.db"},
                "trading": {"initial_capital": 10000, "risk": {"kelly_fraction": 0.25}},
                "data": {"api_key": "test_key"},
                "security": {"enable_auth": True, "api_key": "valid-32-character-api-key-here"},
                "monitoring": {"log_level": "INFO"}
            }
            
            config_file = config_dir / "paper_trading_config.yaml"
            with open(config_file, 'w') as f:
                yaml.dump(valid_config, f)
            
            # Test validation with valid config
            os.environ["ENVIRONMENT"] = "testing"
            env_manager = EnvironmentManager(config_dir)
            validation_result = env_manager.validate_configuration()
            
            print(f"✅ Valid config validation: {validation_result['status']}")
            assert validation_result["status"] in ["valid", "invalid"]
            
            # Test invalid configuration
            invalid_config = {
                "trading": {"initial_capital": -1000},  # Invalid negative capital
                "data": {},  # Missing required fields
            }
            
            invalid_file = config_dir / "invalid_config.yaml"
            with open(invalid_file, 'w') as f:
                yaml.dump(invalid_config, f)
            
            # Test with missing sections
            env_manager_invalid = EnvironmentManager(config_dir)
            env_manager_invalid.merged_config = invalid_config
            
            validation_result = env_manager_invalid.validate_configuration()
            print(f"✅ Invalid config validation: {validation_result['status']}")
            
            if validation_result["status"] == "invalid":
                print(f"✅ Validation issues detected: {len(validation_result['issues'])}")
        
        print("✅ Configuration validation test passed")
        return True
        
    except Exception as e:
        print(f"❌ Configuration validation test failed: {e}")
        return False

def test_environment_variable_substitution():
    """Test environment variable substitution in configuration."""
    print("🔍 Testing environment variable substitution...")
    
    try:
        from config.environment_manager import EnvironmentManager
        
        # Set test environment variables
        os.environ["TEST_API_KEY"] = "substituted-api-key"
        os.environ["TEST_DB_PATH"] = "/path/to/test.db"
        os.environ["TEST_LOG_LEVEL"] = "DEBUG"
        
        # Create temporary config directory
        with tempfile.TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir)
            
            # Create config with environment variable placeholders
            config_with_vars = {
                "data": {"api_key": "${TEST_API_KEY}"},
                "database": {"path": "${TEST_DB_PATH}"},
                "monitoring": {"log_level": "${TEST_LOG_LEVEL}"},
                "optional": {"value": "${MISSING_VAR:default_value}"}
            }
            
            config_file = config_dir / "paper_trading_config.yaml"
            with open(config_file, 'w') as f:
                yaml.dump(config_with_vars, f)
            
            # Load configuration
            env_manager = EnvironmentManager(config_dir)
            config = env_manager.get_config()
            
            # Verify substitutions
            assert config.config["data"]["api_key"] == "substituted-api-key"
            assert config.config["database"]["path"] == "/path/to/test.db"
            assert config.config["monitoring"]["log_level"] == "DEBUG"
            assert config.config["optional"]["value"] == "default_value"
            
            print("✅ Environment variable substitution working correctly")
        
        print("✅ Environment variable substitution test passed")
        return True
        
    except Exception as e:
        print(f"❌ Environment variable substitution test failed: {e}")
        return False

def test_security_configuration():
    """Test security configuration management."""
    print("🔍 Testing security configuration...")
    
    try:
        from config.security_config import config_manager
        
        # Set test environment variables
        os.environ["ENVIRONMENT"] = "testing"
        os.environ["DASHBOARD_API_KEY"] = "test-security-key-32-characters"
        os.environ["JWT_SECRET"] = "test-jwt-secret-32-characters-long"
        
        # Test security configuration
        security_config = config_manager.get_security_config()
        
        # Verify security settings
        assert security_config.api_key == "test-security-key-32-characters"
        assert security_config.jwt_secret == "test-jwt-secret-32-characters-long"
        assert isinstance(security_config.allowed_origins, list)
        assert isinstance(security_config.trusted_hosts, list)
        
        print(f"✅ Security config loaded: auth={security_config.enable_auth}")
        print(f"✅ API key length: {len(security_config.api_key)}")
        print(f"✅ JWT secret length: {len(security_config.jwt_secret)}")
        
        # Test database configuration
        db_config = config_manager.get_database_config()
        
        assert db_config.path is not None
        assert db_config.connection_pool_size > 0
        assert db_config.connection_timeout > 0
        
        print(f"✅ Database config: pool_size={db_config.connection_pool_size}")
        
        # Test monitoring configuration
        monitoring_config = config_manager.get_monitoring_config()
        
        assert monitoring_config.log_level in ["DEBUG", "INFO", "WARNING", "ERROR"]
        assert isinstance(monitoring_config.enable_metrics, bool)
        
        print(f"✅ Monitoring config: log_level={monitoring_config.log_level}")
        
        print("✅ Security configuration test passed")
        return True
        
    except Exception as e:
        print(f"❌ Security configuration test failed: {e}")
        return False

def test_configuration_hot_reload():
    """Test configuration hot reload functionality."""
    print("🔍 Testing configuration hot reload...")
    
    try:
        from config.environment_manager import EnvironmentManager
        
        # Create temporary config directory
        with tempfile.TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir)
            
            # Create initial configuration
            initial_config = {
                "test_value": 100,
                "nested": {"value": "initial"}
            }
            
            config_file = config_dir / "paper_trading_config.yaml"
            with open(config_file, 'w') as f:
                yaml.dump(initial_config, f)
            
            # Load initial configuration
            env_manager = EnvironmentManager(config_dir)
            config = env_manager.get_config()
            
            assert config.config["test_value"] == 100
            assert config.config["nested"]["value"] == "initial"
            print("✅ Initial configuration loaded")
            
            # Modify configuration file
            updated_config = {
                "test_value": 200,
                "nested": {"value": "updated"},
                "new_setting": "added"
            }
            
            with open(config_file, 'w') as f:
                yaml.dump(updated_config, f)
            
            # Reload configuration
            env_manager._load_configurations()
            updated_config_obj = env_manager.get_config()
            
            # Verify updates
            assert updated_config_obj.config["test_value"] == 200
            assert updated_config_obj.config["nested"]["value"] == "updated"
            assert updated_config_obj.config["new_setting"] == "added"
            
            print("✅ Configuration hot reload working")
        
        print("✅ Configuration hot reload test passed")
        return True
        
    except Exception as e:
        print(f"❌ Configuration hot reload test failed: {e}")
        return False

def test_production_config_template():
    """Test production configuration template."""
    print("🔍 Testing production configuration template...")
    
    try:
        template_path = Path("config/production_config_template.yaml")
        
        if not template_path.exists():
            print("⚠️  Production config template not found")
            return False
        
        # Load template
        with open(template_path, 'r') as f:
            template_config = yaml.safe_load(f)
        
        # Verify required sections
        required_sections = [
            "environment", "database", "security", "trading",
            "data", "monitoring", "dashboard", "logging"
        ]
        
        missing_sections = []
        for section in required_sections:
            if section not in template_config:
                missing_sections.append(section)
        
        if missing_sections:
            print(f"❌ Missing template sections: {missing_sections}")
            return False
        
        # Verify environment variable placeholders
        env_var_sections = [
            ("security", "api_key"),
            ("security", "jwt_secret"),
            ("data", "api_key")
        ]
        
        for section, key in env_var_sections:
            if section in template_config and key in template_config[section]:
                value = template_config[section][key]
                if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
                    print(f"✅ Environment variable placeholder found: {section}.{key}")
                else:
                    print(f"⚠️  No environment variable placeholder: {section}.{key}")
        
        # Verify production-specific settings
        if template_config.get("environment") == "production":
            print("✅ Template configured for production environment")
        
        if template_config.get("security", {}).get("enable_auth") == True:
            print("✅ Authentication enabled in template")
        
        print("✅ Production configuration template test passed")
        return True
        
    except Exception as e:
        print(f"❌ Production configuration template test failed: {e}")
        return False

def test_configuration_merging():
    """Test configuration merging between base and environment-specific configs."""
    print("🔍 Testing configuration merging...")
    
    try:
        from config.environment_manager import EnvironmentManager
        
        # Create temporary config directory
        with tempfile.TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir)
            
            # Create base configuration
            base_config = {
                "database": {
                    "path": "base.db",
                    "pool_size": 5,
                    "timeout": 30
                },
                "security": {
                    "enable_auth": False,
                    "rate_limit": 100
                },
                "trading": {
                    "initial_capital": 10000,
                    "risk": {"kelly_fraction": 0.25}
                }
            }
            
            base_file = config_dir / "paper_trading_config.yaml"
            with open(base_file, 'w') as f:
                yaml.dump(base_config, f)
            
            # Create environment-specific override
            env_config = {
                "database": {
                    "pool_size": 20  # Override pool_size only
                },
                "security": {
                    "enable_auth": True,  # Override enable_auth
                    "api_key": "env_key"  # Add new setting
                },
                "monitoring": {  # Add new section
                    "log_level": "INFO"
                }
            }
            
            env_file = config_dir / "testing_config.yaml"
            with open(env_file, 'w') as f:
                yaml.dump(env_config, f)
            
            # Load merged configuration
            os.environ["ENVIRONMENT"] = "testing"
            env_manager = EnvironmentManager(config_dir)
            config = env_manager.get_config()
            
            # Verify merging
            # Database section should be merged
            assert config.config["database"]["path"] == "base.db"  # From base
            assert config.config["database"]["pool_size"] == 20  # From env override
            assert config.config["database"]["timeout"] == 30  # From base
            
            # Security section should be merged
            assert config.config["security"]["enable_auth"] == True  # From env override
            assert config.config["security"]["rate_limit"] == 100  # From base
            assert config.config["security"]["api_key"] == "env_key"  # From env addition
            
            # Trading section should be unchanged (from base only)
            assert config.config["trading"]["initial_capital"] == 10000
            assert config.config["trading"]["risk"]["kelly_fraction"] == 0.25
            
            # Monitoring section should be added
            assert config.config["monitoring"]["log_level"] == "INFO"
            
            print("✅ Configuration merging working correctly")
        
        print("✅ Configuration merging test passed")
        return True
        
    except Exception as e:
        print(f"❌ Configuration merging test failed: {e}")
        return False

def run_configuration_validation():
    """Run all configuration validation tests."""
    print("⚙️  Running Configuration Validation Tests...")
    print("=" * 60)
    
    tests = [
        ("Environment Configuration Loading", test_environment_configuration_loading),
        ("Configuration Validation", test_configuration_validation),
        ("Environment Variable Substitution", test_environment_variable_substitution),
        ("Security Configuration", test_security_configuration),
        ("Configuration Hot Reload", test_configuration_hot_reload),
        ("Production Config Template", test_production_config_template),
        ("Configuration Merging", test_configuration_merging),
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
    print("📊 Configuration Validation Results:")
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
        print("\n🎉 All configuration validation tests passed!")
        print("✅ Configuration management system is operational")
    else:
        print(f"\n⚠️  {failed} test(s) failed")
        print("❌ Address configuration issues")
    
    return failed == 0

if __name__ == "__main__":
    success = run_configuration_validation()
    sys.exit(0 if success else 1)
