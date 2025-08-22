"""
SMS notification service using Twilio API.
Handles message formatting and delivery for trading bot alerts.
"""

import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)

try:
    from twilio.rest import Client
    from twilio.base.exceptions import TwilioException
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False
    logger.warning("Twilio not available - SMS functionality disabled")


class SMSService:
    """
    SMS notification service using Twilio API.
    Handles message formatting and delivery for critical alerts and trading signals.
    """
    
    def __init__(self, twilio_config: Dict[str, Any]):
        """
        Initialize SMS service with Twilio configuration.
        
        Args:
            twilio_config: Dictionary containing Twilio settings:
                - account_sid: Twilio Account SID
                - auth_token: Twilio Auth Token
                - from_number: Twilio phone number to send from
                - to_numbers: List of recipient phone numbers
        """
        if not TWILIO_AVAILABLE:
            raise ImportError("Twilio package not installed. Install with: pip install twilio")
        
        self.account_sid = twilio_config.get('account_sid')
        self.auth_token = twilio_config.get('auth_token')
        self.from_number = twilio_config.get('from_number')
        self.to_numbers = twilio_config.get('to_numbers', [])
        
        # Validate required configuration
        if not all([self.account_sid, self.auth_token, self.from_number]):
            raise ValueError("Missing required Twilio configuration: account_sid, auth_token, or from_number")
        
        if not self.to_numbers:
            raise ValueError("No recipient phone numbers configured")
        
        # Initialize Twilio client
        try:
            self.client = Client(self.account_sid, self.auth_token)
            logger.info(f"SMS service initialized with {len(self.to_numbers)} recipients")
        except Exception as e:
            logger.error(f"Failed to initialize Twilio client: {e}")
            raise
    
    async def send_sms(self, message: str, to_numbers: Optional[List[str]] = None) -> bool:
        """
        Send SMS message to configured recipients.
        
        Args:
            message: SMS message content (max 1600 characters)
            to_numbers: Optional list of specific recipients (defaults to configured numbers)
            
        Returns:
            bool: True if SMS sent successfully to at least one recipient
        """
        if not TWILIO_AVAILABLE:
            logger.error("Twilio not available - cannot send SMS")
            return False
        
        recipients = to_numbers or self.to_numbers
        if not recipients:
            logger.error("No SMS recipients configured")
            return False
        
        # Truncate message if too long (SMS limit is 1600 chars for concatenated messages)
        if len(message) > 1600:
            message = message[:1597] + "..."
            logger.warning("SMS message truncated to 1600 characters")
        
        success_count = 0
        
        for to_number in recipients:
            try:
                # Send SMS in thread pool to avoid blocking
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self._send_sms_sync, message, to_number)
                success_count += 1
                logger.info(f"SMS sent successfully to {to_number}")
                
            except Exception as e:
                logger.error(f"Failed to send SMS to {to_number}: {e}")
        
        return success_count > 0
    
    def _send_sms_sync(self, message: str, to_number: str) -> None:
        """
        Synchronous SMS send operation.
        
        Args:
            message: SMS message content
            to_number: Recipient phone number
        """
        try:
            message_obj = self.client.messages.create(
                body=message,
                from_=self.from_number,
                to=to_number
            )
            logger.debug(f"SMS sent with SID: {message_obj.sid}")
            
        except TwilioException as e:
            logger.error(f"Twilio error sending SMS to {to_number}: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error sending SMS to {to_number}: {e}")
            raise
    
    async def send_critical_alert(self, message: str) -> bool:
        """
        Send critical alert SMS with high priority formatting.
        
        Args:
            message: Alert message content
            
        Returns:
            bool: True if SMS sent successfully
        """
        # Format critical alert with urgency indicators
        formatted_message = f"🚨 CRITICAL ALERT 🚨\n\n{message}\n\nTime: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        
        logger.info(f"Sending critical alert SMS: {message[:50]}...")
        return await self.send_sms(formatted_message)
    
    async def send_signal_alert(self, signal_data: Dict[str, Any]) -> bool:
        """
        Send trading signal alert SMS with formatted signal information.
        
        Args:
            signal_data: Dictionary containing signal information:
                - symbol: Trading symbol
                - signal_type: LONG/SHORT/FLAT
                - confidence: Signal confidence (0-1)
                - price: Current price
                - timestamp: Signal timestamp
                - model_output: Optional model predictions
                
        Returns:
            bool: True if SMS sent successfully
        """
        try:
            symbol = signal_data.get('symbol', 'UNKNOWN')
            signal_type = signal_data.get('signal_type', 'UNKNOWN')
            confidence = signal_data.get('confidence', 0)
            price = signal_data.get('price', 0)
            timestamp = signal_data.get('timestamp', datetime.now(timezone.utc))
            
            # Format timestamp
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            time_str = timestamp.strftime('%H:%M UTC')
            
            # Create concise signal message for SMS
            confidence_pct = confidence * 100
            signal_emoji = "📈" if signal_type == "LONG" else "📉" if signal_type == "SHORT" else "⏸️"
            
            message = (
                f"{signal_emoji} SIGNAL: {signal_type} {symbol}\n"
                f"Confidence: {confidence_pct:.1f}%\n"
                f"Price: ${price:.2f}\n"
                f"Time: {time_str}"
            )
            
            # Add model prediction if available and confidence is high
            if confidence >= 0.8 and signal_data.get('model_output'):
                model_output = signal_data['model_output']
                if isinstance(model_output, dict):
                    prediction = model_output.get('prediction', model_output.get('price_prediction'))
                    if prediction:
                        message += f"\nPrediction: ${prediction:.2f}"
            
            logger.info(f"Sending signal alert SMS for {symbol} {signal_type}")
            return await self.send_sms(message)
            
        except Exception as e:
            logger.error(f"Failed to format signal alert SMS: {e}")
            return False
    
    async def send_performance_alert(self, metrics: Dict[str, Any]) -> bool:
        """
        Send performance alert SMS with key metrics.
        
        Args:
            metrics: Dictionary containing performance metrics:
                - period: Summary period (daily/weekly)
                - total_pnl: Total P&L
                - total_return: Total return percentage
                - win_rate: Win rate percentage
                - total_trades: Number of trades
                
        Returns:
            bool: True if SMS sent successfully
        """
        try:
            period = metrics.get('period', 'Daily')
            pnl = metrics.get('total_pnl', 0)
            return_pct = metrics.get('total_return', 0) * 100
            win_rate = metrics.get('win_rate', 0) * 100
            trades = metrics.get('total_trades', 0)
            
            # Determine emoji based on performance
            if pnl > 0:
                emoji = "💰"
            elif pnl < 0:
                emoji = "📉"
            else:
                emoji = "⚖️"
            
            message = (
                f"{emoji} {period} Performance\n"
                f"P&L: ${pnl:,.2f} ({return_pct:+.2f}%)\n"
                f"Win Rate: {win_rate:.1f}%\n"
                f"Trades: {trades}"
            )
            
            logger.info(f"Sending performance alert SMS: {period} P&L ${pnl:,.2f}")
            return await self.send_sms(message)
            
        except Exception as e:
            logger.error(f"Failed to format performance alert SMS: {e}")
            return False
    
    async def send_error_alert(self, error_data: Dict[str, Any]) -> bool:
        """
        Send system error alert SMS.
        
        Args:
            error_data: Dictionary containing error information:
                - error_type: Type of error
                - severity: Error severity level
                - message: Error message
                - timestamp: Error timestamp
                
        Returns:
            bool: True if SMS sent successfully
        """
        try:
            error_type = error_data.get('error_type', 'System Error')
            severity = error_data.get('severity', 'medium')
            error_message = error_data.get('message', 'Unknown error occurred')
            timestamp = error_data.get('timestamp', datetime.now(timezone.utc))
            
            # Format timestamp
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            time_str = timestamp.strftime('%H:%M UTC')
            
            # Choose emoji based on severity
            severity_emojis = {
                'critical': '🚨',
                'high': '⚠️',
                'medium': '⚡',
                'low': 'ℹ️'
            }
            emoji = severity_emojis.get(severity.lower(), '⚠️')
            
            message = (
                f"{emoji} {severity.upper()}: {error_type}\n"
                f"{error_message[:100]}{'...' if len(error_message) > 100 else ''}\n"
                f"Time: {time_str}"
            )
            
            logger.info(f"Sending error alert SMS: {error_type} ({severity})")
            return await self.send_sms(message)
            
        except Exception as e:
            logger.error(f"Failed to format error alert SMS: {e}")
            return False
    
    def test_connection(self) -> bool:
        """
        Test Twilio connection and configuration.
        
        Returns:
            bool: True if connection test successful
        """
        if not TWILIO_AVAILABLE:
            logger.error("Twilio not available for connection test")
            return False
        
        try:
            # Test by fetching account information
            account = self.client.api.accounts(self.account_sid).fetch()
            logger.info(f"Twilio connection test successful - Account: {account.friendly_name}")
            return True
            
        except Exception as e:
            logger.error(f"Twilio connection test failed: {e}")
            return False
