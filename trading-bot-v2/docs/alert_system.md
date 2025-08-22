# Alert System Documentation

## Overview

The AI Trading Bot Alert System provides comprehensive monitoring and notification capabilities for trading signals, performance metrics, and system health. The system supports multiple notification channels (email, SMS) and integrates seamlessly with all trading bot components.

## Features

- **Multi-Channel Notifications**: Email and SMS alerts via SMTP and Twilio
- **Signal Alerts**: Real-time notifications for high-confidence trading signals
- **Performance Alerts**: Daily/weekly summaries and threshold-based alerts
- **Error Monitoring**: Automatic detection and alerting for system failures
- **Health Monitoring**: Continuous system health checks with alert escalation
- **Rate Limiting**: Intelligent spam prevention and alert batching
- **Template System**: Customizable HTML email templates
- **Configuration Management**: Environment-based configuration with templates

## Architecture

### Core Components

1. **AlertManager**: Central hub for all alert processing and delivery
2. **EmailService**: SMTP-based email notification service
3. **SMSService**: Twilio-based SMS notification service (optional)
4. **ErrorMonitor**: Automatic error detection and alerting
5. **PerformanceScheduler**: Scheduled performance summaries and threshold monitoring
6. **HealthChecker**: System health monitoring with alert integration

### Integration Points

- **SignalProcessor**: Alerts for high-confidence trading signals
- **PaperAccounting**: Performance threshold alerts and daily summaries
- **TradingScheduler**: Processing failure and timeout alerts
- **HealthChecker**: System health status alerts

## Configuration

### Environment Variables

Create a `.env` file based on `.env.template`:

```bash
# Email Configuration (Required)
ALERT_EMAIL_SENDER=your-email@gmail.com
ALERT_EMAIL_PASSWORD=your-gmail-app-password
ALERT_EMAIL_RECIPIENT=alerts@yourcompany.com

# SMS Configuration (Optional)
TWILIO_ACCOUNT_SID=your_twilio_account_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_FROM_NUMBER=+1234567890
ALERT_SMS_RECIPIENT=+1234567890
```

### Alert Configuration

The alert system is configured via `config/alert_config.yaml`:

```yaml
alerts:
  enabled: true
  
  # Email settings
  email:
    enabled: true
    smtp_server: "smtp.gmail.com"
    smtp_port: 587
    sender_email: "${ALERT_EMAIL_SENDER}"
    sender_password: "${ALERT_EMAIL_PASSWORD}"
    recipients:
      - "${ALERT_EMAIL_RECIPIENT}"
    use_tls: true
  
  # Signal alert settings
  signal_alerts:
    enabled: true
    confidence_threshold: 0.7
    include_model_output: true
  
  # Performance alert settings
  performance_alerts:
    enabled: true
    daily_summary_time: "23:59"
    loss_threshold: -0.02  # Alert if daily loss > 2%
    gain_threshold: 0.05   # Alert if daily gain > 5%
  
  # Error alert settings
  error_alerts:
    enabled: true
    critical_immediate: true
    warning_threshold: 3
```

## Usage

### Basic Integration

```python
from alerts.config_loader import load_alert_config
from alerts.alert_manager import AlertManager
from alerts.error_monitor import ErrorMonitor

# Load configuration
alert_config = load_alert_config('config/alert_config.yaml')

# Initialize AlertManager
alert_manager = AlertManager(alert_config['alerts'])

# Initialize ErrorMonitor
error_monitor = ErrorMonitor(alert_manager, alert_config['alerts']['error_alerts'])
error_monitor.start()
```

### Manual Alert Sending

```python
from alerts.alert_manager import Alert, AlertType, AlertPriority
from datetime import datetime, timezone

# Create a custom alert
alert = Alert(
    alert_type=AlertType.SYSTEM,
    priority=AlertPriority.HIGH,
    title="Custom Alert",
    message="This is a custom alert message",
    details={'custom_data': 'value'},
    timestamp=datetime.now(timezone.utc)
)

# Send the alert
await alert_manager.send_alert(alert)
```

### Performance Monitoring

```python
from alerts.performance_scheduler import PerformanceScheduler

# Initialize performance scheduler
perf_scheduler = PerformanceScheduler(alert_manager, portfolio_accountant)

# Start automated summaries
await perf_scheduler.start_scheduler()

# Send manual summary
await perf_scheduler.send_manual_summary('daily')
```

## Alert Types

### Signal Alerts

Triggered when the trading system generates high-confidence signals:

- **Trigger**: Signal confidence >= configured threshold
- **Content**: Signal type, confidence, model predictions, technical indicators
- **Frequency**: Rate limited to prevent spam

### Performance Alerts

#### Daily/Weekly Summaries
- **Schedule**: Configurable daily and weekly times
- **Content**: P&L breakdown, risk metrics, trade statistics, performance charts

#### Threshold Alerts
- **Loss Threshold**: Alert when daily loss exceeds configured percentage
- **Gain Threshold**: Alert when daily gain exceeds configured percentage
- **Drawdown Alert**: Alert when maximum drawdown exceeds threshold
- **Sharpe Ratio Alert**: Alert when Sharpe ratio drops below threshold

### Error Alerts

#### System Errors
- **Database Failures**: Connection issues, query failures
- **Network Errors**: API timeouts, connection failures
- **Model Errors**: Inference failures, model loading issues
- **Execution Errors**: Trade execution failures

#### Health Check Alerts
- **Critical Issues**: Immediate alerts for system-critical problems
- **Warning Accumulation**: Alerts after consecutive warnings exceed threshold
- **Resource Monitoring**: CPU, memory, disk space alerts

## Email Templates

The system uses customizable HTML templates located in `alerts/templates/`:

- `signal_alert.html`: Trading signal notifications
- `daily_summary.html`: Daily performance summaries
- `weekly_summary.html`: Weekly performance summaries
- `error_alert.html`: System error notifications

### Template Customization

Templates use Jinja2 syntax and support dynamic content:

```html
<h2>{{ alert.title }}</h2>
<p><strong>Priority:</strong> {{ alert.priority.value.title() }}</p>
<p><strong>Time:</strong> {{ alert.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC') }}</p>

{% if alert.details.signal_type %}
<p><strong>Signal:</strong> {{ alert.details.signal_type }}</p>
<p><strong>Confidence:</strong> {{ "%.1f%%" | format(alert.details.confidence * 100) }}</p>
{% endif %}
```

## Rate Limiting

The system includes intelligent rate limiting to prevent alert spam:

### Configuration
```yaml
rate_limiting:
  enabled: true
  max_emails_per_hour: 10
  max_emails_per_day: 50
  cooldown_minutes:
    signal: 5      # Minimum time between signal alerts
    performance: 60 # Minimum time between performance alerts
    error: 1       # Minimum time between error alerts
```

### Behavior
- **Cooldown Periods**: Minimum time between alerts of the same type
- **Hourly Limits**: Maximum alerts per hour across all types
- **Daily Limits**: Maximum alerts per day across all types
- **Priority Override**: Critical alerts can bypass some limits

## Testing

### Integration Tests

Run the comprehensive test suite:

```bash
# Full pytest suite
python -m pytest tests/test_alert_system_integration.py -v

# Simple integration test
python tests/test_integration_simple.py
```

### Manual Testing

Test individual components:

```bash
# Test email service
python -m alerts.test_email_service

# Test SMS service (if configured)
python -m alerts.test_sms_service

# Test complete alert system
python -m alerts.test_alert_system
```

## Troubleshooting

### Common Issues

#### Email Not Sending

1. **Check Gmail App Password**: Ensure you're using an App Password, not your regular password
2. **Verify SMTP Settings**: Confirm server and port settings
3. **Check Environment Variables**: Ensure all required variables are set
4. **Review Logs**: Check for SMTP authentication errors

```bash
# Test email configuration
python -c "
from alerts.config_loader import load_alert_config
from alerts.alert_manager import AlertManager
config = load_alert_config('config/alert_config.yaml')
am = AlertManager(config['alerts'])
print('Email service:', 'OK' if am.email_service else 'FAILED')
"
```

#### SMS Not Working

1. **Verify Twilio Credentials**: Check Account SID and Auth Token
2. **Confirm Phone Numbers**: Ensure numbers are in E.164 format (+1234567890)
3. **Check Twilio Balance**: Ensure sufficient account balance
4. **Review Twilio Logs**: Check Twilio console for delivery status

#### Rate Limiting Issues

1. **Check Cooldown Settings**: Verify cooldown periods in configuration
2. **Review Alert Frequency**: Ensure alerts aren't being triggered too frequently
3. **Monitor Rate Limits**: Check hourly/daily limits

#### Performance Issues

1. **Database Connectivity**: Ensure database is accessible for health checks
2. **Memory Usage**: Monitor system resources during alert processing
3. **Network Latency**: Check SMTP/API response times

### Debugging

Enable debug logging:

```python
import logging
logging.getLogger('alerts').setLevel(logging.DEBUG)
```

Check alert system status:

```python
from alerts.config_loader import load_alert_config
from alerts.alert_manager import AlertManager

config = load_alert_config('config/alert_config.yaml')
alert_manager = AlertManager(config['alerts'])

print(f"Email service: {'✓' if alert_manager.email_service else '✗'}")
print(f"SMS service: {'✓' if alert_manager.sms_service else '✗'}")
print(f"Rate limiting: {'✓' if alert_manager.rate_limiter else '✗'}")
```

## Security Considerations

### Credential Management
- Store sensitive credentials in environment variables
- Use Gmail App Passwords instead of regular passwords
- Regularly rotate API keys and passwords
- Never commit credentials to version control

### Network Security
- Use TLS for all SMTP connections
- Validate all external API responses
- Implement proper error handling to avoid information leakage

### Data Privacy
- Sanitize sensitive data in alert content
- Avoid including account balances or API keys in alerts
- Use secure channels for alert delivery

## Production Deployment

### Environment Setup

1. **Configure Environment Variables**: Set all required variables in production
2. **Test Alert Delivery**: Verify email/SMS delivery in production environment
3. **Monitor Alert Volume**: Set appropriate rate limits for production load
4. **Set Up Monitoring**: Monitor alert system health and delivery rates

### Best Practices

1. **Use Separate Credentials**: Different credentials for dev/staging/production
2. **Monitor Alert Effectiveness**: Track alert delivery and response rates
3. **Regular Testing**: Periodically test alert delivery
4. **Backup Notification Channels**: Configure multiple recipients for critical alerts

### Scaling Considerations

- **Queue Management**: Consider message queues for high-volume environments
- **Database Performance**: Optimize health check queries for large databases
- **Network Resilience**: Implement retry logic for network failures
- **Resource Monitoring**: Monitor memory and CPU usage of alert components

## Configuration Examples

### Development Configuration

```yaml
alerts:
  enabled: true
  email:
    enabled: true
    recipients: ["dev@company.com"]
  signal_alerts:
    enabled: false  # Disable in development
    confidence_threshold: 0.5
  performance_alerts:
    enabled: true
    daily_summary_time: "12:00"  # Noon for dev testing
    loss_threshold: -0.05  # More relaxed threshold
  error_alerts:
    enabled: true
    warning_threshold: 1  # Lower threshold for dev
  rate_limiting:
    max_emails_per_hour: 20  # Higher limit for dev
```

### Production Configuration

```yaml
alerts:
  enabled: true
  email:
    enabled: true
    recipients:
      - "alerts@company.com"
      - "risk@company.com"
  sms:
    enabled: true  # Enable SMS for production
  signal_alerts:
    enabled: true
    confidence_threshold: 0.8  # Higher threshold
  performance_alerts:
    enabled: true
    daily_summary_time: "23:59"
    loss_threshold: -0.01  # Strict threshold
  error_alerts:
    enabled: true
    critical_immediate: true
    warning_threshold: 3
  rate_limiting:
    max_emails_per_hour: 8  # Lower limit for production
```

## Monitoring and Metrics

### Alert System Health

Monitor these key metrics:

1. **Alert Delivery Rate**: Percentage of alerts successfully delivered
2. **Response Time**: Time from alert trigger to delivery
3. **Error Rate**: Percentage of failed alert deliveries
4. **Rate Limiting**: Frequency of rate-limited alerts

### Performance Metrics

```python
# Get alert system statistics
stats = alert_manager.get_statistics()
print(f"Alerts sent today: {stats['alerts_sent_today']}")
print(f"Success rate: {stats['success_rate']:.2%}")
print(f"Average response time: {stats['avg_response_time_ms']:.1f}ms")
```

### Health Monitoring

```python
# Check alert system health
health = alert_manager.get_health_status()
print(f"System healthy: {health['healthy']}")
print(f"Email service: {health['email_service_status']}")
print(f"SMS service: {health['sms_service_status']}")
```

## Advanced Features

### Custom Alert Types

Create custom alert types for specific use cases:

```python
from alerts.alert_manager import Alert, AlertType, AlertPriority

class CustomAlertType(AlertType):
    RISK_MANAGEMENT = "risk_management"
    COMPLIANCE = "compliance"
    MARKET_EVENT = "market_event"

# Create custom alert
custom_alert = Alert(
    alert_type=CustomAlertType.RISK_MANAGEMENT,
    priority=AlertPriority.HIGH,
    title="Risk Limit Exceeded",
    message="Portfolio risk has exceeded configured limits",
    details={
        'current_risk': 0.15,
        'risk_limit': 0.10,
        'recommended_action': 'Reduce position sizes'
    },
    timestamp=datetime.now(timezone.utc)
)
```

### Alert Aggregation

Implement alert aggregation for high-frequency events:

```python
from alerts.aggregation import AlertAggregator

# Initialize aggregator
aggregator = AlertAggregator(
    window_minutes=5,
    max_alerts_per_window=3
)

# Aggregate similar alerts
aggregated_alert = aggregator.aggregate_alerts([alert1, alert2, alert3])
```

### Webhook Integration

Add webhook support for external systems:

```python
from alerts.webhooks import WebhookService

webhook_service = WebhookService(
    url="https://your-webhook-endpoint.com/alerts",
    headers={"Authorization": "Bearer your-token"}
)

# Send alert via webhook
await webhook_service.send_alert(alert)
```

## Migration Guide

### From Previous Versions

If upgrading from a previous version:

1. **Update Configuration**: Migrate old config format to new structure
2. **Update Environment Variables**: Add new required variables
3. **Test Integration**: Run integration tests to verify functionality
4. **Update Templates**: Migrate custom templates to new format

### Breaking Changes

#### Version 2.0
- Configuration format changed from JSON to YAML
- Environment variable names updated
- Alert priority enum values changed

#### Version 1.5
- Email template format updated
- Rate limiting configuration restructured

## FAQ

### Q: How do I set up Gmail for alerts?

A: Use Gmail App Passwords:
1. Enable 2-factor authentication on your Google account
2. Go to Google Account settings > Security > App passwords
3. Generate an app password for "Mail"
4. Use this password in `ALERT_EMAIL_PASSWORD`

### Q: Can I use other email providers?

A: Yes, configure the SMTP settings:
```yaml
email:
  smtp_server: "smtp.your-provider.com"
  smtp_port: 587  # or 465 for SSL
  use_tls: true   # or false for SSL
```

### Q: How do I reduce alert spam?

A: Adjust rate limiting settings:
```yaml
rate_limiting:
  enabled: true
  max_emails_per_hour: 5  # Reduce limit
  cooldown_minutes:
    signal: 15  # Increase cooldown
```

### Q: Can I customize alert templates?

A: Yes, edit templates in `alerts/templates/` directory. Use Jinja2 syntax for dynamic content.

### Q: How do I test the alert system?

A: Run the integration test:
```bash
python tests/test_integration_simple.py
```

## API Reference

### AlertManager

```python
class AlertManager:
    def __init__(self, config: Dict[str, Any])
    async def send_alert(self, alert: Alert) -> bool
    def get_statistics(self) -> Dict[str, Any]
    def get_health_status(self) -> Dict[str, Any]
```

### ErrorMonitor

```python
class ErrorMonitor:
    def __init__(self, alert_manager: AlertManager, config: Dict[str, Any])
    def start(self) -> None
    def stop(self) -> None
    @property
    def is_running(self) -> bool
```

### PerformanceScheduler

```python
class PerformanceScheduler:
    def __init__(self, alert_manager: AlertManager, portfolio_accountant: PaperAccounting)
    async def start_scheduler(self) -> bool
    async def stop_scheduler(self) -> None
    async def send_manual_summary(self, summary_type: str) -> bool
```

For detailed API documentation, see the source code in the `alerts/` directory.
