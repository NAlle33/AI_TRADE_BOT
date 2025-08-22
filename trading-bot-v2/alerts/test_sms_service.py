"""
Test suite for SMS notification service.
Tests SMSService functionality including Twilio integration and message formatting.
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timezone
import sys
from pathlib import Path

# Add the alerts directory to the path for testing
sys.path.insert(0, str(Path(__file__).parent))

from sms_service import SMSService


class TestSMSService:
    """Test cases for SMSService class."""
    
    @pytest.fixture
    def sms_config(self):
        """Sample SMS configuration for testing."""
        return {
            'account_sid': 'test_account_sid',
            'auth_token': 'test_auth_token',
            'from_number': '+1234567890',
            'to_numbers': ['+1987654321', '+1555123456']
        }
    
    @pytest.fixture
    def mock_twilio_client(self):
        """Mock Twilio client for testing."""
        mock_client = Mock()
        mock_message = Mock()
        mock_message.sid = 'test_message_sid'
        mock_client.messages.create.return_value = mock_message
        return mock_client
    
    def test_sms_service_init_success(self, sms_config):
        """Test successful SMS service initialization."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client') as mock_client_class:
                mock_client = Mock()
                mock_client_class.return_value = mock_client
                
                service = SMSService(sms_config)
                
                assert service.account_sid == 'test_account_sid'
                assert service.auth_token == 'test_auth_token'
                assert service.from_number == '+1234567890'
                assert service.to_numbers == ['+1987654321', '+1555123456']
                assert service.client == mock_client
                mock_client_class.assert_called_once_with('test_account_sid', 'test_auth_token')
    
    def test_sms_service_init_twilio_unavailable(self, sms_config):
        """Test SMS service initialization when Twilio is not available."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', False):
            with pytest.raises(ImportError, match="Twilio package not installed"):
                SMSService(sms_config)

    def test_sms_service_init_missing_config(self):
        """Test SMS service initialization with missing configuration."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            # Missing account_sid
            config = {
                'auth_token': 'test_auth_token',
                'from_number': '+1234567890',
                'to_numbers': ['+1987654321']
            }
            with pytest.raises(ValueError, match="Missing required Twilio configuration"):
                SMSService(config)
            
            # Missing to_numbers
            config = {
                'account_sid': 'test_account_sid',
                'auth_token': 'test_auth_token',
                'from_number': '+1234567890',
                'to_numbers': []
            }
            with pytest.raises(ValueError, match="No recipient phone numbers configured"):
                SMSService(config)
    
    @pytest.mark.asyncio
    async def test_send_sms_success(self, sms_config, mock_twilio_client):
        """Test successful SMS sending."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                service = SMSService(sms_config)
                
                result = await service.send_sms("Test message")
                
                assert result is True
                assert mock_twilio_client.messages.create.call_count == 2  # Two recipients
    
    @pytest.mark.asyncio
    async def test_send_sms_twilio_unavailable(self, sms_config):
        """Test SMS sending when Twilio is not available."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client') as mock_client_class:
                service = SMSService(sms_config)
                
                # Simulate Twilio becoming unavailable after init
                with patch('alerts.sms_service.TWILIO_AVAILABLE', False):
                    result = await service.send_sms("Test message")
                    
                    assert result is False
    
    @pytest.mark.asyncio
    async def test_send_sms_message_truncation(self, sms_config, mock_twilio_client):
        """Test SMS message truncation for long messages."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                service = SMSService(sms_config)
                
                # Create a message longer than 1600 characters
                long_message = "A" * 1700
                
                result = await service.send_sms(long_message)
                
                assert result is True
                # Check that the message was truncated
                call_args = mock_twilio_client.messages.create.call_args_list[0][1]
                assert len(call_args['body']) == 1600
                assert call_args['body'].endswith("...")
    
    @pytest.mark.asyncio
    async def test_send_critical_alert(self, sms_config, mock_twilio_client):
        """Test sending critical alert SMS."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                service = SMSService(sms_config)
                
                result = await service.send_critical_alert("System failure detected")
                
                assert result is True
                # Check that the message includes critical alert formatting
                call_args = mock_twilio_client.messages.create.call_args_list[0][1]
                assert "🚨 CRITICAL ALERT 🚨" in call_args['body']
                assert "System failure detected" in call_args['body']
                assert "Time:" in call_args['body']
    
    @pytest.mark.asyncio
    async def test_send_signal_alert(self, sms_config, mock_twilio_client):
        """Test sending trading signal alert SMS."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                service = SMSService(sms_config)
                
                signal_data = {
                    'symbol': 'BTCUSD',
                    'signal_type': 'LONG',
                    'confidence': 0.85,
                    'price': 45000.50,
                    'timestamp': datetime.now(timezone.utc),
                    'model_output': {'prediction': 46000.00}
                }
                
                result = await service.send_signal_alert(signal_data)
                
                assert result is True
                # Check message content
                call_args = mock_twilio_client.messages.create.call_args_list[0][1]
                message = call_args['body']
                assert "📈 SIGNAL: LONG BTCUSD" in message
                assert "Confidence: 85.0%" in message
                assert "Price: $45000.50" in message
                assert "Prediction: $46000.00" in message
    
    @pytest.mark.asyncio
    async def test_send_performance_alert(self, sms_config, mock_twilio_client):
        """Test sending performance alert SMS."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                service = SMSService(sms_config)
                
                metrics = {
                    'period': 'Daily',
                    'total_pnl': 1250.75,
                    'total_return': 0.025,
                    'win_rate': 0.65,
                    'total_trades': 8
                }
                
                result = await service.send_performance_alert(metrics)
                
                assert result is True
                # Check message content
                call_args = mock_twilio_client.messages.create.call_args_list[0][1]
                message = call_args['body']
                assert "💰 Daily Performance" in message
                assert "P&L: $1,250.75 (+2.50%)" in message
                assert "Win Rate: 65.0%" in message
                assert "Trades: 8" in message
    
    @pytest.mark.asyncio
    async def test_send_error_alert(self, sms_config, mock_twilio_client):
        """Test sending error alert SMS."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                service = SMSService(sms_config)
                
                error_data = {
                    'error_type': 'Database Connection Error',
                    'severity': 'critical',
                    'message': 'Failed to connect to trading database after 3 retries',
                    'timestamp': datetime.now(timezone.utc)
                }
                
                result = await service.send_error_alert(error_data)
                
                assert result is True
                # Check message content
                call_args = mock_twilio_client.messages.create.call_args_list[0][1]
                message = call_args['body']
                assert "🚨 CRITICAL: Database Connection Error" in message
                assert "Failed to connect to trading database" in message
                assert "Time:" in message
    
    def test_test_connection_success(self, sms_config, mock_twilio_client):
        """Test successful connection test."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                # Mock account fetch
                mock_account = Mock()
                mock_account.friendly_name = "Test Account"
                mock_twilio_client.api.accounts.return_value.fetch.return_value = mock_account
                
                service = SMSService(sms_config)
                result = service.test_connection()
                
                assert result is True
    
    def test_test_connection_failure(self, sms_config, mock_twilio_client):
        """Test connection test failure."""
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client', return_value=mock_twilio_client):
                # Mock account fetch failure
                mock_twilio_client.api.accounts.return_value.fetch.side_effect = Exception("Connection failed")
                
                service = SMSService(sms_config)
                result = service.test_connection()
                
                assert result is False


if __name__ == "__main__":
    # Run basic tests without pytest
    print("Running basic SMS service tests...")
    
    # Test configuration validation
    try:
        config = {
            'account_sid': 'test_sid',
            'auth_token': 'test_token',
            'from_number': '+1234567890',
            'to_numbers': ['+1987654321']
        }
        
        with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
            with patch('alerts.sms_service.Client') as mock_client:
                service = SMSService(config)
                print("✅ SMS service initialization test passed")
        
    except Exception as e:
        print(f"❌ SMS service initialization test failed: {e}")
    
    print("SMS service tests completed!")
