# Alert System Implementation Plan

## Overview

This document provides a comprehensive implementation plan for an alert system that will monitor the AI cryptocurrency trading bot and send notifications for trading signals, performance summaries, and system failures.

## System Analysis

Based on the existing codebase structure:

### Current Components Available
- **Health Monitoring**: `utils/health/checks.py` - Comprehensive health checks for system monitoring
- **Logging System**: `utils/logging/trade_logger.py` - JSON-based logging with correlation IDs
- **Signal Processing**: `trading/signal_processor.py` - Generates trading signals with confidence scores
- **Performance Tracking**: `trading/paper_accounting.py` - Comprehensive P&L and risk metrics
- **Database**: SQLite schema with signals, positions, performance_metrics tables
- **Configuration**: YAML-based config system in `config/` directory
- **Scheduler**: `scheduler/trading_scheduler.py` - Async bar-close driven execution

### Integration Points
1. **Signal Alerts**: Hook into `SignalProcessor` when new signals are generated
2. **Performance Alerts**: Integrate with `PortfolioMetrics` for daily summaries
3. **Error Alerts**: Extend `HealthChecker` for system failure notifications
4. **Configuration**: Extend existing YAML config system for alert settings

## Implementation Plan

### Phase 1: Core Alert Infrastructure

#### Task 1.1: Create Alert Configuration System
**File**: `trading-bot-v2/config/alert_config.yaml`
```yaml
alerts:
  enabled: true
  
  # Email configuration
  email:
    enabled: true
    smtp_server: "smtp.gmail.com"
    smtp_port: 587
    sender_email: "${ALERT_EMAIL_SENDER}"
    sender_password: "${ALERT_EMAIL_PASSWORD}"
    recipients:
      - "${ALERT_EMAIL_RECIPIENT}"
  
  # SMS configuration (Twilio)
  sms:
    enabled: false
    account_sid: "${TWILIO_ACCOUNT_SID}"
    auth_token: "${TWILIO_AUTH_TOKEN}"
    from_number: "${TWILIO_FROM_NUMBER}"
    to_numbers:
      - "${ALERT_SMS_RECIPIENT}"
  
  # Alert types and thresholds
  signal_alerts:
    enabled: true
    confidence_threshold: 0.7
    include_model_output: true
  
  performance_alerts:
    enabled: true
    daily_summary_time: "23:59"  # UTC
    weekly_summary_day: "sunday"
    loss_threshold: -0.02  # Alert if daily loss > 2%
    gain_threshold: 0.05   # Alert if daily gain > 5%
  
  error_alerts:
    enabled: true
    health_check_interval: 300  # 5 minutes
    critical_immediate: true
    warning_threshold: 3  # Alert after 3 consecutive warnings
```

#### Task 1.2: Create Alert Manager Core
**File**: `trading-bot-v2/alerts/alert_manager.py`

```python
"""
Core alert management system for trading bot notifications.
Supports email and SMS alerts for trading signals, performance, and errors.
"""
from __future__ import annotations
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import asyncio
import smtplib
from email.mime.text import MimeText
from email.mime.multipart import MimeMultipart

class AlertType(Enum):
    SIGNAL = "signal"
    PERFORMANCE = "performance" 
    ERROR = "error"
    SYSTEM = "system"

class AlertPriority(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

@dataclass
class Alert:
    alert_type: AlertType
    priority: AlertPriority
    title: str
    message: str
    details: Dict[str, Any]
    timestamp: datetime
    correlation_id: Optional[str] = None

class AlertManager:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.email_enabled = config.get('email', {}).get('enabled', False)
        self.sms_enabled = config.get('sms', {}).get('enabled', False)
        
    async def send_alert(self, alert: Alert) -> bool:
        """Send alert via configured channels."""
        # Implementation details...
        
    async def send_email(self, alert: Alert) -> bool:
        """Send email notification."""
        # Email implementation...
        
    async def send_sms(self, alert: Alert) -> bool:
        """Send SMS notification."""
        # SMS implementation...
```

#### Task 1.3: Create Email Notification Service
**File**: `trading-bot-v2/alerts/email_service.py`

```python
"""
Email notification service using SMTP.
Handles HTML formatting, templates, and delivery.
"""
import smtplib
from email.mime.text import MimeText
from email.mime.multipart import MimeMultipart
from typing import Dict, List, Any
import jinja2

class EmailService:
    def __init__(self, smtp_config: Dict[str, Any]):
        # Email service implementation
        
    def send_trading_signal_alert(self, signal_data: Dict[str, Any]) -> bool:
        # Signal-specific email formatting
        
    def send_performance_summary(self, metrics: Dict[str, Any]) -> bool:
        # Performance summary email
        
    def send_error_alert(self, error_data: Dict[str, Any]) -> bool:
        # Error alert email
```

#### Task 1.4: Create SMS Notification Service
**File**: `trading-bot-v2/alerts/sms_service.py`

```python
"""
SMS notification service using Twilio API.
Handles message formatting and delivery.
"""
from twilio.rest import Client
from typing import Dict, List, Any

class SMSService:
    def __init__(self, twilio_config: Dict[str, Any]):
        # SMS service implementation
        
    def send_critical_alert(self, message: str) -> bool:
        # Critical alert SMS
        
    def send_signal_alert(self, signal_data: Dict[str, Any]) -> bool:
        # Signal alert SMS
```

### Phase 2: Signal Alert Integration

#### Task 2.1: Integrate Signal Alerts into Signal Processor
**File**: `trading-bot-v2/trading/signal_processor.py` (modification)

Add signal alert capability:
```python
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority

class SignalProcessor:
    def __init__(self, ..., alert_manager: Optional[AlertManager] = None):
        # ... existing init ...
        self.alert_manager = alert_manager
        
    def generate_signal(self, features: np.ndarray, symbol: str, bar_end_time_utc: str) -> Signal:
        # ... existing signal generation ...
        
        # Send alert for high-confidence signals
        if signal and self.alert_manager and signal.confidence >= self.config['confidence_threshold']:
            alert = Alert(
                alert_type=AlertType.SIGNAL,
                priority=self._get_signal_priority(signal.confidence),
                title=f"New {signal.signal_type} Signal: {symbol}",
                message=self._format_signal_message(signal),
                details=signal.model_output or {},
                timestamp=datetime.now(timezone.utc)
            )
            asyncio.create_task(self.alert_manager.send_alert(alert))
```

#### Task 2.2: Create Signal Alert Templates
**File**: `trading-bot-v2/alerts/templates/signal_alert.html`

HTML email template for signal alerts with:
- Signal type (LONG/SHORT/FLAT)
- Confidence level
- Model predictions
- Technical indicators
- Risk assessment

### Phase 3: Performance Alert System

#### Task 3.1: Extend Portfolio Accounting for Alert Triggers
**File**: `trading-bot-v2/trading/paper_accounting.py` (modification)

Add alert trigger detection:
```python
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority

class PortfolioAccountant:
    def __init__(self, ..., alert_manager: Optional[AlertManager] = None):
        # ... existing init ...
        self.alert_manager = alert_manager
        self.last_alert_date = None
        
    def update_portfolio_metrics(self, current_prices: Dict[str, float]) -> PortfolioMetrics:
        # ... existing metrics calculation ...
        
        # Check for alert triggers
        self._check_performance_alerts(metrics)
        
        return metrics
        
    def _check_performance_alerts(self, metrics: PortfolioMetrics):
        # Daily loss/gain threshold alerts
        # Drawdown alerts
        # Risk metric alerts
```

#### Task 3.2: Create Daily Performance Summary Scheduler
**File**: `trading-bot-v2/alerts/performance_scheduler.py`

```python
"""
Scheduled performance summary generation and distribution.
Runs daily and weekly performance reports.
"""
import asyncio
from datetime import datetime, time
from typing import Dict, Any

class PerformanceScheduler:
    def __init__(self, alert_manager: AlertManager, accounting: PortfolioAccountant):
        # Scheduler implementation
        
    async def start_scheduler(self):
        # Run daily/weekly summary tasks
        
    async def send_daily_summary(self):
        # Generate and send daily performance summary
        
    async def send_weekly_summary(self):
        # Generate and send weekly performance summary
```

#### Task 3.3: Create Performance Summary Templates
**Files**: 
- `trading-bot-v2/alerts/templates/daily_summary.html`
- `trading-bot-v2/alerts/templates/weekly_summary.html`

Templates including:
- P&L breakdown
- Risk metrics (Sharpe, Sortino, VaR)
- Best/worst performing positions
- Trade statistics
- Charts and visualizations

### Phase 4: Error Alert System

#### Task 4.1: Extend Health Checker for Alert Integration
**File**: `trading-bot-v2/utils/health/checks.py` (modification)

Add alert capabilities:
```python
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority

class HealthChecker:
    def __init__(self, ..., alert_manager: Optional[AlertManager] = None):
        # ... existing init ...
        self.alert_manager = alert_manager
        self.warning_counts = defaultdict(int)
        
    def check_all(self) -> Dict[str, HealthCheckResult]:
        # ... existing checks ...
        
        # Process alerts based on results
        self._process_health_alerts(results)
        
        return results
        
    def _process_health_alerts(self, results: Dict[str, HealthCheckResult]):
        # Send critical alerts immediately
        # Track warning counts
        # Send alerts based on thresholds
```

#### Task 4.2: Create System Error Alert Monitor
**File**: `trading-bot-v2/alerts/error_monitor.py`

```python
"""
Monitors system logs and exceptions for alert-worthy events.
Integrates with the logging system to catch and escalate errors.
"""
import logging
from typing import Dict, Any

class ErrorMonitor:
    def __init__(self, alert_manager: AlertManager):
        # Error monitoring implementation
        
    def setup_log_handler(self):
        # Custom log handler to capture errors
        
    def process_exception(self, exc_info: Any):
        # Process and potentially alert on exceptions
```

#### Task 4.3: Create Error Alert Templates
**File**: `trading-bot-v2/alerts/templates/error_alert.html`

Template for system error alerts with:
- Error type and severity
- Stack trace (if applicable)
- System status snapshot
- Recommended actions

### Phase 5: Integration and Testing

#### Task 5.1: Update Main Bot Integration
**Files**: 
- `trading-bot-v2/paper_trading_bot_async.py` (modification)
- `trading-bot-v2/scheduler/trading_scheduler.py` (modification)

Integrate alert manager into main bot:
```python
from alerts.alert_manager import AlertManager
from alerts.performance_scheduler import PerformanceScheduler

async def main():
    # ... existing setup ...
    
    # Initialize alert system
    alert_config = load_config('config/alert_config.yaml')
    alert_manager = AlertManager(alert_config['alerts'])
    
    # Pass alert manager to components
    signal_processor = SignalProcessor(..., alert_manager=alert_manager)
    accountant = PortfolioAccountant(..., alert_manager=alert_manager)
    health_checker = HealthChecker(..., alert_manager=alert_manager)
    
    # Start performance scheduler
    perf_scheduler = PerformanceScheduler(alert_manager, accountant)
    await perf_scheduler.start_scheduler()
```

#### Task 5.2: Environment Variable Setup
**File**: `.env.template`

Add required environment variables:
```bash
# Alert System Configuration
ALERT_EMAIL_SENDER=your-email@gmail.com
ALERT_EMAIL_PASSWORD=your-app-password
ALERT_EMAIL_RECIPIENT=alerts@yourcompany.com

# SMS Alerts (optional)
TWILIO_ACCOUNT_SID=your-twilio-sid
TWILIO_AUTH_TOKEN=your-twilio-token
TWILIO_FROM_NUMBER=+1234567890
ALERT_SMS_RECIPIENT=+1234567890
```

#### Task 5.3: Create Alert System Tests
**File**: `trading-bot-v2/tests/test_alert_system.py`

Comprehensive tests for:
- Alert manager functionality
- Email/SMS delivery
- Signal alert integration
- Performance alert triggers
- Error alert escalation

#### Task 5.4: Update Configuration Templates
**Files**:
- `trading-bot-v2/config/paper_trading_config.yaml` (modification)
- `trading-bot-v2/config/production_config.yaml` (modification)

Add alert configuration sections to existing configs.

#### Task 5.5: Create Alert System Documentation
**File**: `trading-bot-v2/docs/alert_system.md`

Documentation covering:
- Configuration options
- Alert types and triggers
- Customization guide
- Troubleshooting
- Best practices

### Phase 6: Advanced Features and Optimization

#### Task 6.1: Create Alert Dashboard API
**File**: `trading-bot-v2/alerts/alert_api.py`

REST API for:
- Alert history
- Configuration management
- Manual alert testing
- Statistics and metrics

#### Task 6.2: Implement Alert Batching and Rate Limiting
**File**: `trading-bot-v2/alerts/rate_limiter.py`

Features:
- Prevent alert spam
- Batch similar alerts
- Intelligent frequency management
- Priority-based queuing

#### Task 6.3: Add Alert Analytics and Metrics
**File**: `trading-bot-v2/alerts/analytics.py`

Track:
- Alert frequency and patterns
- Response effectiveness
- System performance impact
- User engagement metrics

## Implementation Timeline

### Week 1: Core Infrastructure (Phase 1)
- Tasks 1.1-1.4: Alert configuration, manager, email/SMS services

### Week 2: Signal Integration (Phase 2)
- Tasks 2.1-2.2: Signal processor integration and templates

### Week 3: Performance Alerts (Phase 3)
- Tasks 3.1-3.3: Portfolio accounting integration and scheduling

### Week 4: Error Monitoring (Phase 4)
- Tasks 4.1-4.3: Health checker integration and error monitoring

### Week 5: Integration and Testing (Phase 5)
- Tasks 5.1-5.5: Full system integration and testing

### Week 6: Advanced Features (Phase 6)
- Tasks 6.1-6.3: Dashboard, rate limiting, analytics

## Technical Requirements

### Dependencies to Add
```bash
# Email
jinja2>=3.1.0       # Template engine
premailer>=3.10.0   # Inline CSS for emails

# SMS (optional)
twilio>=8.0.0       # SMS service

# Scheduling
apscheduler>=3.10.0 # Advanced scheduling

# Analytics (optional)
plotly>=5.15.0      # Chart generation
```

### Security Considerations

1. **Credential Management**: Store sensitive credentials in environment variables
2. **Rate Limiting**: Prevent alert spam and API abuse
3. **Template Security**: Sanitize all user inputs in templates
4. **Network Security**: Use TLS for all external communications
5. **Log Security**: Ensure alert logs don't expose sensitive data

### Performance Considerations

1. **Async Processing**: Use asyncio for non-blocking alert sending
2. **Queue Management**: Implement alert queues to handle high volumes
3. **Caching**: Cache templates and configuration for efficiency
4. **Database Impact**: Minimize database queries for alert data
5. **Memory Management**: Properly manage resources in long-running processes

## Configuration Examples

### Production Alert Configuration
```yaml
alerts:
  enabled: true
  
  email:
    enabled: true
    recipients:
      - "trading-alerts@company.com"
      - "risk-management@company.com"
  
  signal_alerts:
    enabled: true
    confidence_threshold: 0.8  # Higher threshold for production
  
  performance_alerts:
    enabled: true
    loss_threshold: -0.01  # 1% loss threshold
    
  error_alerts:
    enabled: true
    critical_immediate: true
```

### Development Alert Configuration
```yaml
alerts:
  enabled: true
  
  email:
    enabled: true
    recipients:
      - "developer@company.com"
  
  signal_alerts:
    enabled: false  # Disable in development
    
  performance_alerts:
    enabled: true
    daily_summary_time: "12:00"  # Noon for dev testing
    
  error_alerts:
    enabled: true
    warning_threshold: 1  # Lower threshold for dev
```

## Success Metrics

1. **Alert Delivery Rate**: >99.5% successful delivery
2. **Response Time**: <30 seconds for critical alerts
3. **False Positive Rate**: <5% for signal alerts
4. **System Performance Impact**: <2% overhead
5. **User Satisfaction**: Measured through feedback and engagement

## Risk Assessment and Mitigation

### Risks
1. **Alert Fatigue**: Too many alerts reduce effectiveness
2. **System Overhead**: Alerts impacting trading performance
3. **Security Vulnerabilities**: Exposed credentials or data
4. **Service Dependencies**: Email/SMS service outages

### Mitigation Strategies
1. **Smart Filtering**: Implement intelligent alert filtering
2. **Performance Monitoring**: Continuous monitoring of system impact
3. **Security Best Practices**: Regular security audits and updates
4. **Fallback Mechanisms**: Multiple alert channels and retry logic

## Conclusion

This implementation plan provides a comprehensive approach to building a robust alert system for the AI trading bot. The phased approach ensures steady progress while maintaining system stability. The modular design allows for easy customization and future enhancements.

The alert system will significantly improve operational visibility, risk management, and overall system reliability by providing timely notifications for critical events, performance metrics, and system health status.