"""
Email notification service using SMTP.
Handles HTML formatting, templates, and delivery for trading bot alerts.
"""

import smtplib
import ssl
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone
from pathlib import Path
import logging
import jinja2
from jinja2 import Environment, FileSystemLoader, select_autoescape

logger = logging.getLogger(__name__)

try:
    import premailer
    PREMAILER_AVAILABLE = True
except ImportError:
    PREMAILER_AVAILABLE = False
    logger.warning("premailer not available - emails will not have inlined CSS")


class EmailService:
    """
    Email notification service for trading bot alerts.
    Supports HTML templates and professional formatting.
    """
    
    def __init__(self, smtp_config: Dict[str, Any]):
        """
        Initialize email service with SMTP configuration.
        
        Args:
            smtp_config: Dictionary containing SMTP settings:
                - smtp_server: SMTP server hostname
                - smtp_port: SMTP server port
                - sender_email: Sender email address
                - sender_password: Sender email password/app password
                - recipients: List of recipient email addresses
                - use_tls: Whether to use TLS (default: True)
        """
        self.smtp_server = smtp_config.get('smtp_server', 'smtp.gmail.com')
        self.smtp_port = smtp_config.get('smtp_port', 587)
        self.sender_email = smtp_config.get('sender_email')
        self.sender_password = smtp_config.get('sender_password')
        self.recipients = smtp_config.get('recipients', [])
        self.use_tls = smtp_config.get('use_tls', True)
        
        # Validate required configuration
        if not self.sender_email or not self.sender_password:
            raise ValueError("sender_email and sender_password are required")
        
        if not self.recipients:
            raise ValueError("At least one recipient email is required")
        
        # Setup Jinja2 template environment
        template_dir = Path(__file__).parent / 'templates'
        template_dir.mkdir(exist_ok=True)
        
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )
        
        logger.info(f"EmailService initialized with {len(self.recipients)} recipients")

    def _process_html_for_email(self, html_content: str) -> str:
        """
        Process HTML content for email compatibility.
        Inlines CSS if premailer is available.

        Args:
            html_content: Raw HTML content

        Returns:
            str: Processed HTML content
        """
        if not PREMAILER_AVAILABLE:
            return html_content

        try:
            p = premailer.Premailer(
                html=html_content,
                base_path=None,
                preserve_internal_links=True,
                exclude_pseudoclasses=True,
                strip_important=False,
                external_styles=None,
                remove_classes=False
            )
            return p.transform()
        except Exception as e:
            logger.warning(f"Failed to process HTML with premailer: {e}")
            return html_content
    
    async def send_email(self, subject: str, html_content: str, text_content: str = None) -> bool:
        """
        Send email with HTML and optional text content.
        
        Args:
            subject: Email subject line
            html_content: HTML email content
            text_content: Plain text email content (optional)
            
        Returns:
            bool: True if email sent successfully, False otherwise
        """
        try:
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.sender_email
            msg['To'] = ', '.join(self.recipients)
            
            # Add text content if provided
            if text_content:
                text_part = MIMEText(text_content, 'plain')
                msg.attach(text_part)

            # Process and add HTML content
            processed_html = self._process_html_for_email(html_content)
            html_part = MIMEText(processed_html, 'html')
            msg.attach(html_part)
            
            # Send email
            await self._send_smtp_email(msg)
            
            logger.info(f"Email sent successfully: {subject}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email '{subject}': {e}")
            return False
    
    async def _send_smtp_email(self, msg: MIMEMultipart) -> None:
        """
        Send email via SMTP server.
        
        Args:
            msg: Email message to send
        """
        # Run SMTP operations in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._smtp_send_sync, msg)
    
    def _smtp_send_sync(self, msg: MIMEMultipart) -> None:
        """
        Synchronous SMTP send operation.
        
        Args:
            msg: Email message to send
        """
        context = ssl.create_default_context()
        
        with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
            if self.use_tls:
                server.starttls(context=context)
            server.login(self.sender_email, self.sender_password)
            server.send_message(msg)
    
    async def send_trading_signal_alert(self, signal_data: Dict[str, Any]) -> bool:
        """
        Send trading signal alert email.
        
        Args:
            signal_data: Dictionary containing signal information:
                - symbol: Trading symbol
                - signal_type: LONG/SHORT/FLAT
                - confidence: Signal confidence (0-1)
                - timestamp: Signal timestamp
                - price: Current price
                - model_output: Model predictions (optional)
                - technical_indicators: Technical analysis data (optional)
                
        Returns:
            bool: True if email sent successfully
        """
        try:
            # Prepare basic template data
            template_data = {
                'symbol': signal_data.get('symbol', 'Unknown'),
                'signal_type': signal_data.get('signal_type', 'Unknown'),
                'confidence': signal_data.get('confidence', 0),
                'confidence_percent': round(signal_data.get('confidence', 0) * 100, 1),
                'timestamp': signal_data.get('timestamp', datetime.now(timezone.utc)),
                'price': signal_data.get('price', 0),
                'model_output': signal_data.get('model_output', {}),
                'technical_indicators': signal_data.get('technical_indicators', {}),
                'formatted_timestamp': signal_data.get('timestamp', datetime.now(timezone.utc)).strftime('%Y-%m-%d %H:%M:%S UTC'),

                # Position sizing data
                'position_size_fraction': signal_data.get('position_size_fraction', 0),
                'position_size_percent': round(signal_data.get('position_size_fraction', 0) * 100, 1),
                'kelly_fraction': signal_data.get('kelly_fraction', 0.1),
                'alert_threshold': signal_data.get('alert_threshold', 0.7),
                'correlation_id': signal_data.get('correlation_id'),

                # Risk assessment data
                'risk_assessment': self._prepare_risk_assessment(signal_data),

                # Market context data
                'market_context': self._prepare_market_context(signal_data)
            }
            
            # Render HTML template
            try:
                template = self.jinja_env.get_template('signal_alert.html')
                html_content = template.render(**template_data)
            except jinja2.TemplateNotFound:
                # Fallback to basic HTML if template not found
                html_content = self._generate_basic_signal_html(template_data)
            
            # Create subject
            signal_type = template_data['signal_type']
            symbol = template_data['symbol']
            confidence = template_data['confidence_percent']
            subject = f"🚨 Trading Signal: {signal_type} {symbol} ({confidence}% confidence)"
            
            # Create text content
            text_content = self._generate_signal_text(template_data)
            
            return await self.send_email(subject, html_content, text_content)
            
        except Exception as e:
            logger.error(f"Failed to send trading signal alert: {e}")
            return False
    
    async def send_performance_summary(self, metrics: Dict[str, Any]) -> bool:
        """
        Send performance summary email.
        
        Args:
            metrics: Dictionary containing performance metrics:
                - period: Summary period (daily/weekly)
                - total_pnl: Total P&L
                - total_return: Total return percentage
                - sharpe_ratio: Sharpe ratio
                - win_rate: Win rate percentage
                - total_trades: Number of trades
                - best_trade: Best performing trade
                - worst_trade: Worst performing trade
                - timestamp: Summary timestamp
                
        Returns:
            bool: True if email sent successfully
        """
        try:
            # Prepare template data
            template_data = {
                'period': metrics.get('period', 'Daily'),
                'total_pnl': metrics.get('total_pnl', 0),
                'total_return': metrics.get('total_return', 0),
                'sharpe_ratio': metrics.get('sharpe_ratio', 0),
                'win_rate': metrics.get('win_rate', 0),
                'total_trades': metrics.get('total_trades', 0),
                'best_trade': metrics.get('best_trade', {}),
                'worst_trade': metrics.get('worst_trade', {}),
                'timestamp': metrics.get('timestamp', datetime.now(timezone.utc)),
                'formatted_timestamp': metrics.get('timestamp', datetime.now(timezone.utc)).strftime('%Y-%m-%d %H:%M:%S UTC')
            }
            
            # Render HTML template
            try:
                template_name = f"{metrics.get('period', 'daily').lower()}_summary.html"
                template = self.jinja_env.get_template(template_name)
                html_content = template.render(**template_data)
            except jinja2.TemplateNotFound:
                # Fallback to basic HTML if template not found
                html_content = self._generate_basic_performance_html(template_data)
            
            # Create subject
            period = template_data['period']
            pnl = template_data['total_pnl']
            pnl_emoji = "📈" if pnl >= 0 else "📉"
            subject = f"{pnl_emoji} {period} Performance Summary: ${pnl:,.2f} P&L"
            
            # Create text content
            text_content = self._generate_performance_text(template_data)
            
            return await self.send_email(subject, html_content, text_content)
            
        except Exception as e:
            logger.error(f"Failed to send performance summary: {e}")
            return False
    
    async def send_error_alert(self, error_data: Dict[str, Any]) -> bool:
        """
        Send system error alert email.
        
        Args:
            error_data: Dictionary containing error information:
                - error_type: Type of error
                - severity: Error severity (low/medium/high/critical)
                - message: Error message
                - stack_trace: Stack trace (optional)
                - system_status: System status snapshot (optional)
                - timestamp: Error timestamp
                - correlation_id: Correlation ID for tracking
                
        Returns:
            bool: True if email sent successfully
        """
        try:
            # Prepare template data
            template_data = {
                'error_type': error_data.get('error_type', 'Unknown Error'),
                'severity': error_data.get('severity', 'medium'),
                'message': error_data.get('message', 'No message provided'),
                'stack_trace': error_data.get('stack_trace', ''),
                'system_status': error_data.get('system_status', {}),
                'timestamp': error_data.get('timestamp', datetime.now(timezone.utc)),
                'correlation_id': error_data.get('correlation_id', 'N/A'),
                'formatted_timestamp': error_data.get('timestamp', datetime.now(timezone.utc)).strftime('%Y-%m-%d %H:%M:%S UTC')
            }
            
            # Render HTML template
            try:
                template = self.jinja_env.get_template('error_alert.html')
                html_content = template.render(**template_data)
            except jinja2.TemplateNotFound:
                # Fallback to basic HTML if template not found
                html_content = self._generate_basic_error_html(template_data)
            
            # Create subject with severity emoji
            severity_emojis = {
                'low': '⚠️',
                'medium': '🔶',
                'high': '🔴',
                'critical': '🚨'
            }
            severity = template_data['severity']
            emoji = severity_emojis.get(severity, '⚠️')
            error_type = template_data['error_type']
            subject = f"{emoji} System Alert: {error_type} ({severity.upper()})"
            
            # Create text content
            text_content = self._generate_error_text(template_data)
            
            return await self.send_email(subject, html_content, text_content)
            
        except Exception as e:
            logger.error(f"Failed to send error alert: {e}")
            return False

    def _generate_basic_signal_html(self, data: Dict[str, Any]) -> str:
        """Generate basic HTML for signal alert when template is not available."""
        return f"""
        <html>
        <body style="font-family: Arial, sans-serif; margin: 20px;">
            <h2 style="color: #2c3e50;">Trading Signal Alert</h2>
            <div style="background-color: #f8f9fa; padding: 15px; border-radius: 5px; margin: 10px 0;">
                <p><strong>Symbol:</strong> {data['symbol']}</p>
                <p><strong>Signal:</strong> <span style="color: {'green' if data['signal_type'] == 'LONG' else 'red' if data['signal_type'] == 'SHORT' else 'orange'};">{data['signal_type']}</span></p>
                <p><strong>Confidence:</strong> {data['confidence_percent']}%</p>
                <p><strong>Price:</strong> ${data['price']:,.2f}</p>
                <p><strong>Time:</strong> {data['formatted_timestamp']}</p>
            </div>
        </body>
        </html>
        """

    def _generate_basic_performance_html(self, data: Dict[str, Any]) -> str:
        """Generate basic HTML for performance summary when template is not available."""
        return f"""
        <html>
        <body style="font-family: Arial, sans-serif; margin: 20px;">
            <h2 style="color: #2c3e50;">{data['period']} Performance Summary</h2>
            <div style="background-color: #f8f9fa; padding: 15px; border-radius: 5px; margin: 10px 0;">
                <p><strong>Total P&L:</strong> <span style="color: {'green' if data['total_pnl'] >= 0 else 'red'};">${data['total_pnl']:,.2f}</span></p>
                <p><strong>Total Return:</strong> {data['total_return']:.2f}%</p>
                <p><strong>Sharpe Ratio:</strong> {data['sharpe_ratio']:.2f}</p>
                <p><strong>Win Rate:</strong> {data['win_rate']:.1f}%</p>
                <p><strong>Total Trades:</strong> {data['total_trades']}</p>
                <p><strong>Generated:</strong> {data['formatted_timestamp']}</p>
            </div>
        </body>
        </html>
        """

    def _generate_basic_error_html(self, data: Dict[str, Any]) -> str:
        """Generate basic HTML for error alert when template is not available."""
        severity_colors = {
            'low': '#ffc107',
            'medium': '#fd7e14',
            'high': '#dc3545',
            'critical': '#721c24'
        }
        color = severity_colors.get(data['severity'], '#ffc107')

        return f"""
        <html>
        <body style="font-family: Arial, sans-serif; margin: 20px;">
            <h2 style="color: {color};">System Error Alert</h2>
            <div style="background-color: #f8f9fa; padding: 15px; border-radius: 5px; margin: 10px 0;">
                <p><strong>Error Type:</strong> {data['error_type']}</p>
                <p><strong>Severity:</strong> <span style="color: {color}; text-transform: uppercase;">{data['severity']}</span></p>
                <p><strong>Message:</strong> {data['message']}</p>
                <p><strong>Time:</strong> {data['formatted_timestamp']}</p>
                <p><strong>Correlation ID:</strong> {data['correlation_id']}</p>
                {f"<p><strong>Stack Trace:</strong><br><pre style='background-color: #f1f1f1; padding: 10px; overflow-x: auto;'>{data['stack_trace']}</pre></p>" if data['stack_trace'] else ""}
            </div>
        </body>
        </html>
        """

    def _generate_signal_text(self, data: Dict[str, Any]) -> str:
        """Generate plain text content for signal alert."""
        return f"""
Trading Signal Alert

Symbol: {data['symbol']}
Signal: {data['signal_type']}
Confidence: {data['confidence_percent']}%
Price: ${data['price']:,.2f}
Time: {data['formatted_timestamp']}

This is an automated alert from your trading bot.
        """.strip()

    def _generate_performance_text(self, data: Dict[str, Any]) -> str:
        """Generate plain text content for performance summary."""
        return f"""
{data['period']} Performance Summary

Total P&L: ${data['total_pnl']:,.2f}
Total Return: {data['total_return']:.2f}%
Sharpe Ratio: {data['sharpe_ratio']:.2f}
Win Rate: {data['win_rate']:.1f}%
Total Trades: {data['total_trades']}
Generated: {data['formatted_timestamp']}

This is an automated report from your trading bot.
        """.strip()

    def _generate_error_text(self, data: Dict[str, Any]) -> str:
        """Generate plain text content for error alert."""
        text = f"""
System Error Alert

Error Type: {data['error_type']}
Severity: {data['severity'].upper()}
Message: {data['message']}
Time: {data['formatted_timestamp']}
Correlation ID: {data['correlation_id']}
        """

        if data['stack_trace']:
            text += f"\n\nStack Trace:\n{data['stack_trace']}"

        text += "\n\nThis is an automated alert from your trading bot."
        return text.strip()

    def _prepare_risk_assessment(self, signal_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Prepare risk assessment data for template.

        Args:
            signal_data: Signal data dictionary

        Returns:
            Dict containing risk assessment information or None
        """
        try:
            price = signal_data.get('price', 0)
            confidence = signal_data.get('confidence', 0)
            model_output = signal_data.get('model_output', {})
            features = signal_data.get('features', {})

            if not price:
                return None

            risk_assessment = {}

            # Calculate stop loss based on volatility or percentage
            volatility = features.get('volatility', 0.02)  # Default 2% volatility
            signal_type = signal_data.get('signal_type', 'FLAT')

            if signal_type == 'LONG':
                # For long positions, stop loss below entry
                stop_loss = price * (1 - max(volatility * 2, 0.02))  # At least 2% stop
                take_profit = price * (1 + max(volatility * 3, 0.05))  # At least 5% target
            elif signal_type == 'SHORT':
                # For short positions, stop loss above entry
                stop_loss = price * (1 + max(volatility * 2, 0.02))  # At least 2% stop
                take_profit = price * (1 - max(volatility * 3, 0.05))  # At least 5% target
            else:
                stop_loss = None
                take_profit = None

            if stop_loss and take_profit:
                risk_assessment['stop_loss'] = stop_loss
                risk_assessment['take_profit'] = take_profit

                # Calculate risk/reward ratio
                if signal_type == 'LONG':
                    risk = price - stop_loss
                    reward = take_profit - price
                elif signal_type == 'SHORT':
                    risk = stop_loss - price
                    reward = price - take_profit
                else:
                    risk = reward = 0

                if risk > 0:
                    risk_assessment['risk_reward_ratio'] = reward / risk

            # Add volatility information
            if volatility:
                risk_assessment['volatility'] = volatility * 100  # Convert to percentage

            # Add VaR estimate based on confidence and volatility
            if confidence and volatility:
                # Simple VaR estimate: lower confidence = higher risk
                var_estimate = (1 - confidence) * volatility
                risk_assessment['var'] = var_estimate

            return risk_assessment if risk_assessment else None

        except Exception as e:
            logger.warning(f"Failed to prepare risk assessment: {e}")
            return None

    def _prepare_market_context(self, signal_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Prepare market context data for template.

        Args:
            signal_data: Signal data dictionary

        Returns:
            Dict containing market context information or None
        """
        try:
            features = signal_data.get('features', {})
            model_output = signal_data.get('model_output', {})

            if not features and not model_output:
                return None

            market_context = {}

            # Extract momentum information
            momentum = features.get('momentum')
            if momentum is not None:
                market_context['momentum'] = momentum

            # Extract trend strength
            trend_strength = features.get('trend_strength')
            if trend_strength is not None:
                market_context['trend_strength'] = trend_strength

            # Determine volume profile based on available data
            volume = features.get('volume')
            avg_volume = features.get('avg_volume')
            if volume and avg_volume:
                volume_ratio = volume / avg_volume
                if volume_ratio > 1.5:
                    market_context['volume_profile'] = 'high'
                elif volume_ratio < 0.5:
                    market_context['volume_profile'] = 'low'
                else:
                    market_context['volume_profile'] = 'normal'

            # Determine market regime based on volatility and momentum
            volatility = features.get('volatility', 0)
            if momentum is not None and volatility:
                if abs(momentum) > 0.5 and volatility < 0.03:
                    market_context['market_regime'] = 'trending'
                elif volatility > 0.05:
                    market_context['market_regime'] = 'volatile'
                else:
                    market_context['market_regime'] = 'ranging'

            # Add any additional context from model output
            if 'market_regime' in model_output:
                market_context['market_regime'] = model_output['market_regime']

            return market_context if market_context else None

        except Exception as e:
            logger.warning(f"Failed to prepare market context: {e}")
            return None
