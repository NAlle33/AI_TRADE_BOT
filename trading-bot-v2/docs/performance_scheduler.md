# Performance Scheduler Documentation

The `PerformanceScheduler` is a key component of the alert system that provides automated daily and weekly performance summary generation and distribution. It integrates with the existing `AlertManager` and `PortfolioAccountant` to deliver comprehensive performance reports on a scheduled basis.

## Overview

The Performance Scheduler addresses the need for regular, automated performance reporting by:

- Generating daily performance summaries at configurable times
- Creating weekly performance summaries on configurable days
- Using the existing alert infrastructure for delivery
- Providing manual trigger capabilities for testing
- Handling errors gracefully with comprehensive logging

## Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│ PerformanceScheduler │ ──► │ AlertManager     │ ──► │ Email/SMS       │
│                 │    │                  │    │ Services        │
└─────────────────┘    └──────────────────┘    └─────────────────┘
         │                       │
         ▼                       ▼
┌─────────────────┐    ┌──────────────────┐
│ PortfolioAccountant │    │ HTML Templates   │
│                 │    │ (daily/weekly)   │
└─────────────────┘    └──────────────────┘
```

## Configuration

### Alert Configuration

Configure the scheduler in `config/alert_config.yaml`:

```yaml
alerts:
  performance_alerts:
    enabled: true
    daily_summary_time: "23:59"  # UTC time (HH:MM format)
    weekly_summary_day: "sunday"  # Day of week for weekly summaries
    
    # Optional thresholds for alert priority
    loss_threshold: -0.02   # Alert if daily loss > 2%
    gain_threshold: 0.05    # Alert if daily gain > 5%
```

### Supported Time Formats

- **Daily Time**: 24-hour format (e.g., "23:59", "12:30", "06:00")
- **Weekly Day**: Day names (monday, tuesday, wednesday, thursday, friday, saturday, sunday)

### Default Values

- Daily summary time: 23:59 UTC
- Weekly summary day: Sunday
- Enabled: true

## Usage

### Basic Usage

```python
from alerts import PerformanceScheduler, AlertManager
from trading.paper_accounting import PortfolioAccountant

# Initialize components
alert_manager = AlertManager(config)
portfolio_accountant = PortfolioAccountant(initial_capital=10000)

# Create scheduler
scheduler = PerformanceScheduler(alert_manager, portfolio_accountant)

# Start scheduling
await scheduler.start_scheduler()

# Your trading bot runs here...

# Stop scheduling when done
await scheduler.stop_scheduler()
```

### Custom Configuration

```python
# Override default configuration
custom_config = {
    'enabled': True,
    'daily_summary_time': '12:00',  # Noon UTC
    'weekly_summary_day': 'friday'  # Friday summaries
}

scheduler = PerformanceScheduler(
    alert_manager, 
    portfolio_accountant, 
    config=custom_config
)
```

### Manual Triggers

```python
# Manually trigger summaries (useful for testing)
await scheduler.send_manual_summary('daily')
await scheduler.send_manual_summary('weekly')

# Check if summaries were sent successfully
daily_success = await scheduler.send_daily_summary()
weekly_success = await scheduler.send_weekly_summary()
```

### Status Monitoring

```python
# Get scheduler status
status = scheduler.get_scheduler_status()
print(f"Enabled: {status['enabled']}")
print(f"Running: {status['is_running']}")
print(f"Daily time: {status['daily_summary_time']}")
print(f"Weekly day: {status['weekly_summary_day']}")
```

## Integration with Trading Bot

### Main Bot Integration

```python
async def main():
    # Load configuration
    alert_config = load_alert_config('config/alert_config.yaml')
    
    # Initialize alert system
    alert_manager = AlertManager(alert_config['alerts'])
    
    # Initialize portfolio accounting with alert integration
    accountant = PortfolioAccountant(
        initial_capital=10000.0,
        alert_manager=alert_manager
    )
    
    # Initialize and start performance scheduler
    perf_scheduler = PerformanceScheduler(alert_manager, accountant)
    scheduler_started = await perf_scheduler.start_scheduler()
    
    if scheduler_started:
        logger.info("Performance scheduler started successfully")
    else:
        logger.warning("Performance scheduler failed to start")
    
    try:
        # Main trading bot loop
        while True:
            # Trading logic here...
            await asyncio.sleep(60)
            
    finally:
        # Cleanup
        await perf_scheduler.stop_scheduler()
        logger.info("Performance scheduler stopped")
```

### Error Handling

```python
try:
    await scheduler.start_scheduler()
except ImportError as e:
    logger.error(f"APScheduler not available: {e}")
    # Handle gracefully - continue without scheduling
except Exception as e:
    logger.error(f"Failed to start scheduler: {e}")
    # Handle other errors
```

## Summary Content

### Daily Summary Includes

- **Performance Metrics**
  - Total P&L for the day
  - Daily return percentage
  - Portfolio value and composition
  
- **Risk Metrics**
  - Sharpe ratio
  - Sortino ratio
  - Maximum drawdown
  - Value at Risk (95%)
  - Volatility

- **Trade Statistics**
  - Total trades executed
  - Win rate percentage
  - Best performing trade
  - Worst performing trade

- **Signal Performance**
  - Performance breakdown by signal type
  - Signal-specific win rates and P&L

### Weekly Summary Includes

All daily metrics plus:
- **Weekly Trends**
  - 7-day performance overview
  - Weekly return comparison
  - Risk metric trends

- **Extended Statistics**
  - More comprehensive trade analysis
  - Signal performance over the week
  - Portfolio composition changes

## Alert Priority Logic

The scheduler automatically sets alert priorities based on performance:

### Daily Summaries
- **HIGH**: Daily loss > 2% (configurable)
- **MEDIUM**: Daily gain > 5% (configurable)
- **LOW**: Normal performance

### Weekly Summaries
- **HIGH**: Weekly loss > 5%
- **MEDIUM**: Weekly gain > 10%
- **LOW**: Normal performance

## Dependencies

### Required Packages

```bash
pip install apscheduler>=3.10.0
```

### Optional Dependencies

- `plotly>=5.15.0` - For chart generation in summaries
- `matplotlib>=3.5.0` - Alternative charting library

## Error Handling

The scheduler includes comprehensive error handling:

### Startup Errors
- Missing APScheduler dependency
- Invalid configuration values
- Scheduler initialization failures

### Runtime Errors
- Portfolio data unavailable
- Alert sending failures
- Scheduler job failures

### Graceful Degradation
- Continues operation if individual summaries fail
- Logs errors without stopping the scheduler
- Provides fallback behavior for missing data

## Logging

The scheduler provides detailed logging:

```python
import logging

# Enable debug logging for scheduler
logging.getLogger('alerts.performance_scheduler').setLevel(logging.DEBUG)

# Log messages include:
# - Scheduler start/stop events
# - Summary generation attempts
# - Alert sending results
# - Error conditions and recovery
```

## Testing

### Unit Tests

Run the comprehensive test suite:

```bash
pytest alerts/test_performance_scheduler.py -v
```

### Manual Testing

```python
# Test daily summary
result = await scheduler.send_manual_summary('daily')
print(f"Daily summary sent: {result}")

# Test weekly summary
result = await scheduler.send_manual_summary('weekly')
print(f"Weekly summary sent: {result}")
```

## Troubleshooting

### Common Issues

1. **Scheduler won't start**
   - Check APScheduler installation
   - Verify configuration format
   - Check for port conflicts

2. **No summaries received**
   - Verify email configuration
   - Check alert manager setup
   - Review scheduler logs

3. **Invalid time format**
   - Use 24-hour format (HH:MM)
   - Ensure valid day names
   - Check timezone settings

4. **Performance data missing**
   - Verify PortfolioAccountant integration
   - Check trade history availability
   - Review metric calculation

### Debug Steps

1. Check scheduler status
2. Review configuration
3. Enable debug logging
4. Test manual triggers
5. Verify alert delivery

## Best Practices

1. **Configuration**
   - Use environment variables for sensitive settings
   - Test configuration changes in development
   - Document custom configurations

2. **Monitoring**
   - Monitor scheduler health
   - Track summary delivery success
   - Review performance trends

3. **Maintenance**
   - Regular log review
   - Performance optimization
   - Configuration updates

## Future Enhancements

Planned improvements include:
- Custom summary templates
- Performance charts in emails
- Configurable summary frequency
- Advanced filtering options
- Integration with external analytics
