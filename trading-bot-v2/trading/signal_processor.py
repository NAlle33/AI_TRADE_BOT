"""
Signal processing: convert model outputs (or simple rules) to actions and sizes.
Includes idempotency via (symbol, timeframe, bar_end_time_utc).
Integrates real-time inference and advanced risk management.
Supports alert notifications for high-confidence signals.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, Dict, Any
import numpy as np
import asyncio
from datetime import datetime, timezone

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
                 risk_config: Optional[Dict] = None,
                 alert_manager=None,
                 alert_config: Optional[Dict] = None):
        """
        Initialize signal processor with model inference and risk management.

        Args:
            kelly_fraction: Base Kelly fraction for position sizing
            use_model_inference: Whether to use model-based signals
            model_configs: Model configurations for ensemble
            risk_config: Risk management configuration
            alert_manager: AlertManager instance for signal notifications
            alert_config: Alert configuration dictionary
        """
        self.kelly_fraction = kelly_fraction
        self.use_model_inference = use_model_inference

        # Initialize alert system
        self.alert_manager = alert_manager
        self.alert_config = alert_config or {}
        self.signal_alerts_enabled = (
            self.alert_manager is not None and
            self.alert_config.get('signal_alerts', {}).get('enabled', True)
        )
        self.confidence_threshold = self.alert_config.get('signal_alerts', {}).get('confidence_threshold', 0.7)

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

            # Send alert for high-confidence signals
            if (self.signal_alerts_enabled and
                signal.confidence >= self.confidence_threshold):
                self._send_signal_alert(signal, features)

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

    def _send_signal_alert(self, signal: Signal, features: dict) -> None:
        """
        Send alert notification for high-confidence signals.

        Args:
            signal: Signal object to send alert for
            features: Feature dictionary for additional context
        """
        if not self.alert_manager:
            return

        try:
            # Import here to avoid circular imports
            from alerts.alert_manager import Alert, AlertType

            # Create alert with signal details
            alert = Alert(
                alert_type=AlertType.SIGNAL,
                priority=self._get_signal_priority(signal.confidence),
                title=f"New {signal.signal_type} Signal: {signal.symbol}",
                message=self._format_signal_message(signal, features),
                details=self._prepare_signal_details(signal, features),
                timestamp=datetime.now(timezone.utc),
                correlation_id=f"signal_{signal.symbol}_{signal.bar_end_time_utc}"
            )

            # Send alert asynchronously
            asyncio.create_task(self.alert_manager.send_alert(alert))

        except Exception as e:
            print(f"⚠️ Failed to send signal alert: {e}")

    def _get_signal_priority(self, confidence: float):
        """
        Determine alert priority based on signal confidence.

        Args:
            confidence: Signal confidence level (0.0 to 1.0)

        Returns:
            AlertPriority: Priority level for the alert
        """
        try:
            from alerts.alert_manager import AlertPriority

            if confidence >= 0.9:
                return AlertPriority.HIGH
            elif confidence >= 0.8:
                return AlertPriority.MEDIUM
            else:
                return AlertPriority.LOW

        except ImportError:
            # Fallback if alert system not available
            return "medium"

    def _format_signal_message(self, signal: Signal, features: dict) -> str:
        """
        Format signal information into a readable message.

        Args:
            signal: Signal object
            features: Feature dictionary for context

        Returns:
            str: Formatted message for the alert
        """
        confidence_pct = signal.confidence * 100
        position_pct = (signal.position_size_fraction or 0) * 100

        message = (
            f"Trading Signal Generated:\n"
            f"Symbol: {signal.symbol}\n"
            f"Action: {signal.signal_type}\n"
            f"Confidence: {confidence_pct:.1f}%\n"
            f"Position Size: {position_pct:.1f}% of portfolio\n"
            f"Timestamp: {signal.bar_end_time_utc}"
        )

        # Add model output if available
        if signal.model_output:
            method = signal.model_output.get('method', 'unknown')
            message += f"\nMethod: {method}"

            if 'uncertainty' in signal.model_output:
                uncertainty_pct = signal.model_output['uncertainty'] * 100
                message += f"\nUncertainty: {uncertainty_pct:.1f}%"

        # Add key features if available
        if features:
            momentum = features.get('momentum')
            if momentum is not None:
                message += f"\nMomentum: {momentum:.3f}"

        return message

    def _prepare_signal_details(self, signal: Signal, features: dict) -> Dict[str, Any]:
        """
        Prepare detailed signal information for alert.

        Args:
            signal: Signal object
            features: Feature dictionary

        Returns:
            Dict: Detailed signal information
        """
        details = {
            'symbol': signal.symbol,
            'signal_type': signal.signal_type,
            'confidence': signal.confidence,
            'confidence_percent': signal.confidence * 100,
            'bar_end_time_utc': signal.bar_end_time_utc,
            'position_size_fraction': signal.position_size_fraction,
            'position_size_percent': (signal.position_size_fraction or 0) * 100,
            'model_output': signal.model_output or {},
            'features': features or {},
            'alert_threshold': self.confidence_threshold,
            'kelly_fraction': self.kelly_fraction
        }

        # Add current price if available in features
        if features and 'close' in features:
            details['current_price'] = features['close']
            details['price'] = features['close']  # For template compatibility

        # Add timestamp for template
        details['timestamp'] = datetime.now(timezone.utc)

        # Add correlation ID for tracking
        details['correlation_id'] = f"signal_{signal.symbol}_{signal.bar_end_time_utc}"

        return details

    # Backward compatibility methods
    def rule_based(self, symbol: str, bar_end_time_utc: str, features: dict) -> Optional[Signal]:
        """Backward compatibility method for rule-based signals."""
        return self._rule_based_signal(symbol, bar_end_time_utc, features)
