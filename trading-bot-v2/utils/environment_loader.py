"""
Centralized environment loading utility for consistent environment management.
Provides a single point of truth for environment variable loading and validation.
"""
import os
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class EnvironmentValidationResult:
    """Result of environment validation."""
    is_valid: bool
    missing_required: List[str]
    warnings: List[str]
    loaded_from: str

class EnvironmentLoader:
    """
    Centralized environment loader with validation and fallback support.
    
    Features:
    - Automatic .env file detection and loading
    - Required variable validation
    - Type conversion and validation
    - Fallback value support
    - Consistent logging
    """
    
    def __init__(self, env_file_path: Optional[Path] = None):
        """
        Initialize environment loader.
        
        Args:
            env_file_path: Optional path to .env file. If None, searches common locations.
        """
        self.env_file_path = env_file_path or self._find_env_file()
        self.loaded_vars: Dict[str, str] = {}
        self._load_env_file()
    
    def _find_env_file(self) -> Optional[Path]:
        """Find .env file in common locations."""
        search_paths = [
            Path.cwd() / ".env",
            Path(__file__).parent.parent / ".env",
            Path.home() / ".env"
        ]
        
        for path in search_paths:
            if path.exists():
                logger.debug(f"Found .env file at: {path}")
                return path
        
        logger.warning("No .env file found in common locations")
        return None
    
    def _load_env_file(self) -> None:
        """Load environment variables from .env file."""
        if not self.env_file_path or not self.env_file_path.exists():
            logger.info("No .env file to load, using system environment only")
            return
        
        try:
            with open(self.env_file_path, 'r') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    
                    # Skip empty lines and comments
                    if not line or line.startswith('#'):
                        continue
                    
                    # Parse KEY=VALUE format
                    if '=' in line:
                        key, value = line.split('=', 1)
                        key = key.strip()
                        value = value.strip().strip('"').strip("'")
                        
                        # Set in environment if not already set
                        if key not in os.environ:
                            os.environ[key] = value
                            self.loaded_vars[key] = value
                        else:
                            logger.debug(f"Environment variable {key} already set, skipping .env value")
                    else:
                        logger.warning(f"Invalid line format in .env file at line {line_num}: {line}")
            
            logger.info(f"Loaded {len(self.loaded_vars)} environment variables from {self.env_file_path}")
            
        except Exception as e:
            logger.error(f"Failed to load .env file {self.env_file_path}: {e}")
    
    def get_required_var(self, key: str, var_type: type = str) -> Any:
        """
        Get required environment variable with type conversion.
        
        Args:
            key: Environment variable name
            var_type: Expected type (str, int, float, bool)
            
        Returns:
            Converted value
            
        Raises:
            ValueError: If variable is missing or conversion fails
        """
        value = os.getenv(key)
        if value is None:
            raise ValueError(f"Required environment variable not set: {key}")
        
        return self._convert_type(value, var_type, key)
    
    def get_optional_var(self, key: str, default: Any = None, var_type: type = str) -> Any:
        """
        Get optional environment variable with default and type conversion.
        
        Args:
            key: Environment variable name
            default: Default value if not set
            var_type: Expected type (str, int, float, bool)
            
        Returns:
            Converted value or default
        """
        value = os.getenv(key)
        if value is None:
            return default
        
        try:
            return self._convert_type(value, var_type, key)
        except ValueError as e:
            logger.warning(f"Failed to convert {key}={value} to {var_type.__name__}, using default: {e}")
            return default
    
    def _convert_type(self, value: str, var_type: type, key: str) -> Any:
        """Convert string value to specified type."""
        try:
            if var_type == bool:
                return value.lower() in ('true', '1', 'yes', 'on')
            elif var_type == int:
                return int(value)
            elif var_type == float:
                return float(value)
            else:  # str or other
                return value
        except (ValueError, TypeError) as e:
            raise ValueError(f"Cannot convert {key}={value} to {var_type.__name__}: {e}")
    
    def validate_environment(self, required_vars: List[str]) -> EnvironmentValidationResult:
        """
        Validate that all required environment variables are set.
        
        Args:
            required_vars: List of required variable names
            
        Returns:
            Validation result
        """
        missing_required = []
        warnings = []
        
        for var in required_vars:
            if not os.getenv(var):
                missing_required.append(var)
        
        # Check for common issues
        api_key = os.getenv("TWELVE_DATA_API_KEY", "")
        if api_key and (api_key == "your_key_here" or len(api_key) < 10):
            warnings.append("TWELVE_DATA_API_KEY appears to be a placeholder or too short")
        
        private_key = os.getenv("HYPERLIQUID_PRIVATE_KEY", "")
        if private_key and private_key == "your_key_here":
            warnings.append("HYPERLIQUID_PRIVATE_KEY appears to be a placeholder")
        
        return EnvironmentValidationResult(
            is_valid=len(missing_required) == 0,
            missing_required=missing_required,
            warnings=warnings,
            loaded_from=str(self.env_file_path) if self.env_file_path else "system environment"
        )
    
    def get_trading_config(self) -> Dict[str, Any]:
        """Get common trading-related environment variables."""
        return {
            "twelve_data_api_key": self.get_optional_var("TWELVE_DATA_API_KEY", ""),
            "hyperliquid_private_key": self.get_optional_var("HYPERLIQUID_PRIVATE_KEY", ""),
            "wandb_api_key": self.get_optional_var("WANDB_API_KEY", ""),
            "environment": self.get_optional_var("ENVIRONMENT", "development"),
            "log_level": self.get_optional_var("LOG_LEVEL", "INFO"),
            "twelve_data_ws_url": self.get_optional_var(
                "TWELVE_DATA_WS_URL", 
                "wss://ws.twelvedata.com/v1/quotes/price"
            ),
            "twelve_data_backfill_minutes": self.get_optional_var(
                "TWELVE_DATA_BACKFILL_MINUTES", 
                120, 
                int
            )
        }

# Global instance for consistent usage
_env_loader: Optional[EnvironmentLoader] = None

def get_environment_loader() -> EnvironmentLoader:
    """Get or create the global environment loader instance."""
    global _env_loader
    
    if _env_loader is None:
        _env_loader = EnvironmentLoader()
    
    return _env_loader

def load_trading_environment() -> Dict[str, Any]:
    """Convenience function to load trading environment configuration."""
    return get_environment_loader().get_trading_config()

def validate_trading_environment() -> EnvironmentValidationResult:
    """Validate trading environment variables."""
    required_vars = ["TWELVE_DATA_API_KEY"]  # Minimal required for basic operation
    return get_environment_loader().validate_environment(required_vars)
