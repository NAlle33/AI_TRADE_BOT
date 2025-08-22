"""
Alert system for trading bot notifications.
Supports email and SMS alerts for trading signals, performance, and errors.
Includes advanced features: dashboard API, rate limiting, batching, and analytics.
"""

from .email_service import EmailService
from .sms_service import SMSService
from .alert_manager import AlertManager, Alert, AlertType, AlertPriority
from .config_loader import load_alert_config, validate_alert_config, get_default_alert_config
from .performance_scheduler import PerformanceScheduler, PerformanceSummaryData

# Phase 6: Advanced Features
from .alert_api import AlertDashboardAPI, ManualAlertRequest, AlertHistoryResponse
from .rate_limiter import (
    AlertRateLimiter, AlertBatcher, PriorityAlertQueue, AdvancedAlertManager,
    RateLimitConfig, BatchConfig, RateLimitStrategy
)
from .analytics import AlertAnalytics, AlertMetrics, PerformanceMetrics, EffectivenessMetrics

__all__ = [
    # Core components
    'EmailService',
    'SMSService',
    'AlertManager',
    'Alert',
    'AlertType',
    'AlertPriority',
    'PerformanceScheduler',
    'PerformanceSummaryData',
    'load_alert_config',
    'validate_alert_config',
    'get_default_alert_config',

    # Phase 6: Advanced Features
    'AlertDashboardAPI',
    'ManualAlertRequest',
    'AlertHistoryResponse',
    'AlertRateLimiter',
    'AlertBatcher',
    'PriorityAlertQueue',
    'AdvancedAlertManager',
    'RateLimitConfig',
    'BatchConfig',
    'RateLimitStrategy',
    'AlertAnalytics',
    'AlertMetrics',
    'PerformanceMetrics',
    'EffectivenessMetrics'
]
