"""
Test suite for SignalProcessor alert integration.
Tests the integration between SignalProcessor and AlertManager for signal notifications.
"""
import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timezone

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from trading.signal_processor import SignalProcessor, Signal
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority


class TestSignalProcessorAlerts:
    """Test SignalProcessor alert integration."""
    
    def setup_method(self):
        """Set up test fixtures."""
        # Mock alert manager
        self.mock_alert_manager = Mock(spec=AlertManager)
        self.mock_alert_manager.send_alert = AsyncMock(return_value=True)
        
        # Alert configuration
        self.alert_config = {
            'signal_alerts': {
                'enabled': True,
                'confidence_threshold': 0.7,
                'include_model_output': True
            }
        }
        
        # Create signal processor with alert integration
        self.signal_processor = SignalProcessor(
            kelly_fraction=0.1,
            use_model_inference=False,  # Use rule-based for testing
            alert_manager=self.mock_alert_manager,
            alert_config=self.alert_config
        )
    
    def test_signal_processor_initialization_with_alerts(self):
        """Test that SignalProcessor initializes correctly with alert manager."""
        assert self.signal_processor.alert_manager is self.mock_alert_manager
        assert self.signal_processor.signal_alerts_enabled is True
        assert self.signal_processor.confidence_threshold == 0.7
    
    def test_signal_processor_initialization_without_alerts(self):
        """Test that SignalProcessor works without alert manager."""
        processor = SignalProcessor(kelly_fraction=0.1)
        assert processor.alert_manager is None
        assert processor.signal_alerts_enabled is False
    
    def test_high_confidence_signal_triggers_alert(self):
        """Test that high-confidence signals trigger alerts."""
        # Create features that will generate a high-confidence signal
        features = {'momentum': 0.8}  # High momentum for LONG signal
        
        # Generate signal
        signal = self.signal_processor.generate_signal(
            symbol="BTC-USD",
            bar_end_time_utc="2024-01-01T12:00:00Z",
            features=features,
            account_balance=10000.0
        )
        
        # Verify signal was generated
        assert signal is not None
        assert signal.signal_type == "LONG"
        assert signal.confidence == 0.8  # Should match momentum value
        
        # Verify alert was sent (confidence 0.8 > threshold 0.7)
        self.mock_alert_manager.send_alert.assert_called_once()
        
        # Verify alert details
        call_args = self.mock_alert_manager.send_alert.call_args[0][0]
        assert isinstance(call_args, Alert)
        assert call_args.alert_type == AlertType.SIGNAL
        assert call_args.priority == AlertPriority.MEDIUM  # 0.8 confidence = MEDIUM
        assert "BTC-USD" in call_args.title
        assert "LONG" in call_args.title
    
    def test_low_confidence_signal_no_alert(self):
        """Test that low-confidence signals don't trigger alerts."""
        # Create features that will generate a low-confidence signal
        features = {'momentum': 0.5}  # Low momentum
        
        # Generate signal
        signal = self.signal_processor.generate_signal(
            symbol="BTC-USD",
            bar_end_time_utc="2024-01-01T12:00:00Z",
            features=features,
            account_balance=10000.0
        )
        
        # Verify signal was generated but no alert sent
        assert signal is not None
        assert signal.confidence == 0.5  # Below threshold of 0.7
        self.mock_alert_manager.send_alert.assert_not_called()
    
    def test_alerts_disabled_no_alert_sent(self):
        """Test that alerts are not sent when disabled."""
        # Create processor with alerts disabled
        disabled_config = {
            'signal_alerts': {
                'enabled': False,
                'confidence_threshold': 0.7
            }
        }
        
        processor = SignalProcessor(
            kelly_fraction=0.1,
            use_model_inference=False,
            alert_manager=self.mock_alert_manager,
            alert_config=disabled_config
        )
        
        # Generate high-confidence signal
        features = {'momentum': 0.9}
        signal = processor.generate_signal(
            symbol="BTC-USD",
            bar_end_time_utc="2024-01-01T12:00:00Z",
            features=features,
            account_balance=10000.0
        )
        
        # Verify signal generated but no alert sent
        assert signal is not None
        assert signal.confidence == 0.9
        self.mock_alert_manager.send_alert.assert_not_called()
    
    def test_get_signal_priority_mapping(self):
        """Test signal priority mapping based on confidence."""
        # Test high confidence
        priority = self.signal_processor._get_signal_priority(0.95)
        assert priority == AlertPriority.HIGH
        
        # Test medium confidence
        priority = self.signal_processor._get_signal_priority(0.85)
        assert priority == AlertPriority.MEDIUM
        
        # Test low confidence
        priority = self.signal_processor._get_signal_priority(0.75)
        assert priority == AlertPriority.LOW
    
    def test_format_signal_message(self):
        """Test signal message formatting."""
        signal = Signal(
            symbol="BTC-USD",
            signal_type="LONG",
            confidence=0.85,
            bar_end_time_utc="2024-01-01T12:00:00Z",
            position_size_fraction=0.05,
            model_output={"method": "rule_based", "uncertainty": 0.15}
        )
        
        features = {'momentum': 0.85, 'close': 45000.0}
        
        message = self.signal_processor._format_signal_message(signal, features)
        
        # Verify message content
        assert "BTC-USD" in message
        assert "LONG" in message
        assert "85.0%" in message  # Confidence
        assert "5.0%" in message   # Position size
        assert "rule_based" in message
        assert "15.0%" in message  # Uncertainty
        assert "0.850" in message  # Momentum
    
    def test_prepare_signal_details(self):
        """Test signal details preparation for alerts."""
        signal = Signal(
            symbol="BTC-USD",
            signal_type="SHORT",
            confidence=0.9,
            bar_end_time_utc="2024-01-01T12:00:00Z",
            position_size_fraction=0.08,
            model_output={"method": "ensemble_model"}
        )
        
        features = {'momentum': -0.9, 'close': 44000.0}
        
        details = self.signal_processor._prepare_signal_details(signal, features)
        
        # Verify details structure
        assert details['symbol'] == "BTC-USD"
        assert details['signal_type'] == "SHORT"
        assert details['confidence'] == 0.9
        assert details['confidence_percent'] == 90.0
        assert details['position_size_percent'] == 8.0
        assert details['current_price'] == 44000.0
        assert details['alert_threshold'] == 0.7
        assert details['model_output']['method'] == "ensemble_model"
        assert details['features']['momentum'] == -0.9
    
    @patch('asyncio.create_task')
    def test_send_signal_alert_async_task_creation(self, mock_create_task):
        """Test that signal alerts are sent asynchronously."""
        # Generate high-confidence signal
        features = {'momentum': 0.9}
        
        signal = self.signal_processor.generate_signal(
            symbol="BTC-USD",
            bar_end_time_utc="2024-01-01T12:00:00Z",
            features=features,
            account_balance=10000.0
        )
        
        # Verify async task was created
        assert signal is not None
        mock_create_task.assert_called_once()
        
        # Verify the task is for sending an alert
        task_arg = mock_create_task.call_args[0][0]
        # The task should be a coroutine for alert_manager.send_alert
        assert hasattr(task_arg, '__await__')  # It's a coroutine


if __name__ == "__main__":
    pytest.main([__file__])
