"""
Signal processing: convert model outputs (or simple rules) to actions and sizes.
Includes idempotency via (symbol, timeframe, bar_end_time_utc).
Integrates real-time inference and advanced risk management.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, Dict, Any
import numpy as np

from .real_time_inference import RealTimeInference
from .advanced_risk import AdvancedRiskManager

@dataclass
class Signal:
    symbol: str
    signal_type: str  # LONG/SHORT/FLAT
    confidence: float
    bar_end_time_utc: str
    model_output: Optional[Dict[str, Any]] = None
    position_size_fraction: Optional[float] = None

class SignalProcessor:
    def __init__(self,
                 kelly_fraction: float = 0.1,
                 use_model_inference: bool = True,
                 model_configs: Optional[list] = None,
                 risk_config: Optional[Dict] = None):
        """
        Initialize signal processor with model inference and risk management.

        Args:
            kelly_fraction: Base Kelly fraction for position sizing
            use_model_inference: Whether to use model-based signals
            model_configs: Model configurations for ensemble
            risk_config: Risk management configuration
        """
        self.kelly_fraction = kelly_fraction
        self.use_model_inference = use_model_inference

        # Initialize model inference if enabled
        self.inference_engine = None
        if use_model_inference:
            try:
                self.inference_engine = RealTimeInference(
                    model_configs=model_configs,
                    confidence_threshold=0.6,
                    uncertainty_threshold=0.3
                )
                print("✅ Model inference engine initialized")
            except Exception as e:
                print(f"⚠️ Failed to initialize model inference: {e}")
                print("Falling back to rule-based signals")
                self.use_model_inference = False

        # Initialize risk manager
        default_risk_config = {
            'max_daily_loss': 0.05,
            'max_drawdown': 0.10,
            'use_kelly_criterion': True,
            'max_leverage': 2.0,
            'max_correlation': 0.7
        }
        if risk_config:
            default_risk_config.update(risk_config)

        self.risk_manager = AdvancedRiskManager(default_risk_config)

        # Track signal history for risk calculations
        self.signal_history = []
        self.performance_stats = {
            'win_rate': 0.5,  # Default assumptions
            'avg_win': 0.02,
            'avg_loss': -0.015,
            'recent_volatility': 0.02
        }

    def process_bar(self, bar: Dict[str, Any]) -> None:
        """Update inference engine with new bar data."""
        if self.inference_engine:
            self.inference_engine.update_features(bar)

    def generate_signal(self, symbol: str, bar_end_time_utc: str,
                       features: dict, account_balance: float = 10000.0) -> Optional[Signal]:
        """
        Generate trading signal using model inference or rule-based approach.

        Args:
            symbol: Trading symbol
            bar_end_time_utc: Bar end timestamp
            features: Feature dictionary (for rule-based fallback)
            account_balance: Current account balance for position sizing

        Returns:
            Signal object with position sizing or None
        """
        signal = None

        # Try model-based signal first
        if self.use_model_inference and self.inference_engine:
            signal = self._model_based_signal(symbol, bar_end_time_utc)

        # Fallback to rule-based if model fails or disabled
        if signal is None:
            signal = self._rule_based_signal(symbol, bar_end_time_utc, features)

        # Apply risk management and position sizing
        if signal:
            signal = self._apply_risk_management(signal, account_balance)

        return signal

    def _model_based_signal(self, symbol: str, bar_end_time_utc: str) -> Optional[Signal]:
        """Generate signal using model inference."""
        try:
            prediction = self.inference_engine.predict(symbol, bar_end_time_utc)
            if prediction is None:
                return None

            signal_type, confidence, uncertainty = prediction

            # Create signal with model output metadata
            model_output = {
                "confidence": confidence,
                "uncertainty": uncertainty,
                "method": "ensemble_model"
            }

            return Signal(
                symbol=symbol,
                signal_type=signal_type,
                confidence=confidence,
                bar_end_time_utc=bar_end_time_utc,
                model_output=model_output
            )

        except Exception as e:
            print(f"⚠️ Model inference failed: {e}")
            return None

    def _rule_based_signal(self, symbol: str, bar_end_time_utc: str, features: dict) -> Optional[Signal]:
        """Generate signal using rule-based approach (fallback)."""
        try:
            # Example placeholder rule: if feature says momentum>0, LONG else FLAT
            mom = float(features.get("momentum", 0.0))
            if mom > 0.0:
                return Signal(
                    symbol=symbol,
                    signal_type="LONG",
                    confidence=min(abs(mom), 1.0),
                    bar_end_time_utc=bar_end_time_utc,
                    model_output={"method": "rule_based", "momentum": mom}
                )
            elif mom < -0.1:  # Add short signal for negative momentum
                return Signal(
                    symbol=symbol,
                    signal_type="SELL",
                    confidence=min(abs(mom), 1.0),
                    bar_end_time_utc=bar_end_time_utc,
                    model_output={"method": "rule_based", "momentum": mom}
                )
            return None

        except Exception as e:
            print(f"⚠️ Rule-based signal failed: {e}")
            return None

    def _apply_risk_management(self, signal: Signal, account_balance: float) -> Signal:
        """Apply risk management and calculate position size."""
        try:
            # Calculate position size using Kelly criterion and risk limits
            position_size = self.risk_manager.calculate_position_size(
                signal_strength=signal.confidence,
                win_probability=self.performance_stats['win_rate'],
                avg_win=self.performance_stats['avg_win'],
                avg_loss=self.performance_stats['avg_loss'],
                current_volatility=self.performance_stats['recent_volatility'],
                account_balance=account_balance
            )

            # Apply base Kelly fraction limit
            max_position = account_balance * self.kelly_fraction
            position_size = min(position_size, max_position)

            # Calculate as fraction of account balance
            signal.position_size_fraction = position_size / account_balance

            # Add risk metadata to model output
            if signal.model_output is None:
                signal.model_output = {}
            signal.model_output.update({
                "position_size": position_size,
                "position_fraction": signal.position_size_fraction,
                "kelly_fraction": self.kelly_fraction,
                "risk_adjusted": True
            })

            return signal

        except Exception as e:
            print(f"⚠️ Risk management failed: {e}")
            # Fallback to simple position sizing
            signal.position_size_fraction = self.kelly_fraction * signal.confidence
            return signal

    def update_performance_stats(self, win_rate: float, avg_win: float,
                                avg_loss: float, recent_volatility: float) -> None:
        """Update performance statistics for better position sizing."""
        self.performance_stats.update({
            'win_rate': max(0.1, min(0.9, win_rate)),  # Clamp to reasonable range
            'avg_win': max(0.001, avg_win),
            'avg_loss': min(-0.001, avg_loss),
            'recent_volatility': max(0.001, recent_volatility)
        })

    def get_health_status(self) -> Dict[str, Any]:
        """Get signal processor health status."""
        status = {
            "use_model_inference": self.use_model_inference,
            "kelly_fraction": self.kelly_fraction,
            "performance_stats": self.performance_stats,
            "signal_history_count": len(self.signal_history)
        }

        if self.inference_engine:
            status["inference_engine"] = self.inference_engine.get_health_status()

        return status

    # Backward compatibility methods
    def rule_based(self, symbol: str, bar_end_time_utc: str, features: dict) -> Optional[Signal]:
        """Backward compatibility method for rule-based signals."""
        return self._rule_based_signal(symbol, bar_end_time_utc, features)
