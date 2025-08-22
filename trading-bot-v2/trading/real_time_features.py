"""
Enhanced real-time feature computation for model inference.
Adapts enhanced_features.py patterns for streaming context with rolling windows.
"""
from __future__ import annotations
from typing import Dict, List, Any, Optional
import numpy as np
import pandas as pd
from collections import deque
from datetime import datetime, timezone

from .enhanced_features import AdvancedFeatures
from utils.logging.trade_logger import get_logger


class RealTimeFeatureEngine:
    """
    Real-time feature computation engine with rolling windows and sequence generation.
    Maintains state for streaming feature calculation and model input preparation.
    """

    def __init__(self,
                 sequence_length: int = 100,
                 max_history: int = 200,
                 feature_config: Optional[Dict] = None):
        """
        Initialize real-time feature engine.

        Args:
            sequence_length: Length of sequences for model input
            max_history: Maximum bars to keep in history
            feature_config: Configuration for feature computation
        """
        self.sequence_length = sequence_length
        self.max_history = max_history

        # Rolling data storage
        self.price_history = deque(maxlen=max_history)
        self.volume_history = deque(maxlen=max_history)
        self.timestamp_history = deque(maxlen=max_history)

        # Feature computation engine
        self.feature_engine = AdvancedFeatures()

        # Feature cache for sequences
        self.feature_cache = deque(maxlen=max_history)

        # Logger
        self.logger = get_logger()

        # Configuration
        self.config = feature_config or self._default_config()

    def _default_config(self) -> Dict:
        """Default feature computation configuration."""
        return {
            'technical_indicators': True,
            'price_features': True,
            'volume_features': True,
            'volatility_features': True,
            'momentum_features': True,
            'normalize_features': True,
            'include_sequences': True
        }

    def add_bar(self, bar: Dict[str, Any]) -> None:
        """
        Add a new bar to the rolling history.

        Args:
            bar: OHLCV bar data with timestamp
        """
        # Extract OHLCV data with None checking
        try:
            ohlcv = {
                'open': float(bar['open']) if bar.get('open') is not None else 0.0,
                'high': float(bar['high']) if bar.get('high') is not None else 0.0,
                'low': float(bar['low']) if bar.get('low') is not None else 0.0,
                'close': float(bar['close']) if bar.get('close') is not None else 0.0,
                'volume': float(bar.get('volume', 0.0)) if bar.get('volume') is not None else 0.0
            }
        except (ValueError, TypeError) as e:
            # Skip bars with invalid data
            self.logger.warning(f"Invalid bar data: {e}")
            return

        # Add to rolling history
        self.price_history.append(ohlcv)
        self.volume_history.append(ohlcv['volume'])
        self.timestamp_history.append(bar['end_time_utc'])

        # Compute and cache features if we have enough history
        if len(self.price_history) >= 20:  # Minimum for technical indicators
            features = self._compute_bar_features()
            self.feature_cache.append(features)

    def _compute_bar_features(self) -> Dict[str, float]:
        """Compute features for the latest bar using rolling history."""
        if len(self.price_history) < 20:
            return {}

        # Convert to DataFrame for feature computation
        df = pd.DataFrame(list(self.price_history))
        df.index = pd.to_datetime(list(self.timestamp_history)[-len(df):])

        # Compute technical indicators
        features = {}

        if self.config['technical_indicators']:
            features.update(self._compute_technical_indicators(df))

        if self.config['price_features']:
            features.update(self._compute_price_features(df))

        if self.config['volume_features']:
            features.update(self._compute_volume_features(df))

        if self.config['volatility_features']:
            features.update(self._compute_volatility_features(df))

        if self.config['momentum_features']:
            features.update(self._compute_momentum_features(df))

        return features

    def _compute_technical_indicators(self, df: pd.DataFrame) -> Dict[str, float]:
        """Compute technical indicators."""
        features = {}

        # Moving averages
        for period in [5, 10, 20, 50]:
            if len(df) >= period:
                sma = df['close'].rolling(period).mean().iloc[-1]
                ema = df['close'].ewm(span=period).mean().iloc[-1]
                features[f'sma_{period}'] = sma
                features[f'ema_{period}'] = ema
                features[f'price_to_sma_{period}'] = df['close'].iloc[-1] / sma if sma > 0 else 1.0
                features[f'price_to_ema_{period}'] = df['close'].iloc[-1] / ema if ema > 0 else 1.0

        # RSI approximation
        if len(df) >= 14:
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            features['rsi_14'] = rsi.iloc[-1] if not np.isnan(rsi.iloc[-1]) else 50.0

        # Bollinger Bands
        if len(df) >= 20:
            bb_period = 20
            bb_middle = df['close'].rolling(bb_period).mean()
            bb_std = df['close'].rolling(bb_period).std()
            bb_upper = bb_middle + (bb_std * 2)
            bb_lower = bb_middle - (bb_std * 2)

            features['bb_upper_20'] = bb_upper.iloc[-1]
            features['bb_lower_20'] = bb_lower.iloc[-1]
            features['bb_position_20'] = ((df['close'].iloc[-1] - bb_lower.iloc[-1]) /
                                        (bb_upper.iloc[-1] - bb_lower.iloc[-1])) if bb_upper.iloc[-1] > bb_lower.iloc[-1] else 0.5

        return features

    def _compute_price_features(self, df: pd.DataFrame) -> Dict[str, float]:
        """Compute price-based features."""
        features = {}

        current_price = df['close'].iloc[-1]

        # Price position in recent ranges
        for period in [10, 20, 50]:
            if len(df) >= period:
                high_max = df['high'].rolling(period).max().iloc[-1]
                low_min = df['low'].rolling(period).min().iloc[-1]
                if high_max > low_min:
                    features[f'price_position_{period}'] = (current_price - low_min) / (high_max - low_min)
                else:
                    features[f'price_position_{period}'] = 0.5

        # OHLC ratios
        features['hl_ratio'] = (df['high'].iloc[-1] - df['low'].iloc[-1]) / df['close'].iloc[-1] if df['close'].iloc[-1] > 0 else 0
        features['oc_ratio'] = (df['close'].iloc[-1] - df['open'].iloc[-1]) / df['open'].iloc[-1] if df['open'].iloc[-1] > 0 else 0

        return features

    def _compute_volume_features(self, df: pd.DataFrame) -> Dict[str, float]:
        """Compute volume-based features."""
        features = {}

        if 'volume' in df.columns and len(df) >= 20:
            current_volume = df['volume'].iloc[-1]
            avg_volume_20 = df['volume'].rolling(20).mean().iloc[-1]

            features['volume_ratio_20'] = current_volume / avg_volume_20 if avg_volume_20 > 0 else 1.0
            features['volume_trend_5'] = (df['volume'].rolling(5).mean().iloc[-1] /
                                        df['volume'].rolling(10).mean().iloc[-1]) if len(df) >= 10 else 1.0

        return features

    def _compute_volatility_features(self, df: pd.DataFrame) -> Dict[str, float]:
        """Compute volatility features."""
        features = {}

        # Price volatility
        for period in [5, 10, 20]:
            if len(df) >= period:
                volatility = df['close'].rolling(period).std().iloc[-1]
                features[f'volatility_{period}'] = volatility / df['close'].iloc[-1] if df['close'].iloc[-1] > 0 else 0

        # ATR approximation
        if len(df) >= 14:
            high_low = df['high'] - df['low']
            high_close = np.abs(df['high'] - df['close'].shift())
            low_close = np.abs(df['low'] - df['close'].shift())
            true_range = np.maximum(high_low, np.maximum(high_close, low_close))
            atr = true_range.rolling(14).mean().iloc[-1]
            features['atr_14'] = atr / df['close'].iloc[-1] if df['close'].iloc[-1] > 0 else 0

        return features

    def _compute_momentum_features(self, df: pd.DataFrame) -> Dict[str, float]:
        """Compute momentum features."""
        features = {}

        # Rate of change
        for period in [1, 3, 5, 10]:
            if len(df) >= period + 1:
                roc = df['close'].pct_change(period).iloc[-1]
                features[f'roc_{period}'] = roc if not np.isnan(roc) else 0.0

        # Momentum oscillator
        if len(df) >= 10:
            momentum = df['close'].iloc[-1] / df['close'].iloc[-10] - 1 if df['close'].iloc[-10] > 0 else 0
            features['momentum_10'] = momentum

        return features

    def get_current_features(self) -> Dict[str, float]:
        """Get the most recent computed features."""
        if not self.feature_cache:
            return self._compute_simple_features()

        features = dict(self.feature_cache[-1])

        if self.config['normalize_features']:
            features = self._normalize_features(features)

        return features

    def get_feature_sequence(self) -> Optional[np.ndarray]:
        """
        Get a sequence of features for model input.

        Returns:
            Feature sequence array of shape (sequence_length, num_features) or None if insufficient data
        """
        if len(self.feature_cache) < self.sequence_length:
            return None

        # Get the last sequence_length features
        recent_features = list(self.feature_cache)[-self.sequence_length:]

        if not recent_features:
            return None

        # Convert to numpy array
        feature_names = sorted(recent_features[0].keys())
        sequence = []

        for features in recent_features:
            feature_vector = [features.get(name, 0.0) for name in feature_names]
            sequence.append(feature_vector)

        return np.array(sequence, dtype=np.float32)

    def _normalize_features(self, features: Dict[str, float]) -> Dict[str, float]:
        """Normalize features to reasonable ranges."""
        normalized = {}

        for key, value in features.items():
            if np.isnan(value) or np.isinf(value):
                normalized[key] = 0.0
            elif 'ratio' in key or 'position' in key:
                # Ratios and positions should be in [0, 1] or [-1, 1]
                normalized[key] = np.clip(value, -2.0, 2.0)
            elif 'roc' in key or 'momentum' in key:
                # Returns should be clipped to reasonable ranges
                normalized[key] = np.clip(value, -0.5, 0.5)
            elif 'volatility' in key or 'atr' in key:
                # Volatility measures should be positive and reasonable
                normalized[key] = np.clip(value, 0.0, 1.0)
            else:
                # General clipping for other features
                normalized[key] = np.clip(value, -10.0, 10.0)

        return normalized

    def _compute_simple_features(self) -> Dict[str, float]:
        """Compute simple features when insufficient history."""
        if not self.price_history:
            return {"momentum": 0.0}

        recent_prices = [bar['close'] for bar in list(self.price_history)[-20:]]
        if len(recent_prices) < 2:
            return {"momentum": 0.0}

        mean_px = sum(recent_prices) / len(recent_prices)
        momentum = recent_prices[-1] - mean_px

        return {
            "momentum": momentum / recent_prices[-1] if recent_prices[-1] > 0 else 0.0,
            "price_change": (recent_prices[-1] - recent_prices[0]) / recent_prices[0] if recent_prices[0] > 0 else 0.0
        }


# Global feature engine instance
_feature_engine = None

def get_feature_engine() -> RealTimeFeatureEngine:
    """Get or create the global feature engine instance."""
    global _feature_engine
    if _feature_engine is None:
        _feature_engine = RealTimeFeatureEngine()
    return _feature_engine

def compute_features(recent_prices: list[float]) -> dict:
    """
    Backward compatibility function for simple feature computation.

    Args:
        recent_prices: List of recent closing prices

    Returns:
        Dictionary of computed features
    """
    if not recent_prices:
        return {"momentum": 0.0}

    # Simple momentum calculation for backward compatibility
    mean_px = sum(recent_prices) / len(recent_prices)
    momentum = recent_prices[-1] - mean_px

    return {
        "momentum": momentum / recent_prices[-1] if recent_prices[-1] > 0 else 0.0,
        "price_change": (recent_prices[-1] - recent_prices[0]) / recent_prices[0] if len(recent_prices) > 1 and recent_prices[0] > 0 else 0.0
    }

