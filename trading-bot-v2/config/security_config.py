"""
Secure configuration management for production deployment.
Handles environment-specific settings, secrets management, and configuration validation.
"""
import os
import json
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass
from cryptography.fernet import Fernet
import logging

logger = logging.getLogger(__name__)

@dataclass
class SecurityConfig:
    """Security configuration settings."""
    enable_auth: bool = True
    api_key: str = ""
    jwt_secret: str = ""
    encryption_key: str = ""
    allowed_origins: list = None
    trusted_hosts: list = None
    max_websocket_connections: int = 10
    rate_limit_per_minute: int = 30
    
    def __post_init__(self):
        if self.allowed_origins is None:
            self.allowed_origins = ["http://localhost:3000"]
        if self.trusted_hosts is None:
            self.trusted_hosts = ["localhost", "127.0.0.1"]

@dataclass
class DatabaseConfig:
    """Database configuration settings."""
    path: str = "database/paper_trading.db"
    connection_pool_size: int = 10
    connection_timeout: int = 30
    enable_encryption: bool = False
    backup_enabled: bool = True
    backup_interval_hours: int = 24

@dataclass
class MonitoringConfig:
    """Monitoring and logging configuration."""
    log_level: str = "INFO"
    enable_metrics: bool = True
    metrics_port: int = 9090
    health_check_interval: int = 300
    alert_webhook_url: str = ""
    enable_audit_logging: bool = True

class SecureConfigManager:
    """
    Secure configuration manager with environment-based settings and secrets encryption.
    """
    
    def __init__(self, environment: str = None):
        self.environment = environment or os.getenv("ENVIRONMENT", "development")
        self.config_dir = Path(__file__).parent
        self.secrets_file = self.config_dir / f".secrets.{self.environment}.enc"
        self._encryption_key = self._get_or_create_encryption_key()
        self._cipher = Fernet(self._encryption_key)
        
    def _get_or_create_encryption_key(self) -> bytes:
        """Get or create encryption key for secrets."""
        key_file = self.config_dir / ".encryption_key"
        
        if key_file.exists():
            return key_file.read_bytes()
        else:
            # Generate new key
            key = Fernet.generate_key()
            key_file.write_bytes(key)
            key_file.chmod(0o600)  # Restrict permissions
            logger.info(f"Generated new encryption key: {key_file}")
            return key
    
    def encrypt_secret(self, value: str) -> str:
        """Encrypt a secret value."""
        return self._cipher.encrypt(value.encode()).decode()
    
    def decrypt_secret(self, encrypted_value: str) -> str:
        """Decrypt a secret value."""
        return self._cipher.decrypt(encrypted_value.encode()).decode()
    
    def store_secret(self, key: str, value: str) -> None:
        """Store an encrypted secret."""
        secrets = self._load_secrets()
        secrets[key] = self.encrypt_secret(value)
        self._save_secrets(secrets)
    
    def get_secret(self, key: str, default: str = None) -> Optional[str]:
        """Get a decrypted secret."""
        # First try environment variable
        env_value = os.getenv(key)
        if env_value:
            return env_value
        
        # Then try encrypted secrets file
        secrets = self._load_secrets()
        if key in secrets:
            try:
                return self.decrypt_secret(secrets[key])
            except Exception as e:
                logger.error(f"Failed to decrypt secret {key}: {e}")
                return default
        
        return default
    
    def _load_secrets(self) -> Dict[str, str]:
        """Load encrypted secrets from file."""
        if not self.secrets_file.exists():
            return {}
        
        try:
            with open(self.secrets_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load secrets: {e}")
            return {}
    
    def _save_secrets(self, secrets: Dict[str, str]) -> None:
        """Save encrypted secrets to file."""
        try:
            with open(self.secrets_file, 'w') as f:
                json.dump(secrets, f, indent=2)
            self.secrets_file.chmod(0o600)  # Restrict permissions
        except Exception as e:
            logger.error(f"Failed to save secrets: {e}")
    
    def get_security_config(self) -> SecurityConfig:
        """Get security configuration for current environment."""
        if self.environment == "production":
            return SecurityConfig(
                enable_auth=True,
                api_key=self.get_secret("DASHBOARD_API_KEY", ""),
                jwt_secret=self.get_secret("JWT_SECRET", ""),
                encryption_key=self.get_secret("ENCRYPTION_KEY", ""),
                allowed_origins=os.getenv("ALLOWED_ORIGINS", "").split(",") if os.getenv("ALLOWED_ORIGINS") else [],
                trusted_hosts=os.getenv("TRUSTED_HOSTS", "").split(",") if os.getenv("TRUSTED_HOSTS") else [],
                max_websocket_connections=int(os.getenv("MAX_WEBSOCKET_CONNECTIONS", "10")),
                rate_limit_per_minute=int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
            )
        else:
            # Development configuration
            return SecurityConfig(
                enable_auth=os.getenv("ENABLE_DASHBOARD_AUTH", "false").lower() == "true",
                api_key=self.get_secret("DASHBOARD_API_KEY", "development-key"),
                jwt_secret=self.get_secret("JWT_SECRET", "development-secret"),
                allowed_origins=["http://localhost:3000", "http://localhost:8000"],
                trusted_hosts=["localhost", "127.0.0.1"],
                max_websocket_connections=50,
                rate_limit_per_minute=100
            )
    
    def get_database_config(self) -> DatabaseConfig:
        """Get database configuration for current environment."""
        if self.environment == "production":
            return DatabaseConfig(
                path=os.getenv("DATABASE_PATH", "database/paper_trading.db"),
                connection_pool_size=int(os.getenv("DB_POOL_SIZE", "20")),
                connection_timeout=int(os.getenv("DB_TIMEOUT", "30")),
                enable_encryption=True,
                backup_enabled=True,
                backup_interval_hours=int(os.getenv("BACKUP_INTERVAL_HOURS", "6"))
            )
        else:
            return DatabaseConfig(
                path=os.getenv("DATABASE_PATH", "database/paper_trading.db"),
                connection_pool_size=5,
                connection_timeout=10,
                enable_encryption=False,
                backup_enabled=False
            )
    
    def get_monitoring_config(self) -> MonitoringConfig:
        """Get monitoring configuration for current environment."""
        if self.environment == "production":
            return MonitoringConfig(
                log_level="INFO",
                enable_metrics=True,
                metrics_port=int(os.getenv("METRICS_PORT", "9090")),
                health_check_interval=int(os.getenv("HEALTH_CHECK_INTERVAL", "300")),
                alert_webhook_url=self.get_secret("ALERT_WEBHOOK_URL", ""),
                enable_audit_logging=True
            )
        else:
            return MonitoringConfig(
                log_level="DEBUG",
                enable_metrics=False,
                health_check_interval=60,
                enable_audit_logging=False
            )
    
    def validate_configuration(self) -> Dict[str, Any]:
        """Validate current configuration and return status."""
        issues = []
        warnings = []
        
        security_config = self.get_security_config()
        db_config = self.get_database_config()
        
        # Security validation
        if self.environment == "production":
            if not security_config.api_key or security_config.api_key == "development-key":
                issues.append("Production API key not set or using development key")
            
            if not security_config.jwt_secret or security_config.jwt_secret == "development-secret":
                issues.append("Production JWT secret not set or using development secret")
            
            if not security_config.allowed_origins:
                issues.append("No allowed origins configured for production")
        
        # Database validation
        db_path = Path(db_config.path)
        if not db_path.parent.exists():
            issues.append(f"Database directory does not exist: {db_path.parent}")
        
        # Environment validation
        required_env_vars = ["TWELVE_DATA_API_KEY"] if self.environment == "production" else []
        for var in required_env_vars:
            if not os.getenv(var):
                issues.append(f"Required environment variable not set: {var}")
        
        return {
            "environment": self.environment,
            "status": "valid" if not issues else "invalid",
            "issues": issues,
            "warnings": warnings,
            "security_config": security_config.__dict__,
            "database_config": db_config.__dict__
        }

# Global configuration manager instance
config_manager = SecureConfigManager()
