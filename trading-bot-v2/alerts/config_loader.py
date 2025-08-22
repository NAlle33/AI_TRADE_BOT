"""
Configuration loader for the alert system.
Handles loading and processing of alert configuration with environment variable substitution.
"""

import os
import yaml
import logging
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


def load_alert_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Load alert configuration from YAML file with environment variable substitution.
    
    Args:
        config_path: Optional path to config file. If None, uses default location.
        
    Returns:
        Dict containing alert configuration
        
    Raises:
        FileNotFoundError: If config file doesn't exist
        yaml.YAMLError: If config file is invalid YAML
    """
    if config_path is None:
        # Default to config/alert_config.yaml relative to this file
        config_path = Path(__file__).parent.parent / 'config' / 'alert_config.yaml'
    else:
        config_path = Path(config_path)
    
    if not config_path.exists():
        raise FileNotFoundError(f"Alert config file not found: {config_path}")
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        # Process environment variable substitution
        processed_config = _substitute_env_vars(config)
        
        logger.info(f"Alert configuration loaded from {config_path}")
        return processed_config
        
    except yaml.YAMLError as e:
        logger.error(f"Invalid YAML in config file {config_path}: {e}")
        raise
    except Exception as e:
        logger.error(f"Error loading alert config from {config_path}: {e}")
        raise


def _substitute_env_vars(obj: Any) -> Any:
    """
    Recursively substitute environment variables in configuration.
    
    Environment variables should be in format: ${VAR_NAME}
    
    Args:
        obj: Configuration object (dict, list, or primitive)
        
    Returns:
        Configuration object with environment variables substituted
    """
    if isinstance(obj, dict):
        return {key: _substitute_env_vars(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [_substitute_env_vars(item) for item in obj]
    elif isinstance(obj, str) and obj.startswith('${') and obj.endswith('}'):
        # Extract environment variable name
        env_var = obj[2:-1]
        env_value = os.getenv(env_var)
        
        if env_value is None:
            logger.warning(f"Environment variable {env_var} not set, using placeholder")
            return obj  # Return original placeholder if env var not set
        
        return env_value
    else:
        return obj


def validate_alert_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate alert configuration and return validation results.
    
    Args:
        config: Alert configuration dictionary
        
    Returns:
        Dict containing validation results with 'valid' boolean and 'errors' list
    """
    errors = []
    warnings = []
    
    # Check if alerts are enabled
    alerts_config = config.get('alerts', {})
    if not alerts_config.get('enabled', False):
        warnings.append("Alerts are disabled in configuration")
    
    # Validate email configuration
    email_config = alerts_config.get('email', {})
    if email_config.get('enabled', False):
        required_email_fields = ['sender_email', 'sender_password', 'recipients']
        for field in required_email_fields:
            value = email_config.get(field)
            if not value:
                errors.append(f"Email configuration missing required field: {field}")
            elif isinstance(value, str) and value.startswith('${'):
                warnings.append(f"Email field {field} contains unresolved environment variable: {value}")
        
        # Check recipients list
        recipients = email_config.get('recipients', [])
        if not recipients:
            errors.append("Email configuration requires at least one recipient")
        elif any(r.startswith('${') for r in recipients):
            warnings.append("Some email recipients contain unresolved environment variables")
    
    # Validate SMS configuration (if enabled)
    sms_config = alerts_config.get('sms', {})
    if sms_config.get('enabled', False):
        required_sms_fields = ['account_sid', 'auth_token', 'from_number', 'to_numbers']
        for field in required_sms_fields:
            value = sms_config.get(field)
            if not value:
                errors.append(f"SMS configuration missing required field: {field}")
    
    # Validate alert type configurations
    alert_types = ['signal_alerts', 'performance_alerts', 'error_alerts']
    for alert_type in alert_types:
        type_config = alerts_config.get(alert_type, {})
        if not isinstance(type_config, dict):
            errors.append(f"Invalid configuration for {alert_type}: must be a dictionary")
    
    # Validate rate limiting configuration
    rate_config = alerts_config.get('rate_limiting', {})
    if rate_config.get('enabled', False):
        cooldown_config = rate_config.get('cooldown_minutes', {})
        if cooldown_config:
            for alert_type, minutes in cooldown_config.items():
                if not isinstance(minutes, (int, float)) or minutes < 0:
                    errors.append(f"Invalid cooldown for {alert_type}: must be non-negative number")
    
    return {
        'valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings
    }


def get_default_alert_config() -> Dict[str, Any]:
    """
    Get default alert configuration for fallback scenarios.
    
    Returns:
        Dict containing minimal default alert configuration
    """
    return {
        'alerts': {
            'enabled': False,
            'email': {
                'enabled': False,
                'smtp_server': 'smtp.gmail.com',
                'smtp_port': 587,
                'sender_email': '',
                'sender_password': '',
                'recipients': [],
                'use_tls': True
            },
            'sms': {
                'enabled': False
            },
            'signal_alerts': {
                'enabled': False,
                'confidence_threshold': 0.7
            },
            'performance_alerts': {
                'enabled': False,
                'daily_summary_time': '23:59',
                'loss_threshold': -0.02,
                'gain_threshold': 0.05
            },
            'error_alerts': {
                'enabled': False,
                'critical_immediate': True,
                'warning_threshold': 3
            },
            'rate_limiting': {
                'enabled': True,
                'max_emails_per_hour': 10,
                'max_emails_per_day': 50,
                'cooldown_minutes': {
                    'signal': 5,
                    'performance': 60,
                    'error': 1
                }
            }
        }
    }


def create_sample_config(output_path: str = None) -> str:
    """
    Create a sample alert configuration file.
    
    Args:
        output_path: Optional path for output file. If None, uses default location.
        
    Returns:
        str: Path to created sample config file
    """
    if output_path is None:
        output_path = Path(__file__).parent.parent / 'config' / 'alert_config_sample.yaml'
    else:
        output_path = Path(output_path)
    
    # Ensure directory exists
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    sample_config = {
        'alerts': {
            'enabled': True,
            'email': {
                'enabled': True,
                'smtp_server': 'smtp.gmail.com',
                'smtp_port': 587,
                'sender_email': '${ALERT_EMAIL_SENDER}',
                'sender_password': '${ALERT_EMAIL_PASSWORD}',
                'recipients': ['${ALERT_EMAIL_RECIPIENT}'],
                'use_tls': True
            },
            'sms': {
                'enabled': False,
                'account_sid': '${TWILIO_ACCOUNT_SID}',
                'auth_token': '${TWILIO_AUTH_TOKEN}',
                'from_number': '${TWILIO_FROM_NUMBER}',
                'to_numbers': ['${ALERT_SMS_RECIPIENT}']
            },
            'signal_alerts': {
                'enabled': True,
                'confidence_threshold': 0.7,
                'include_model_output': True,
                'include_technical_indicators': True
            },
            'performance_alerts': {
                'enabled': True,
                'daily_summary_time': '23:59',
                'weekly_summary_day': 'sunday',
                'loss_threshold': -0.02,
                'gain_threshold': 0.05,
                'sharpe_threshold': 1.0,
                'drawdown_threshold': -0.05
            },
            'error_alerts': {
                'enabled': True,
                'health_check_interval': 300,
                'critical_immediate': True,
                'warning_threshold': 3,
                'severity_mapping': {
                    'database_error': 'high',
                    'network_error': 'medium',
                    'model_error': 'high',
                    'execution_error': 'critical',
                    'data_error': 'medium',
                    'system_error': 'high'
                }
            },
            'rate_limiting': {
                'enabled': True,
                'max_emails_per_hour': 10,
                'max_emails_per_day': 50,
                'cooldown_minutes': {
                    'signal': 5,
                    'performance': 60,
                    'error': 1
                }
            },
            'templates': {
                'use_custom_templates': True,
                'template_directory': 'alerts/templates',
                'fallback_to_basic': True
            }
        }
    }
    
    with open(output_path, 'w') as f:
        yaml.dump(sample_config, f, default_flow_style=False, indent=2)
    
    logger.info(f"Sample alert configuration created at {output_path}")
    return str(output_path)
