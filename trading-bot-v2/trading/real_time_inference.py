"""
Real-time model inference for paper trading.
Integrates ensemble_model.py with enhanced_features.py for live signal generation.
"""
from __future__ import annotations
from typing import Dict, Any, Optional, List, Tuple
from pathlib import Path
import torch
import numpy as np
import pandas as pd
from datetime import datetime, timezone

from .ensemble_model import EnsembleTradingModel
from .enhanced_features import AdvancedFeatures
from utils.device_utils import get_device, load_checkpoint_to_device, get_device_name


class RealTimeInference:
    """Real-time model inference with ensemble support and feature engineering."""
    
    def __init__(self, 
                 model_configs: Optional[List[Dict]] = None,
                 sequence_length: int = 100,
                 confidence_threshold: float = 0.6,
                 uncertainty_threshold: float = 0.3):
        """
        Initialize real-time inference engine.
        
        Args:
            model_configs: List of model configurations with paths and weights
            sequence_length: Length of input sequences for models
            confidence_threshold: Minimum confidence for signal generation
            uncertainty_threshold: Maximum uncertainty for signal acceptance
        """
        self.device = get_device()
        self.sequence_length = sequence_length
        self.confidence_threshold = confidence_threshold
        self.uncertainty_threshold = uncertainty_threshold
        
        # Feature engineering
        self.feature_engine = AdvancedFeatures()
        
        # Model ensemble
        self.model = None
        self.model_loaded = False
        
        # Feature cache for sequence building
        self.feature_cache: List[Dict[str, float]] = []
        self.max_cache_size = sequence_length * 2  # Keep extra for robustness
        
        # Default model configs if none provided
        if model_configs is None:
            model_configs = self._get_default_model_configs()
        
        self._load_ensemble_model(model_configs)
        
    def _get_default_model_configs(self) -> List[Dict]:
        """Get default model configurations with fallback paths."""
        checkpoints_dir = Path("trading-bot-v2/checkpoints")
        
        configs = []
        
        # Look for existing checkpoints
        if checkpoints_dir.exists():
            for checkpoint_file in checkpoints_dir.glob("*.pt"):
                configs.append({
                    "path": str(checkpoint_file),
                    "weight": 1.0,
                    "name": checkpoint_file.stem
                })
        
        # Fallback to optimal model if available
        optimal_path = Path("trading-bot-v2/optimal_model_best.pt")
        if optimal_path.exists() and not configs:
            configs.append({
                "path": str(optimal_path),
                "weight": 1.0,
                "name": "optimal_model"
            })
        
        # If no models found, will use dummy models in ensemble
        if not configs:
            configs = [
                {"path": "dummy_model_1", "weight": 0.5, "name": "dummy_1"},
                {"path": "dummy_model_2", "weight": 0.5, "name": "dummy_2"}
            ]
            
        return configs
    
    def _load_ensemble_model(self, model_configs: List[Dict]) -> None:
        """Load ensemble model with device detection."""
        try:
            print(f"Loading ensemble model on {get_device_name()}")
            self.model = EnsembleTradingModel(model_configs)
            self.model.to(self.device)
            self.model.eval()
            self.model_loaded = True
            print(f"✅ Ensemble model loaded with {len(model_configs)} models")
        except Exception as e:
            print(f"⚠️ Failed to load ensemble model: {e}")
            print("Using fallback dummy model for development")
            self.model_loaded = False
    
    def update_features(self, bar: Dict[str, Any]) -> None:
        """Update feature cache with new bar data."""
        try:
            # Extract basic OHLCV features with None checking
            features = {
                "open": float(bar["open"]) if bar.get("open") is not None else 0.0,
                "high": float(bar["high"]) if bar.get("high") is not None else 0.0,
                "low": float(bar["low"]) if bar.get("low") is not None else 0.0,
                "close": float(bar["close"]) if bar.get("close") is not None else 0.0,
                "volume": float(bar.get("volume", 0.0)) if bar.get("volume") is not None else 0.0,
                "timestamp": bar.get("end_time_utc", datetime.now(timezone.utc))
            }
            
            # Add derived features if we have enough history
            if len(self.feature_cache) > 0:
                features.update(self._calculate_derived_features(features))
            
            # Add to cache
            self.feature_cache.append(features)
            
            # Trim cache to max size
            if len(self.feature_cache) > self.max_cache_size:
                self.feature_cache = self.feature_cache[-self.max_cache_size:]
                
        except Exception as e:
            print(f"⚠️ Error updating features: {e}")
    
    def _calculate_derived_features(self, current_bar: Dict[str, Any]) -> Dict[str, float]:
        """Calculate derived technical features from cache history."""
        if len(self.feature_cache) < 2:
            return {}
        
        # Convert cache to DataFrame for easier calculation
        df = pd.DataFrame(self.feature_cache)
        
        derived = {}
        
        try:
            # Price-based features
            derived["returns"] = (current_bar["close"] - df["close"].iloc[-1]) / df["close"].iloc[-1]
            
            # Simple moving averages
            if len(df) >= 5:
                derived["sma_5"] = df["close"].tail(5).mean()
                derived["price_to_sma5"] = current_bar["close"] / derived["sma_5"] - 1.0
            
            if len(df) >= 20:
                derived["sma_20"] = df["close"].tail(20).mean()
                derived["price_to_sma20"] = current_bar["close"] / derived["sma_20"] - 1.0
            
            # Volatility
            if len(df) >= 10:
                returns = df["close"].pct_change().dropna()
                derived["volatility"] = returns.tail(10).std()
            
            # Volume features
            if len(df) >= 5:
                derived["volume_sma"] = df["volume"].tail(5).mean()
                if derived["volume_sma"] > 0:
                    derived["volume_ratio"] = current_bar["volume"] / derived["volume_sma"]
                else:
                    derived["volume_ratio"] = 1.0
            
        except Exception as e:
            print(f"⚠️ Error calculating derived features: {e}")
        
        return derived
    
    def predict(self, symbol: str, bar_end_time: str) -> Optional[Tuple[str, float, float]]:
        """
        Generate prediction from current feature sequence.
        
        Returns:
            Tuple of (signal_type, confidence, uncertainty) or None if insufficient data/confidence
        """
        if not self.model_loaded or len(self.feature_cache) < self.sequence_length:
            return None
        
        try:
            # Prepare input sequence
            sequence = self._prepare_sequence()
            if sequence is None:
                return None
            
            # Run inference
            with torch.no_grad():
                sequence_tensor = torch.FloatTensor(sequence).unsqueeze(0).to(self.device)
                predictions, uncertainty = self.model(sequence_tensor, return_uncertainty=True)
                
                # Convert to probabilities
                probs = torch.softmax(predictions, dim=-1)
                confidence, predicted_class = torch.max(probs, dim=-1)
                
                confidence = confidence.item()
                uncertainty = uncertainty.item()
                predicted_class = predicted_class.item()
            
            # Map class to signal type
            signal_types = ["SELL", "HOLD", "LONG"]  # 0, 1, 2
            signal_type = signal_types[predicted_class]
            
            # Apply confidence and uncertainty thresholds
            if confidence < self.confidence_threshold or uncertainty > self.uncertainty_threshold:
                return None
            
            # Skip HOLD signals for now (focus on actionable signals)
            if signal_type == "HOLD":
                return None
            
            return signal_type, confidence, uncertainty
            
        except Exception as e:
            print(f"⚠️ Error during prediction: {e}")
            return None
    
    def _prepare_sequence(self) -> Optional[np.ndarray]:
        """Prepare feature sequence for model input."""
        if len(self.feature_cache) < self.sequence_length:
            return None
        
        try:
            # Take last sequence_length features
            recent_features = self.feature_cache[-self.sequence_length:]
            
            # Define feature columns (consistent ordering)
            feature_columns = [
                "open", "high", "low", "close", "volume",
                "returns", "sma_5", "price_to_sma5", "sma_20", "price_to_sma20",
                "volatility", "volume_sma", "volume_ratio"
            ]
            
            # Build sequence matrix
            sequence = []
            for features in recent_features:
                row = []
                for col in feature_columns:
                    value = features.get(col, 0.0)
                    # Handle NaN/inf values
                    if not np.isfinite(value):
                        value = 0.0
                    row.append(value)
                sequence.append(row)
            
            sequence = np.array(sequence, dtype=np.float32)
            
            # Basic normalization (z-score per feature)
            sequence = self._normalize_sequence(sequence)
            
            return sequence
            
        except Exception as e:
            print(f"⚠️ Error preparing sequence: {e}")
            return None
    
    def _normalize_sequence(self, sequence: np.ndarray) -> np.ndarray:
        """Apply basic normalization to sequence."""
        try:
            # Z-score normalization per feature column
            mean = np.mean(sequence, axis=0, keepdims=True)
            std = np.std(sequence, axis=0, keepdims=True)
            
            # Avoid division by zero
            std = np.where(std == 0, 1.0, std)
            
            normalized = (sequence - mean) / std
            
            # Clip extreme values
            normalized = np.clip(normalized, -5.0, 5.0)
            
            return normalized
            
        except Exception as e:
            print(f"⚠️ Error normalizing sequence: {e}")
            return sequence
    
    def get_health_status(self) -> Dict[str, Any]:
        """Get inference engine health status."""
        return {
            "model_loaded": self.model_loaded,
            "device": str(self.device),
            "feature_cache_size": len(self.feature_cache),
            "ready_for_inference": len(self.feature_cache) >= self.sequence_length,
            "confidence_threshold": self.confidence_threshold,
            "uncertainty_threshold": self.uncertainty_threshold
        }
