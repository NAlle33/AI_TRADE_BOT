"""
Environment-specific configuration manager for different deployment environments.
Handles configuration loading, validation, and environment-specific overrides.
"""
import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

@dataclass
class EnvironmentConfig:
    """Environment-specific configuration container."""
    name: str
    config: Dict[str, Any]
    is_production: bool
    is_development: bool
    is_staging: bool

class EnvironmentManager:
    """
    Manages environment-specific configurations with proper inheritance and validation.
    """
    
    def __init__(self, config_dir: Path = None):
        self.config_dir = config_dir or Path(__file__).parent
        self.environment = os.getenv("ENVIRONMENT", "development").lower()
        self.base_config = {}
        self.env_config = {}
        self.merged_config = {}
        
        # Load configurations
        self._load_configurations()
    
    def _load_configurations(self):
        """Load base and environment-specific configurations."""
        try:
            # Load base configuration
            base_config_file = self.config_dir / "paper_trading_config.yaml"
            if base_config_file.exists():
                with open(base_config_file, 'r') as f:
                    self.base_config = yaml.safe_load(f) or {}
            
            # Load environment-specific configuration
            env_config_file = self.config_dir / f"{self.environment}_config.yaml"
            if env_config_file.exists():
                with open(env_config_file, 'r') as f:
                    self.env_config = yaml.safe_load(f) or {}
            
            # Load production template if in production and no specific config exists
            if self.environment == "production" and not env_config_file.exists():
                prod_template = self.config_dir / "production_config_template.yaml"
                if prod_template.exists():
                    with open(prod_template, 'r') as f:
                        template_config = yaml.safe_load(f) or {}
                        self.env_config = template_config
                        logger.warning("Using production template config. Create production_config.yaml for customization.")
            
            # Merge configurations
            self.merged_config = self._merge_configs(self.base_config, self.env_config)
            
            # Apply environment variable substitutions
            self.merged_config = self._substitute_env_vars(self.merged_config)
            
            logger.info(f"Configuration loaded for environment: {self.environment}")
            
        except Exception as e:
            logger.error(f"Failed to load configuration: {e}")
            raise
    
    def _merge_configs(self, base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively merge configuration dictionaries."""
        result = base.copy()
        
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._merge_configs(result[key], value)
            else:
                result[key] = value
        
        return result
    
    def _substitute_env_vars(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Substitute environment variables in configuration values."""
        def substitute_value(value):
            if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
                env_var = value[2:-1]
                default_value = ""
                
                # Handle default values: ${VAR:default}
                if ":" in env_var:
                    env_var, default_value = env_var.split(":", 1)
                
                return os.getenv(env_var, default_value)
            elif isinstance(value, dict):
                return {k: substitute_value(v) for k, v in value.items()}
            elif isinstance(value, list):
                return [substitute_value(item) for item in value]
            else:
                return value
        
        return substitute_value(config)
    
    def get_config(self) -> EnvironmentConfig:
        """Get the complete environment configuration."""
        return EnvironmentConfig(
            name=self.environment,
            config=self.merged_config,
            is_production=self.environment == "production",
            is_development=self.environment == "development",
            is_staging=self.environment == "staging"
        )
    
    def get_section(self, section: str, default: Dict[str, Any] = None) -> Dict[str, Any]:
        """Get a specific configuration section."""
        return self.merged_config.get(section, default or {})
    
    def get_value(self, key_path: str, default: Any = None) -> Any:
        """
        Get a configuration value using dot notation.
        
        Example: get_value("database.connection_pool_size", 10)
        """
        keys = key_path.split(".")
        value = self.merged_config
        
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        
        return value
    
    def validate_configuration(self) -> Dict[str, Any]:
        """Validate the current configuration and return validation results."""
        issues = []
        warnings = []
        
        # Environment-specific validations
        if self.environment == "production":
            issues.extend(self._validate_production_config())
        elif self.environment == "staging":
            warnings.extend(self._validate_staging_config())
        
        # General validations
        issues.extend(self._validate_general_config())
        
        return {
            "environment": self.environment,
            "status": "valid" if not issues else "invalid",
            "issues": issues,
            "warnings": warnings,
            "config_files_loaded": self._get_loaded_files()
        }
    
    def _validate_production_config(self) -> list:
        """Validate production-specific configuration requirements."""
        issues = []
        
        # Security validations
        security_config = self.get_section("security", {})
        if not security_config.get("enable_auth", False):
            issues.append("Authentication must be enabled in production")
        
        api_key = security_config.get("api_key", "")
        if not api_key or api_key == "development-key":
            issues.append("Production API key not configured")
        
        if len(api_key) < 32:
            issues.append("API key must be at least 32 characters long")
        
        # SSL/TLS validation
        dashboard_config = self.get_section("dashboard", {})
        if not dashboard_config.get("enable_ssl", False):
            issues.append("SSL must be enabled in production")
        
        # Database validation
        db_config = self.get_section("database", {})
        if not db_config.get("backup_enabled", False):
            issues.append("Database backups must be enabled in production")
        
        # Monitoring validation
        monitoring_config = self.get_section("monitoring", {})
        if not monitoring_config.get("enable_metrics", False):
            issues.append("Metrics collection must be enabled in production")
        
        return issues
    
    def _validate_staging_config(self) -> list:
        """Validate staging-specific configuration."""
        warnings = []
        
        # Check if using production-like settings
        security_config = self.get_section("security", {})
        if not security_config.get("enable_auth", False):
            warnings.append("Consider enabling authentication in staging")
        
        return warnings
    
    def _validate_general_config(self) -> list:
        """Validate general configuration requirements."""
        issues = []
        
        # Required sections
        required_sections = ["database", "trading", "data"]
        for section in required_sections:
            if section not in self.merged_config:
                issues.append(f"Required configuration section missing: {section}")
        
        # Database path validation
        db_path = self.get_value("database.path")
        if db_path:
            db_dir = Path(db_path).parent
            if not db_dir.exists():
                try:
                    db_dir.mkdir(parents=True, exist_ok=True)
                except Exception as e:
                    issues.append(f"Cannot create database directory: {e}")
        
        # Trading configuration validation
        initial_capital = self.get_value("trading.initial_capital", 0)
        if initial_capital <= 0:
            issues.append("Initial capital must be greater than 0")
        
        kelly_fraction = self.get_value("trading.risk.kelly_fraction", 0)
        if not 0 < kelly_fraction <= 1:
            issues.append("Kelly fraction must be between 0 and 1")
        
        return issues
    
    def _get_loaded_files(self) -> list:
        """Get list of configuration files that were loaded."""
        loaded_files = []
        
        base_file = self.config_dir / "paper_trading_config.yaml"
        if base_file.exists():
            loaded_files.append(str(base_file))
        
        env_file = self.config_dir / f"{self.environment}_config.yaml"
        if env_file.exists():
            loaded_files.append(str(env_file))
        
        return loaded_files
    
    def create_environment_config(self, environment: str, base_config: Dict[str, Any] = None):
        """Create a new environment-specific configuration file."""
        if base_config is None:
            base_config = self.base_config.copy()
        
        # Apply environment-specific defaults
        if environment == "production":
            base_config = self._apply_production_defaults(base_config)
        elif environment == "staging":
            base_config = self._apply_staging_defaults(base_config)
        elif environment == "development":
            base_config = self._apply_development_defaults(base_config)
        
        # Write configuration file
        config_file = self.config_dir / f"{environment}_config.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(base_config, f, default_flow_style=False, indent=2)
        
        logger.info(f"Created configuration file: {config_file}")
        return config_file
    
    def _apply_production_defaults(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Apply production-specific defaults."""
        config.setdefault("environment", "production")
        config.setdefault("security", {}).update({
            "enable_auth": True,
            "api_key": "${DASHBOARD_API_KEY}",
            "jwt_secret": "${JWT_SECRET}",
            "allowed_origins": ["${ALLOWED_ORIGINS}"],
            "trusted_hosts": ["${TRUSTED_HOSTS}"]
        })
        config.setdefault("monitoring", {}).update({
            "log_level": "INFO",
            "enable_metrics": True,
            "enable_audit_logging": True
        })
        config.setdefault("database", {}).update({
            "backup_enabled": True,
            "connection_pool_size": 20
        })
        return config
    
    def _apply_staging_defaults(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Apply staging-specific defaults."""
        config.setdefault("environment", "staging")
        config.setdefault("security", {}).update({
            "enable_auth": True,
            "allowed_origins": ["https://staging-dashboard.com"]
        })
        config.setdefault("monitoring", {}).update({
            "log_level": "DEBUG",
            "enable_metrics": True
        })
        return config
    
    def _apply_development_defaults(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Apply development-specific defaults."""
        config.setdefault("environment", "development")
        config.setdefault("security", {}).update({
            "enable_auth": False,
            "allowed_origins": ["*"]
        })
        config.setdefault("monitoring", {}).update({
            "log_level": "DEBUG",
            "enable_metrics": False
        })
        return config

# Global environment manager instance
_env_manager: Optional[EnvironmentManager] = None

def get_environment_manager() -> EnvironmentManager:
    """Get or create the global environment manager."""
    global _env_manager
    
    if _env_manager is None:
        _env_manager = EnvironmentManager()
    
    return _env_manager

def get_config() -> EnvironmentConfig:
    """Get the current environment configuration."""
    return get_environment_manager().get_config()

def validate_config() -> Dict[str, Any]:
    """Validate the current configuration."""
    return get_environment_manager().validate_configuration()
