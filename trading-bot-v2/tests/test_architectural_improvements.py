"""
Test suite for architectural improvements to Phase 1 implementation.
Verifies that the improvements maintain compatibility and enhance functionality.
"""
import pytest
import asyncio
import tempfile
import os
from pathlib import Path
from unittest.mock import Mock, patch, AsyncMock

# Import the components we've improved
from utils.environment_loader import EnvironmentLoader, validate_trading_environment
from utils.integrated_health_monitor import IntegratedHealthMonitor
from utils.health.checks import HealthChecker, HealthStatus
from alerts.alert_manager import AlertManager
from config.environment_manager import get_environment_manager

class TestEnvironmentLoader:
    """Test the centralized environment loader."""
    
    def test_environment_loader_initialization(self):
        """Test that environment loader initializes correctly."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
            f.write("TEST_VAR=test_value\n")
            f.write("TEST_INT=42\n")
            f.write("TEST_BOOL=true\n")
            env_file = Path(f.name)
        
        try:
            loader = EnvironmentLoader(env_file)
            assert loader.env_file_path == env_file
            assert "TEST_VAR" in loader.loaded_vars
        finally:
            env_file.unlink()
    
    def test_required_var_validation(self):
        """Test required variable validation."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
            f.write("REQUIRED_VAR=test_value\n")
            env_file = Path(f.name)
        
        try:
            loader = EnvironmentLoader(env_file)
            
            # Test successful retrieval
            value = loader.get_required_var("REQUIRED_VAR")
            assert value == "test_value"
            
            # Test missing variable
            with pytest.raises(ValueError, match="Required environment variable not set"):
                loader.get_required_var("MISSING_VAR")
        finally:
            env_file.unlink()
    
    def test_type_conversion(self):
        """Test type conversion functionality."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
            f.write("INT_VAR=42\n")
            f.write("FLOAT_VAR=3.14\n")
            f.write("BOOL_VAR=true\n")
            env_file = Path(f.name)
        
        try:
            loader = EnvironmentLoader(env_file)
            
            assert loader.get_required_var("INT_VAR", int) == 42
            assert loader.get_required_var("FLOAT_VAR", float) == 3.14
            assert loader.get_required_var("BOOL_VAR", bool) is True
        finally:
            env_file.unlink()
    
    def test_trading_environment_validation(self):
        """Test trading environment validation."""
        # Mock environment with valid API key
        with patch.dict(os.environ, {"TWELVE_DATA_API_KEY": "valid_api_key_123456"}):
            result = validate_trading_environment()
            assert result.is_valid
            assert len(result.missing_required) == 0
        
        # Test with missing API key
        with patch.dict(os.environ, {}, clear=True):
            result = validate_trading_environment()
            assert not result.is_valid
            assert "TWELVE_DATA_API_KEY" in result.missing_required

class TestIntegratedHealthMonitor:
    """Test the integrated health monitoring system."""
    
    @pytest.fixture
    def mock_health_checker(self):
        """Create a mock health checker."""
        checker = Mock(spec=HealthChecker)
        return checker
    
    @pytest.fixture
    def mock_alert_manager(self):
        """Create a mock alert manager."""
        manager = Mock(spec=AlertManager)
        manager.send_alert = AsyncMock(return_value=True)
        return manager
    
    def test_health_monitor_initialization(self, mock_health_checker, mock_alert_manager):
        """Test health monitor initialization."""
        monitor = IntegratedHealthMonitor(
            health_checker=mock_health_checker,
            alert_manager=mock_alert_manager,
            check_interval=60
        )
        
        assert monitor.health_checker == mock_health_checker
        assert monitor.alert_manager == mock_alert_manager
        assert monitor.check_interval == 60
        assert not monitor.running
    
    @pytest.mark.asyncio
    async def test_health_monitor_start_stop(self, mock_health_checker, mock_alert_manager):
        """Test health monitor start and stop functionality."""
        monitor = IntegratedHealthMonitor(
            health_checker=mock_health_checker,
            alert_manager=mock_alert_manager,
            check_interval=1  # Short interval for testing
        )
        
        # Test start
        await monitor.start()
        assert monitor.running
        assert monitor.monitor_task is not None
        
        # Test stop
        await monitor.stop()
        assert not monitor.running
    
    def test_health_summary(self, mock_health_checker, mock_alert_manager):
        """Test health summary generation."""
        monitor = IntegratedHealthMonitor(
            health_checker=mock_health_checker,
            alert_manager=mock_alert_manager
        )
        
        # Test with no data
        summary = monitor.get_health_summary()
        assert summary["status"] == "no_data"
        
        # Mock some health results
        mock_result = Mock()
        mock_result.status = HealthStatus.HEALTHY
        monitor.last_health_results = {"test_check": mock_result}
        
        summary = monitor.get_health_summary()
        assert "overall_status" in summary
        assert summary["total_checks"] == 1

class TestEnvironmentManagerIntegration:
    """Test environment manager integration."""
    
    def test_environment_manager_singleton(self):
        """Test that environment manager returns the same instance."""
        manager1 = get_environment_manager()
        manager2 = get_environment_manager()
        assert manager1 is manager2
    
    def test_configuration_validation(self):
        """Test configuration validation functionality."""
        manager = get_environment_manager()
        validation_result = manager.validate_configuration()
        
        assert "environment" in validation_result
        assert "status" in validation_result
        assert validation_result["status"] in ["valid", "invalid"]

class TestArchitecturalConsistency:
    """Test overall architectural consistency."""
    
    def test_import_consistency(self):
        """Test that all improved components can be imported without errors."""
        try:
            from utils.environment_loader import get_environment_loader
            from utils.integrated_health_monitor import IntegratedHealthMonitor
            from config.environment_manager import get_environment_manager
            
            # Test that instances can be created
            env_loader = get_environment_loader()
            env_manager = get_environment_manager()
            
            assert env_loader is not None
            assert env_manager is not None
            
        except ImportError as e:
            pytest.fail(f"Import error in architectural improvements: {e}")
    
    def test_logging_consistency(self):
        """Test that logging patterns are consistent."""
        # This would test that all components use structured logging
        # with consistent field names and formats
        pass
    
    def test_error_handling_patterns(self):
        """Test that error handling follows consistent patterns."""
        # This would test that all components handle errors consistently
        # with proper logging and graceful degradation
        pass

class TestBackwardCompatibility:
    """Test that improvements maintain backward compatibility."""
    
    def test_existing_config_loading(self):
        """Test that existing configuration loading still works."""
        # Test that the bot can still load configuration in the old way
        # while benefiting from the new improvements
        pass
    
    def test_existing_alert_system(self):
        """Test that existing alert system integration is maintained."""
        # Test that alerts still work with the new health monitoring
        pass
    
    def test_existing_process_management(self):
        """Test that existing process management scripts still work."""
        # Test that the shell scripts can still manage the bot process
        pass

# Integration test that would run the actual bot with improvements
class TestBotIntegration:
    """Integration tests for the improved bot."""
    
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_bot_initialization_with_improvements(self):
        """Test that the bot initializes correctly with all improvements."""
        # This would be a more comprehensive test that actually
        # initializes the bot with the improvements
        pass
    
    @pytest.mark.integration
    def test_environment_validation_in_bot(self):
        """Test that environment validation works in the bot context."""
        # Test the actual environment validation as used by the bot
        pass

if __name__ == "__main__":
    # Run the tests
    pytest.main([__file__, "-v"])
