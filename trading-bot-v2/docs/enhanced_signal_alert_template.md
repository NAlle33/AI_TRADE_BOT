# Enhanced Signal Alert Template Documentation

## Overview

The enhanced signal alert template (`trading-bot-v2/alerts/templates/signal_alert.html`) provides comprehensive trading signal notifications with advanced risk assessment, position sizing, and market context information. This template is part of Task 2.2 of the Alert System Implementation Plan.

## Features

### 🎯 Core Signal Information
- **Signal Type**: LONG/SHORT/FLAT with color-coded styling
- **Confidence Level**: Visual progress bar with percentage
- **Symbol and Current Price**: Clear identification
- **Timestamp**: Alert generation time with correlation ID

### 💰 Position Sizing & Risk Management
- **Position Size**: Percentage of portfolio allocation
- **Kelly Fraction**: Risk-adjusted position sizing methodology
- **Risk Level**: Visual indicator (Low/Medium/High) based on confidence
- **Position Value**: Dollar amount for the recommended position
- **Risk-Adjusted Sizing**: Confirmation of advanced risk management

### ⚠️ Risk Assessment
- **Stop Loss**: Calculated based on volatility and technical analysis
- **Take Profit**: Target price with risk/reward optimization
- **Entry Price**: Current market price for reference
- **Value at Risk (VaR)**: 99% confidence interval risk estimate
- **Risk/Reward Ratio**: Expected return vs. potential loss
- **Volatility (ATR)**: Average True Range volatility measure

### 📊 Market Context
- **Momentum Score**: Directional strength indicator
- **Trend Strength**: Percentage of trend conviction
- **Volume Profile**: High/Normal/Low relative to average
- **Market Regime**: Trending/Volatile/Ranging classification

### 🤖 Model Predictions
- **Method**: Ensemble model or specific algorithm used
- **Confidence/Uncertainty**: Model prediction reliability
- **Prediction Strength**: Signal strength from the model
- **Model Agreement**: Consensus across ensemble models

### 📈 Technical Analysis
- **RSI**: Relative Strength Index
- **MACD**: Moving Average Convergence Divergence
- **Bollinger Bands**: Upper/Lower bands and position
- **Moving Averages**: SMA and EMA values
- **Volume Analysis**: Current vs. average volume
- **ATR**: Average True Range for volatility

## Template Structure

### HTML Layout
```html
<!DOCTYPE html>
<html lang="en">
<head>
    <!-- Responsive meta tags and styling -->
</head>
<body>
    <div class="container">
        <div class="header">🚨 Trading Signal Alert</div>
        <div class="content">
            <!-- Signal Card -->
            <!-- Position Sizing Section -->
            <!-- Risk Assessment Section -->
            <!-- Market Context Section -->
            <!-- Model Predictions Section -->
            <!-- Technical Analysis Section -->
        </div>
        <div class="footer"><!-- Disclaimers and metadata --></div>
    </div>
</body>
</html>
```

### CSS Features
- **Responsive Design**: Mobile-first approach with breakpoints
- **Color Coding**: Green (LONG), Red (SHORT), Yellow (FLAT)
- **Visual Indicators**: Progress bars, risk level badges
- **Grid Layout**: Flexible metric display
- **Professional Styling**: Clean, modern appearance

## Data Requirements

### Required Fields
```python
{
    'symbol': str,                    # Trading symbol (e.g., 'BTC-USD')
    'signal_type': str,               # 'LONG', 'SHORT', or 'FLAT'
    'confidence': float,              # 0.0 to 1.0
    'price': float,                   # Current market price
    'position_size_fraction': float,  # 0.0 to 1.0 (portfolio percentage)
    'timestamp': datetime,            # Signal generation time
}
```

### Optional Enhanced Fields
```python
{
    'kelly_fraction': float,          # Kelly criterion base fraction
    'alert_threshold': float,         # Minimum confidence for alerts
    'correlation_id': str,            # Unique alert identifier
    'model_output': dict,             # Model predictions and metadata
    'technical_indicators': dict,     # Technical analysis data
    'features': dict,                 # Raw feature data for calculations
}
```

### Risk Assessment Data
Automatically calculated by `EmailService._prepare_risk_assessment()`:
```python
{
    'stop_loss': float,               # Calculated stop loss price
    'take_profit': float,             # Calculated take profit price
    'risk_reward_ratio': float,       # Reward/Risk ratio
    'volatility': float,              # Volatility percentage
    'var': float,                     # Value at Risk estimate
}
```

### Market Context Data
Automatically calculated by `EmailService._prepare_market_context()`:
```python
{
    'momentum': float,                # Momentum score (-1 to 1)
    'trend_strength': float,          # Trend strength (0 to 1)
    'volume_profile': str,            # 'high', 'normal', 'low'
    'market_regime': str,             # 'trending', 'volatile', 'ranging'
}
```

## Integration

### EmailService Integration
The template integrates with `EmailService.send_trading_signal_alert()`:

```python
# Enhanced template data preparation
template_data = {
    # Basic signal data
    'symbol': signal_data.get('symbol'),
    'signal_type': signal_data.get('signal_type'),
    'confidence': signal_data.get('confidence'),
    # ... other basic fields
    
    # Enhanced data
    'risk_assessment': self._prepare_risk_assessment(signal_data),
    'market_context': self._prepare_market_context(signal_data),
}

# Template rendering
template = self.jinja_env.get_template('signal_alert.html')
html_content = template.render(**template_data)
```

### SignalProcessor Integration
The `SignalProcessor._prepare_signal_details()` method provides the required data:

```python
details = {
    'symbol': signal.symbol,
    'signal_type': signal.signal_type,
    'confidence': signal.confidence,
    'price': features['close'],  # Current price
    'position_size_fraction': signal.position_size_fraction,
    'model_output': signal.model_output,
    'features': features,
    'correlation_id': f"signal_{signal.symbol}_{signal.bar_end_time_utc}",
    # ... additional fields
}
```

## Testing

### Test Script
Use `test_enhanced_signal_template.py` to verify template functionality:

```bash
cd trading-bot-v2
python test_enhanced_signal_template.py
```

### Expected Output
- ✅ Template renders without errors
- ✅ All required sections are present
- ✅ Risk assessment data is calculated
- ✅ Market context data is generated
- ✅ HTML file is saved for inspection

### Manual Testing
1. Review generated HTML file in browser
2. Test mobile responsiveness
3. Verify all data fields display correctly
4. Check color coding and visual indicators

## Mobile Responsiveness

### Breakpoints
- **Desktop**: > 600px - Full grid layout
- **Mobile**: ≤ 600px - Single column layout

### Mobile Optimizations
- Reduced padding and margins
- Single-column metric grids
- Larger touch targets
- Readable font sizes

## Customization

### Color Scheme
```css
/* Signal type colors */
.signal-long { color: #28a745; }    /* Green */
.signal-short { color: #dc3545; }   /* Red */
.signal-flat { color: #ffc107; }    /* Yellow */

/* Risk level colors */
.risk-low { background-color: #d4edda; }     /* Light green */
.risk-medium { background-color: #fff3cd; }  /* Light yellow */
.risk-high { background-color: #f8d7da; }    /* Light red */
```

### Section Styling
```css
/* Section backgrounds */
.position-sizing { background: linear-gradient(135deg, #e3f2fd 0%, #f3e5f5 100%); }
.risk-assessment { background: linear-gradient(135deg, #fff3e0 0%, #fce4ec 100%); }
.market-context { background: linear-gradient(135deg, #e8f5e8 0%, #f1f8e9 100%); }
```

## Best Practices

### Data Validation
- Always check for required fields before rendering
- Provide fallback values for optional data
- Handle missing or invalid data gracefully

### Performance
- Cache template compilation
- Minimize data processing in template
- Use efficient Jinja2 filters

### Security
- Sanitize all user inputs
- Validate numeric ranges
- Escape HTML content properly

## Troubleshooting

### Common Issues
1. **Template Not Found**: Ensure `signal_alert.html` exists in `alerts/templates/`
2. **Missing Data**: Check `_prepare_signal_details()` output
3. **Rendering Errors**: Validate Jinja2 syntax and data types
4. **Styling Issues**: Verify CSS classes and responsive breakpoints

### Debug Mode
Enable debug logging in EmailService:
```python
import logging
logging.getLogger('alerts.email_service').setLevel(logging.DEBUG)
```

## Future Enhancements

### Planned Features
- Interactive charts and visualizations
- Historical performance comparison
- Real-time price updates
- Advanced risk metrics (Sharpe ratio, Sortino ratio)
- Portfolio impact analysis

### Integration Opportunities
- WebSocket real-time updates
- Mobile app notifications
- Slack/Discord integration
- Dashboard API endpoints

## Compliance

### Task 2.2 Requirements ✅
- ✅ Signal type (LONG/SHORT/FLAT) with appropriate styling
- ✅ Confidence level with visual indicators
- ✅ Model predictions and technical analysis
- ✅ Technical indicators and market context
- ✅ Risk assessment and position sizing information
- ✅ Professional, mobile-responsive design
- ✅ Clear, actionable information for traders
- ✅ Proper Jinja2 template syntax
- ✅ Integration with existing EmailService

The enhanced signal alert template successfully implements all requirements specified in the ALERT_SYSTEM_IMPLEMENTATION_PLAN.md for Task 2.2.
