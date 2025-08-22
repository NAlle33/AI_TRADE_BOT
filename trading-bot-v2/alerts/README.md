# Alert System

The Alert System provides comprehensive notification capabilities for the AI Trading Bot, supporting email alerts for trading signals, performance summaries, and system errors.

## Features

- **Email Notifications**: Professional HTML email templates with fallback text content
- **Multiple Alert Types**: Trading signals, performance summaries, and error alerts
- **Template System**: Customizable Jinja2 templates with CSS styling
- **Rate Limiting**: Prevents alert spam with configurable cooldown periods
- **Error Handling**: Robust error handling with graceful fallbacks
- **Async Support**: Non-blocking email delivery using asyncio

## Components

### EmailService
- SMTP email delivery with TLS support
- HTML template rendering using Jinja2
- CSS inlining with premailer (optional)
- Professional email formatting
- Fallback to basic HTML if templates unavailable

### SMSService
- Twilio API integration for SMS delivery
- Critical alert notifications via SMS
- Trading signal alerts for high-confidence signals
- Performance and error alert summaries
- Message formatting with emojis and concise content
- Automatic message truncation for SMS limits

### AlertManager
- Central coordination of all alert types
- Rate limiting and spam prevention
- Integration with multiple notification channels
- Alert priority management
- Correlation ID tracking

### Templates
- `signal_alert.html`: Trading signal notifications
- `daily_summary.html`: Daily performance reports
- `weekly_summary.html`: Weekly performance reports
- `error_alert.html`: System error notifications

## Configuration

### Environment Variables
```bash
# Required for email alerts
export ALERT_EMAIL_SENDER='your-email@gmail.com'
export ALERT_EMAIL_PASSWORD='your-app-password'  # Use app password for Gmail
export ALERT_EMAIL_RECIPIENT='recipient@example.com'

# Optional for SMS alerts
export TWILIO_ACCOUNT_SID='your-twilio-sid'
export TWILIO_AUTH_TOKEN='your-twilio-token'
export TWILIO_FROM_NUMBER='+1234567890'
export ALERT_SMS_RECIPIENT='+1234567890'
```

### Configuration File
The alert system is configured via `config/alert_config.yaml`:

```yaml
alerts:
  enabled: true
  
  email:
    enabled: true
    smtp_server: "smtp.gmail.com"
    smtp_port: 587
    sender_email: "${ALERT_EMAIL_SENDER}"
    sender_password: "${ALERT_EMAIL_PASSWORD}"
    recipients:
      - "${ALERT_EMAIL_RECIPIENT}"
  
  signal_alerts:
    enabled: true
    confidence_threshold: 0.7
    
  performance_alerts:
    enabled: true
    daily_summary_time: "23:59"
    loss_threshold: -0.02
    
  error_alerts:
    enabled: true
    critical_immediate: true
```

## Usage

### Basic Usage
```python
import asyncio
from alerts import AlertManager
from datetime import datetime, timezone

# Load configuration
config = load_alert_config()  # Your config loading function
alert_manager = AlertManager(config['alerts'])

# Send a trading signal alert
signal_data = {
    'symbol': 'BTC/USD',
    'signal_type': 'LONG',
    'confidence': 0.85,
    'timestamp': datetime.now(timezone.utc),
    'price': 45000.50,
    'model_output': {...},
    'technical_indicators': {...}
}

signal_alert = alert_manager.create_signal_alert(signal_data)
await alert_manager.send_alert(signal_alert)
```

### Performance Summary
```python
# Send daily performance summary
performance_data = {
    'period': 'Daily',
    'total_pnl': 1250.75,
    'total_return': 2.45,
    'sharpe_ratio': 1.85,
    'win_rate': 68.5,
    'total_trades': 12,
    'best_trade': {...},
    'worst_trade': {...},
    'timestamp': datetime.now(timezone.utc)
}

perf_alert = alert_manager.create_performance_alert(performance_data)
await alert_manager.send_alert(perf_alert)
```

### Error Alerts
```python
# Send system error alert
error_data = {
    'error_type': 'Database Connection Error',
    'severity': 'high',
    'message': 'Failed to connect to database',
    'stack_trace': '...',
    'system_status': {...},
    'timestamp': datetime.now(timezone.utc),
    'correlation_id': 'ERR-2024-001'
}

error_alert = alert_manager.create_error_alert(error_data)
await alert_manager.send_alert(error_alert)
```

## Testing

### Run Test Suite
```bash
cd trading-bot-v2/alerts
python test_alert_system.py
```

### Test Email Service Only
```bash
python test_email_service.py
```

### Test Template Rendering
The test suite includes template rendering tests that work without email configuration.

## Gmail Setup

For Gmail SMTP, you need to:

1. Enable 2-factor authentication
2. Generate an app password:
   - Go to Google Account settings
   - Security → 2-Step Verification → App passwords
   - Generate password for "Mail"
   - Use this password as `ALERT_EMAIL_PASSWORD`

## Dependencies

Required packages (already in requirements.txt):
- `jinja2>=3.0.0` - Template engine
- `premailer>=3.10.0` - CSS inlining (optional)
- `apscheduler>=3.10.0` - Advanced scheduling for performance summaries

## Integration Points

The alert system integrates with:
- **SignalProcessor**: Trading signal alerts
- **PortfolioAccountant**: Performance summary alerts
- **HealthChecker**: System error alerts
- **TradingScheduler**: Scheduled performance reports
- **PerformanceScheduler**: Automated daily/weekly performance summaries

## Rate Limiting

The system includes rate limiting to prevent spam:
- Configurable cooldown periods between alerts
- Maximum alerts per hour/day limits
- Priority-based alert queuing

## SMS Integration

The SMS service integrates seamlessly with the AlertManager:

```python
from alerts import SMSService

# Direct SMS usage (optional)
sms_config = {
    'account_sid': 'your_twilio_sid',
    'auth_token': 'your_twilio_token',
    'from_number': '+1234567890',
    'to_numbers': ['+1987654321']
}

sms_service = SMSService(sms_config)

# Send critical alert
await sms_service.send_critical_alert("Trading system offline!")

# Send signal alert
signal_data = {
    'symbol': 'ETH/USD',
    'signal_type': 'LONG',
    'confidence': 0.92,
    'price': 2450.75
}
await sms_service.send_signal_alert(signal_data)
```

**SMS Alert Routing:**
- **Critical alerts**: Always sent via SMS
- **High-confidence signals**: Sent via SMS if confidence > 80%
- **Performance alerts**: Sent via SMS for significant changes
- **Error alerts**: Sent via SMS for high/critical severity

## Error Handling

- Graceful fallback to basic HTML if templates fail
- Continues operation if email service unavailable
- Comprehensive logging for troubleshooting
- Non-blocking async operations

## Future Enhancements

- Slack/Discord webhook integration
- Alert dashboard and management UI
- Advanced analytics and metrics
- Alert batching and aggregation

## Troubleshooting

### Common Issues

1. **Email not sending**: Check SMTP credentials and network connectivity
2. **Templates not found**: Verify templates directory exists and contains HTML files
3. **Rate limiting**: Check cooldown periods in configuration
4. **Import errors**: Ensure all dependencies are installed

### Debug Mode
Enable debug logging to troubleshoot issues:
```python
import logging
logging.getLogger('alerts').setLevel(logging.DEBUG)
```

## Performance Scheduler

The `PerformanceScheduler` provides automated daily and weekly performance summary generation and distribution.

### Features

- **Daily Summaries**: Automated daily performance reports at configurable time
- **Weekly Summaries**: Weekly performance reports on configurable day
- **Async Scheduling**: Non-blocking scheduling using APScheduler
- **Error Handling**: Comprehensive error handling and graceful degradation
- **Manual Triggers**: Ability to manually trigger summaries for testing

### Configuration

Configure scheduling in `alert_config.yaml`:

```yaml
performance_alerts:
  enabled: true
  daily_summary_time: "23:59"  # UTC time for daily summaries
  weekly_summary_day: "sunday"  # Day for weekly summaries
```

### Usage

```python
from alerts import PerformanceScheduler, AlertManager

# Initialize components
alert_manager = AlertManager(config)
portfolio_accountant = PortfolioAccountant(initial_capital=10000)

# Create and start scheduler
scheduler = PerformanceScheduler(alert_manager, portfolio_accountant)
await scheduler.start_scheduler()

# Manual summary triggers (for testing)
await scheduler.send_manual_summary('daily')
await scheduler.send_manual_summary('weekly')

# Check scheduler status
status = scheduler.get_scheduler_status()
print(f"Scheduler running: {status['is_running']}")

# Stop scheduler when done
await scheduler.stop_scheduler()
```

### Integration Example

```python
async def main():
    # Initialize alert system
    alert_config = load_alert_config('config/alert_config.yaml')
    alert_manager = AlertManager(alert_config['alerts'])

    # Initialize portfolio accounting with alerts
    accountant = PortfolioAccountant(
        initial_capital=10000.0,
        alert_manager=alert_manager
    )

    # Start performance scheduler
    perf_scheduler = PerformanceScheduler(alert_manager, accountant)
    await perf_scheduler.start_scheduler()

    # Your trading bot logic here...

    # Cleanup
    await perf_scheduler.stop_scheduler()
```

### Summary Content

Performance summaries include:

- **P&L Metrics**: Total P&L, return percentage, portfolio value
- **Risk Metrics**: Sharpe ratio, Sortino ratio, max drawdown, VaR
- **Trade Statistics**: Win rate, total trades, best/worst trades
- **Signal Performance**: Performance breakdown by signal type
- **Visual Formatting**: HTML email templates with charts and styling

### Scheduling Details

- **Daily Summaries**: Run at configured UTC time (default 23:59)
- **Weekly Summaries**: Run on configured day at same time as daily
- **Timezone**: All scheduling uses UTC timezone
- **Persistence**: Scheduler state is maintained across restarts
- **Error Recovery**: Failed summaries are logged but don't stop scheduler
