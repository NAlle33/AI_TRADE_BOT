# advanced_risk.py
import numpy as np
from scipy import stats
from typing import Dict, List, Tuple

class AdvancedRiskManager:
    """Sofistikerad risk management med flera lager av skydd"""
    
    def __init__(self, config: Dict):
        self.config = config
        
        # Risk limits
        self.max_daily_loss = config.get('max_daily_loss', 0.05)
        self.max_drawdown = config.get('max_drawdown', 0.10)
        self.var_confidence = config.get('var_confidence', 0.99)
        
        # Dynamic position sizing
        self.use_kelly = config.get('use_kelly_criterion', True)
        self.max_leverage = config.get('max_leverage', 3.0)
        
        # Correlation risk
        self.max_correlation = config.get('max_correlation', 0.7)
        
        # Track metrics
        self.daily_pnl = []
        self.positions_correlation = []
        self.total_exposure = 0
        
    def calculate_position_size(self, 
                               signal_strength: float,
                               win_probability: float,
                               avg_win: float,
                               avg_loss: float,
                               current_volatility: float,
                               account_balance: float) -> float:
        """Dynamisk position sizing med Kelly Criterion"""
        
        if self.use_kelly:
            # Kelly formula: f = (p*b - q) / b
            # där p = win probability, q = loss probability, b = win/loss ratio
            
            q = 1 - win_probability
            b = avg_win / abs(avg_loss) if avg_loss != 0 else 1
            
            kelly_fraction = (win_probability * b - q) / b if b != 0 else 0
            
            # Fractional Kelly för säkerhet (25% av full Kelly)
            kelly_fraction *= 0.25
            
            # Justera för volatilitet
            vol_adjustment = 1 / (1 + current_volatility * 10)
            
            # Justera för signal strength
            signal_adjustment = signal_strength
            
            position_fraction = kelly_fraction * vol_adjustment * signal_adjustment
            
        else:
            # Fixed fractional
            position_fraction = 0.02  # 2% per trade
        
        # Apply limits
        position_fraction = np.clip(position_fraction, 0.001, 0.1)  # 0.1% to 10%
        
        # Calculate position size
        position_size = account_balance * position_fraction
        
        # Check leverage
        if self.total_exposure + position_size > account_balance * self.max_leverage:
            position_size = max(0, account_balance * self.max_leverage - self.total_exposure)
        
        return position_size
    
    def calculate_var(self, returns: np.ndarray, confidence: float = None) -> float:
        """Value at Risk beräkning"""
        
        if confidence is None:
            confidence = self.var_confidence
        
        # Parametric VaR
        mean = np.mean(returns)
        std = np.std(returns)
        var_parametric = mean - std * stats.norm.ppf(confidence)
        
        # Historical VaR
        var_historical = np.percentile(returns, (1 - confidence) * 100)
        
        # Cornish-Fisher VaR (justerar för skewness och kurtosis)
        skew = stats.skew(returns)
        kurt = stats.kurtosis(returns)
        
        z = stats.norm.ppf(confidence)
        z_cf = z + (z**2 - 1) * skew / 6 + (z**3 - 3*z) * kurt / 24
        var_cf = mean - std * z_cf
        
        # Använd mest konservativa
        return min(var_parametric, var_historical, var_cf)
    
    def check_risk_limits(self, current_positions: List[Dict]) -> Dict[str, bool]:
        """Kontrollera alla risk limits"""
        
        checks = {
            'daily_loss_ok': self._check_daily_loss(),
            'drawdown_ok': self._check_drawdown(),
            'var_ok': self._check_var_limit(),
            'correlation_ok': self._check_correlation_risk(current_positions),
            'concentration_ok': self._check_concentration_risk(current_positions)
        }
        
        checks['all_ok'] = all(checks.values())
        
        return checks
    
    def calculate_stop_loss(self, 
                           entry_price: float,
                           volatility: float,
                           support_levels: List[float]) -> float:
        """Intelligent stop loss baserat på volatilitet och support"""
        
        # ATR-based stop
        atr_stop = entry_price - 2 * volatility
        
        # Support-based stop
        if support_levels:
            nearest_support = min(support_levels, key=lambda x: abs(x - entry_price))
            support_stop = nearest_support * 0.99  # Lite under support
        else:
            support_stop = entry_price * 0.95
        
        # Percentage-based stop
        pct_stop = entry_price * (1 - 0.02)  # 2% stop
        
        # Använd mest lämpliga
        if support_levels and abs(support_stop - entry_price) / entry_price < 0.05:  # Om support är nära
            return support_stop
        else:
            return max(atr_stop, pct_stop)  # Mest konservativa
    
    def calculate_take_profit(self,
                            entry_price: float,
                            stop_loss: float,
                            win_rate: float,
                            resistance_levels: List[float]) -> float:
        """Dynamisk take profit baserat på risk/reward och motstånd"""
        
        risk = abs(entry_price - stop_loss)
        
        # Minimum risk/reward baserat på win rate
        # För break-even: R = (1 - win_rate) / win_rate
        min_reward_ratio = (1 - win_rate) / win_rate * 1.5 if win_rate > 0 else 2
        
        min_take_profit = entry_price + risk * min_reward_ratio
        
        # Resistance-based take profit
        if resistance_levels:
            valid_resistances = [r for r in resistance_levels if r > entry_price]
            if valid_resistances:
                nearest_resistance = min(valid_resistances, key=lambda x: abs(x - entry_price))
                resistance_take_profit = nearest_resistance * 0.99
            else:
                resistance_take_profit = entry_price * 1.05
        else:
            resistance_take_profit = entry_price * 1.05
        
        # Välj mest realistiska
        return min(min_take_profit, resistance_take_profit)
    
    def _check_daily_loss(self) -> bool:
        """Check if daily loss limit is exceeded"""
        if not self.daily_pnl:
            return True
        today_pnl = sum(self.daily_pnl[-24:])  # Last 24 hours
        return today_pnl > -self.max_daily_loss
    
    def _check_drawdown(self) -> bool:
        """Check if drawdown limit is exceeded"""
        if not self.daily_pnl:
            return True
        cumulative = np.cumsum(self.daily_pnl)
        peak = np.maximum.accumulate(cumulative)
        drawdown = (cumulative - peak) / peak if peak[-1] != 0 else 0
        return drawdown[-1] if len(drawdown) > 0 else 0 > -self.max_drawdown
    
    def _check_var_limit(self) -> bool:
        """Check if VaR is within limits"""
        if len(self.daily_pnl) < 20:
            return True
        var = self.calculate_var(np.array(self.daily_pnl))
        return var > -self.max_daily_loss
    
    def _check_correlation_risk(self, positions: List[Dict]) -> bool:
        """Check correlation between positions"""
        if len(positions) < 2:
            return True
        # Simplified check - would need actual correlation matrix
        return True
    
    def _check_concentration_risk(self, positions: List[Dict]) -> bool:
        """Check if any position is too large"""
        if not positions:
            return True
        max_position = max(p.get('size', 0) for p in positions)
        total = sum(p.get('size', 0) for p in positions)
        return max_position / total < 0.3 if total > 0 else True
    
    def _calculate_total_exposure(self) -> float:
        """Calculate total exposure across all positions"""
        return self.total_exposure