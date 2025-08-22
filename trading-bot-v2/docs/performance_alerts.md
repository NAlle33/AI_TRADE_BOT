# Performance Alert System

## Overview

The Performance Alert System monitors portfolio metrics in real-time and triggers alerts when predefined thresholds are exceeded. This system is integrated into the `PaperAccounting` class and works seamlessly with the existing alert infrastructure.

## Features

### Alert Types

1. **Daily Loss Alerts**: Triggered when daily portfolio loss exceeds threshold
2. **Daily Gain Alerts**: Triggered when daily portfolio gain exceeds threshold  
3. **Drawdown Alerts**: Triggered when maximum drawdown exceeds threshold
4. **Sharpe Ratio Alerts**: Triggered when Sharpe ratio falls below threshold

### Key Capabilities

- **Real-time Monitoring**: Alerts are checked every time portfolio metrics are calculated
- **Configurable Thresholds**: All alert thresholds can be configured via YAML
- **Duplicate Prevention**: Prevents multiple alerts on the same day
- **Async Integration**: Seamlessly integrates with the async alert delivery system
- **Rich Alert Details**: Includes comprehensive portfolio metrics in alert details

## Configuration

Performance alerts are configured in `config/alert_config.yaml`:

```yaml
performance_alerts:
  enabled: true
  loss_threshold: -0.02      # Alert if daily loss > 2%
  gain_threshold: 0.05       # Alert if daily gain > 5%
  sharpe_threshold: 1.0      # Alert if Sharpe ratio < 1.0
  drawdown_threshold: -0.05  # Alert if drawdown > 5%
```

## Integration

### PaperAccounting Integration

The `PaperAccounting` class has been enhanced with alert capabilities:

```python
from alerts.alert_manager import AlertManager

# Initialize with alert manager
alert_manager = AlertManager(alert_config)
accounting = PaperAccounting(
    initial_capital=10000.0,
    alert_manager=alert_manager
)

# Alerts are automatically checked when calculating metrics
metrics = accounting.calculate_portfolio_metrics(positions, prices, cash)

# Send any pending alerts
await accounting.send_pending_alerts()
```

### Alert Flow

1. **Metric Calculation**: When `calculate_portfolio_metrics()` is called
2. **Threshold Checking**: Performance metrics are compared against configured thresholds
3. **Alert Creation**: Alerts are created for threshold breaches
4. **Alert Storage**: Alerts are stored as pending for async delivery
5. **Alert Delivery**: Pending alerts are sent via `send_pending_alerts()`

## Alert Details

Each performance alert includes comprehensive details:

### Daily Loss Alert
```json
{
  "alert_type": "daily_loss",
  "daily_return": -0.03,
  "threshold": -0.02,
  "total_value": 9700.0,
  "total_return": -3.0,
  "unrealized_pnl": -300.0,
  "realized_pnl": 0.0,
  "max_drawdown": 0.03,
  "sharpe_ratio": 0.5,
  "timestamp": "2024-01-15T14:30:25Z"
}
```

### Daily Gain Alert
```json
{
  "alert_type": "daily_gain",
  "daily_return": 0.06,
  "threshold": 0.05,
  "total_value": 10600.0,
  "total_return": 6.0,
  "unrealized_pnl": 600.0,
  "realized_pnl": 0.0,
  "best_position": "BTCUSD",
  "win_rate": 75.0,
  "timestamp": "2024-01-15T14:30:25Z"
}
```

### Drawdown Alert
```json
{
  "alert_type": "drawdown",
  "drawdown": 0.08,
  "threshold": -0.05,
  "total_value": 9200.0,
  "peak_value": 10000.0,
  "total_return": -8.0,
  "volatility": 0.15,
  "var_95": -0.025,
  "worst_position": "ETHUSD",
  "timestamp": "2024-01-15T14:30:25Z"
}
```

### Sharpe Ratio Alert
```json
{
  "alert_type": "sharpe_ratio",
  "sharpe_ratio": 0.8,
  "threshold": 1.0,
  "sortino_ratio": 1.2,
  "volatility": 0.18,
  "total_return": 5.0,
  "max_drawdown": 0.03,
  "win_rate": 65.0,
  "timestamp": "2024-01-15T14:30:25Z"
}
```

## Usage Examples

### Basic Usage

```python
# Initialize accounting with alerts
accounting = PaperAccounting(
    initial_capital=10000.0,
    alert_manager=alert_manager
)

# Normal operation - alerts are checked automatically
positions = get_current_positions()
prices = get_current_prices()
cash = get_available_cash()

metrics = accounting.calculate_portfolio_metrics(positions, prices, cash)

# Send any triggered alerts
await accounting.send_pending_alerts()
```

### Checking Pending Alerts

```python
# Check what alerts are pending without sending them
pending_alerts = accounting.get_pending_alerts()
print(f"Pending alerts: {len(pending_alerts)}")

for alert in pending_alerts:
    print(f"Alert: {alert.title} - Priority: {alert.priority}")
```

### Custom Alert Handling

```python
# Get pending alerts and handle them custom way
pending_alerts = accounting.get_pending_alerts()

for alert in pending_alerts:
    if alert.priority == AlertPriority.CRITICAL:
        # Handle critical alerts immediately
        await alert_manager.send_alert(alert)
    else:
        # Queue non-critical alerts for batch processing
        alert_queue.append(alert)

# Clear pending alerts after custom handling
accounting._pending_alerts.clear()
```

## Testing

The performance alert system includes comprehensive tests:

```bash
# Run performance alert tests
cd trading-bot-v2
python -m pytest tests/test_performance_alerts.py -v
```

### Test Coverage

- Alert trigger conditions
- Threshold breach detection
- Alert detail structure
- Duplicate prevention
- Configuration handling
- Async alert delivery

## Best Practices

1. **Threshold Tuning**: Start with conservative thresholds and adjust based on strategy performance
2. **Alert Frequency**: Use the duplicate prevention feature to avoid alert spam
3. **Monitoring**: Regularly review alert frequency and effectiveness
4. **Testing**: Test alert thresholds in paper trading before production
5. **Documentation**: Keep alert configurations documented and version controlled

## Troubleshooting

### Common Issues

1. **No Alerts Triggered**: Check if performance_alerts.enabled is true in config
2. **Duplicate Alerts**: Alerts are prevented on the same day by design
3. **Missing Alert Details**: Ensure all required metrics are calculated
4. **Async Issues**: Use `await accounting.send_pending_alerts()` to send alerts

### Debug Information

Enable debug logging to troubleshoot alert issues:

```python
import logging
logging.getLogger('trading.paper_accounting').setLevel(logging.DEBUG)
```

## Future Enhancements

- **Custom Alert Rules**: Support for user-defined alert conditions
- **Alert Analytics**: Track alert frequency and effectiveness
- **Alert Templates**: Customizable alert message templates
- **Alert Escalation**: Multi-level alert escalation based on severity
- **Alert Dashboard**: Web interface for alert management and history
