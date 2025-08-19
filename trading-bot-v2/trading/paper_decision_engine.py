"""
Paper Trading Decision Engine with advanced risk management and position control.
Implements stop-loss, take-profit, and portfolio-level decision coordination.
"""
from __future__ import annotations
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from enum import Enum

from .advanced_risk import AdvancedRiskManager
from .signal_processor import Signal

class DecisionType(Enum):
    ENTER_LONG = "ENTER_LONG"
    ENTER_SHORT = "ENTER_SHORT"
    EXIT_LONG = "EXIT_LONG"
    EXIT_SHORT = "EXIT_SHORT"
    HOLD = "HOLD"
    REDUCE_POSITION = "REDUCE_POSITION"
    INCREASE_POSITION = "INCREASE_POSITION"

@dataclass
class TradingDecision:
    """Represents a trading decision with rationale and risk parameters."""
    symbol: str
    decision_type: DecisionType
    quantity: float
    confidence: float
    rationale: str
    stop_loss_price: Optional[float] = None
    take_profit_price: Optional[float] = None
    max_hold_duration: Optional[timedelta] = None
    risk_score: Optional[float] = None

@dataclass
class PositionRisk:
    """Risk assessment for a position."""
    symbol: str
    current_price: float
    entry_price: float
    quantity: float
    unrealized_pnl: float
    unrealized_pnl_percent: float
    stop_loss_triggered: bool
    take_profit_triggered: bool
    max_loss_reached: bool
    hold_duration: timedelta
    risk_score: float

class PaperDecisionEngine:
    """
    Advanced decision engine for paper trading with comprehensive risk management.
    
    Features:
    - Stop-loss and take-profit management
    - Position sizing optimization
    - Portfolio-level risk controls
    - Time-based exit strategies
    - Risk-adjusted decision making
    """
    
    def __init__(self, 
                 stop_loss_percent: float = 0.02,
                 take_profit_percent: float = 0.05,
                 max_position_size: float = 0.1,
                 max_portfolio_risk: float = 0.05,
                 max_hold_duration_hours: int = 48):
        """
        Initialize decision engine.
        
        Args:
            stop_loss_percent: Default stop-loss as percentage of entry price
            take_profit_percent: Default take-profit as percentage of entry price
            max_position_size: Maximum position size as fraction of portfolio
            max_portfolio_risk: Maximum portfolio risk exposure
            max_hold_duration_hours: Maximum time to hold a position
        """
        self.stop_loss_percent = stop_loss_percent
        self.take_profit_percent = take_profit_percent
        self.max_position_size = max_position_size
        self.max_portfolio_risk = max_portfolio_risk
        self.max_hold_duration = timedelta(hours=max_hold_duration_hours)
        
        # Risk manager integration
        self.risk_manager = AdvancedRiskManager()
        
        # Position tracking
        self.position_entries: Dict[str, datetime] = {}
        self.position_stop_losses: Dict[str, float] = {}
        self.position_take_profits: Dict[str, float] = {}
        
        # Decision history
        self.decision_history: List[TradingDecision] = []
    
    def make_decision(self, 
                     signal: Signal,
                     current_positions: Dict[str, Any],
                     current_prices: Dict[str, float],
                     portfolio_value: float,
                     cash: float) -> Optional[TradingDecision]:
        """
        Make a trading decision based on signal and current portfolio state.
        
        Args:
            signal: Trading signal from signal processor
            current_positions: Current portfolio positions
            current_prices: Current market prices
            portfolio_value: Total portfolio value
            cash: Available cash
            
        Returns:
            TradingDecision or None if no action should be taken
        """
        symbol = signal.symbol
        current_price = current_prices.get(symbol)
        
        if current_price is None:
            return None
        
        # Check existing position
        existing_position = current_positions.get(symbol)
        
        # Assess position risks
        position_risks = self._assess_position_risks(current_positions, current_prices)
        
        # Check for exit conditions first
        if existing_position and hasattr(existing_position, 'qty') and existing_position.qty != 0:
            exit_decision = self._check_exit_conditions(
                symbol, existing_position, current_price, position_risks.get(symbol)
            )
            if exit_decision:
                return exit_decision
        
        # Check portfolio-level constraints
        if not self._check_portfolio_constraints(portfolio_value, cash, current_positions):
            return TradingDecision(
                symbol=symbol,
                decision_type=DecisionType.HOLD,
                quantity=0.0,
                confidence=0.0,
                rationale="Portfolio risk limits exceeded"
            )
        
        # Make entry decision
        if signal.signal_type in ['LONG', 'SHORT']:
            return self._make_entry_decision(signal, current_price, portfolio_value, cash, existing_position)
        
        return None
    
    def _check_exit_conditions(self, 
                              symbol: str, 
                              position: Any, 
                              current_price: float,
                              position_risk: Optional[PositionRisk]) -> Optional[TradingDecision]:
        """Check if position should be exited based on risk management rules."""
        
        if not position_risk:
            return None
        
        # Stop-loss check
        if position_risk.stop_loss_triggered:
            return TradingDecision(
                symbol=symbol,
                decision_type=DecisionType.EXIT_LONG if position.qty > 0 else DecisionType.EXIT_SHORT,
                quantity=abs(position.qty),
                confidence=1.0,
                rationale=f"Stop-loss triggered at {current_price:.2f}"
            )
        
        # Take-profit check
        if position_risk.take_profit_triggered:
            return TradingDecision(
                symbol=symbol,
                decision_type=DecisionType.EXIT_LONG if position.qty > 0 else DecisionType.EXIT_SHORT,
                quantity=abs(position.qty),
                confidence=1.0,
                rationale=f"Take-profit triggered at {current_price:.2f}"
            )
        
        # Time-based exit
        if position_risk.hold_duration > self.max_hold_duration:
            return TradingDecision(
                symbol=symbol,
                decision_type=DecisionType.EXIT_LONG if position.qty > 0 else DecisionType.EXIT_SHORT,
                quantity=abs(position.qty),
                confidence=0.8,
                rationale=f"Maximum hold duration exceeded ({position_risk.hold_duration})"
            )
        
        # Risk-based partial exit
        if position_risk.risk_score > 0.8 and abs(position_risk.unrealized_pnl_percent) > 0.03:
            partial_quantity = abs(position.qty) * 0.5  # Exit half position
            return TradingDecision(
                symbol=symbol,
                decision_type=DecisionType.REDUCE_POSITION,
                quantity=partial_quantity,
                confidence=0.6,
                rationale=f"High risk score ({position_risk.risk_score:.2f}), reducing position"
            )
        
        return None
    
    def _make_entry_decision(self, 
                           signal: Signal, 
                           current_price: float, 
                           portfolio_value: float,
                           cash: float,
                           existing_position: Any) -> Optional[TradingDecision]:
        """Make entry decision based on signal and portfolio constraints."""
        
        # Calculate position size
        max_position_value = portfolio_value * self.max_position_size
        available_cash = min(cash, max_position_value)
        
        if available_cash < current_price:  # Can't afford even 1 unit
            return TradingDecision(
                symbol=signal.symbol,
                decision_type=DecisionType.HOLD,
                quantity=0.0,
                confidence=0.0,
                rationale="Insufficient cash for position"
            )
        
        # Use signal's position size if available, otherwise use max allowed
        if signal.position_size_fraction:
            position_value = portfolio_value * signal.position_size_fraction
        else:
            position_value = available_cash * signal.confidence
        
        quantity = position_value / current_price
        
        # Calculate stop-loss and take-profit levels
        if signal.signal_type == 'LONG':
            stop_loss_price = current_price * (1 - self.stop_loss_percent)
            take_profit_price = current_price * (1 + self.take_profit_percent)
            decision_type = DecisionType.ENTER_LONG
        else:  # SHORT
            stop_loss_price = current_price * (1 + self.stop_loss_percent)
            take_profit_price = current_price * (1 - self.take_profit_percent)
            decision_type = DecisionType.ENTER_SHORT
        
        # Store position tracking info
        self.position_entries[signal.symbol] = datetime.now(timezone.utc)
        self.position_stop_losses[signal.symbol] = stop_loss_price
        self.position_take_profits[signal.symbol] = take_profit_price
        
        decision = TradingDecision(
            symbol=signal.symbol,
            decision_type=decision_type,
            quantity=quantity,
            confidence=signal.confidence,
            rationale=f"Signal-based entry: {signal.signal_type}",
            stop_loss_price=stop_loss_price,
            take_profit_price=take_profit_price,
            max_hold_duration=self.max_hold_duration,
            risk_score=self._calculate_entry_risk_score(signal, current_price, portfolio_value)
        )
        
        self.decision_history.append(decision)
        return decision
    
    def _assess_position_risks(self, 
                             positions: Dict[str, Any], 
                             current_prices: Dict[str, float]) -> Dict[str, PositionRisk]:
        """Assess risk for all current positions."""
        position_risks = {}
        
        for symbol, position in positions.items():
            if not hasattr(position, 'qty') or position.qty == 0:
                continue
            
            current_price = current_prices.get(symbol)
            if current_price is None:
                continue
            
            # Calculate P&L
            unrealized_pnl = (current_price - position.avg_price) * position.qty
            unrealized_pnl_percent = unrealized_pnl / (position.avg_price * abs(position.qty))
            
            # Check stop-loss and take-profit
            stop_loss_price = self.position_stop_losses.get(symbol)
            take_profit_price = self.position_take_profits.get(symbol)
            
            stop_loss_triggered = False
            take_profit_triggered = False
            
            if stop_loss_price and take_profit_price:
                if position.qty > 0:  # Long position
                    stop_loss_triggered = current_price <= stop_loss_price
                    take_profit_triggered = current_price >= take_profit_price
                else:  # Short position
                    stop_loss_triggered = current_price >= stop_loss_price
                    take_profit_triggered = current_price <= take_profit_price
            
            # Calculate hold duration
            entry_time = self.position_entries.get(symbol, datetime.now(timezone.utc))
            hold_duration = datetime.now(timezone.utc) - entry_time
            
            # Calculate risk score
            risk_score = self._calculate_position_risk_score(
                unrealized_pnl_percent, hold_duration, current_price, position.avg_price
            )
            
            position_risks[symbol] = PositionRisk(
                symbol=symbol,
                current_price=current_price,
                entry_price=position.avg_price,
                quantity=position.qty,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_percent=unrealized_pnl_percent,
                stop_loss_triggered=stop_loss_triggered,
                take_profit_triggered=take_profit_triggered,
                max_loss_reached=abs(unrealized_pnl_percent) > self.stop_loss_percent,
                hold_duration=hold_duration,
                risk_score=risk_score
            )
        
        return position_risks
    
    def _check_portfolio_constraints(self, 
                                   portfolio_value: float, 
                                   cash: float, 
                                   positions: Dict[str, Any]) -> bool:
        """Check if portfolio-level constraints allow new positions."""
        
        # Check cash availability
        if cash < portfolio_value * 0.05:  # Keep at least 5% cash
            return False
        
        # Check total risk exposure
        total_exposure = sum(abs(pos.qty * pos.avg_price) for pos in positions.values() 
                           if hasattr(pos, 'qty') and pos.qty != 0)
        
        if total_exposure > portfolio_value * (1 - self.max_portfolio_risk):
            return False
        
        return True
    
    def _calculate_position_risk_score(self, 
                                     pnl_percent: float, 
                                     hold_duration: timedelta, 
                                     current_price: float, 
                                     entry_price: float) -> float:
        """Calculate risk score for a position (0-1, higher is riskier)."""
        
        # P&L component (higher losses = higher risk)
        pnl_risk = min(1.0, abs(pnl_percent) / 0.1)  # Normalize to 10% loss
        
        # Time component (longer holds = higher risk)
        time_risk = min(1.0, hold_duration.total_seconds() / self.max_hold_duration.total_seconds())
        
        # Volatility component (price movement from entry)
        price_change = abs(current_price - entry_price) / entry_price
        volatility_risk = min(1.0, price_change / 0.05)  # Normalize to 5% move
        
        # Weighted combination
        risk_score = (pnl_risk * 0.5 + time_risk * 0.3 + volatility_risk * 0.2)
        
        return min(1.0, risk_score)
    
    def _calculate_entry_risk_score(self, 
                                  signal: Signal, 
                                  current_price: float, 
                                  portfolio_value: float) -> float:
        """Calculate risk score for a potential entry."""
        
        # Confidence component (lower confidence = higher risk)
        confidence_risk = 1.0 - signal.confidence
        
        # Position size component (larger positions = higher risk)
        position_size = signal.position_size_fraction or 0.1
        size_risk = min(1.0, position_size / self.max_position_size)
        
        # Market conditions component (simplified)
        market_risk = 0.5  # Placeholder - could be enhanced with volatility measures
        
        # Weighted combination
        risk_score = (confidence_risk * 0.4 + size_risk * 0.4 + market_risk * 0.2)
        
        return min(1.0, risk_score)
    
    def get_decision_summary(self) -> Dict[str, Any]:
        """Get summary of recent decisions and performance."""
        if not self.decision_history:
            return {}
        
        recent_decisions = self.decision_history[-50:]  # Last 50 decisions
        
        decision_types = {}
        for decision in recent_decisions:
            decision_type = decision.decision_type.value
            decision_types[decision_type] = decision_types.get(decision_type, 0) + 1
        
        avg_confidence = sum(d.confidence for d in recent_decisions) / len(recent_decisions)
        avg_risk_score = sum(d.risk_score for d in recent_decisions if d.risk_score) / len(recent_decisions)
        
        return {
            'total_decisions': len(self.decision_history),
            'recent_decisions': len(recent_decisions),
            'decision_breakdown': decision_types,
            'average_confidence': avg_confidence,
            'average_risk_score': avg_risk_score,
            'active_positions': len(self.position_entries)
        }
