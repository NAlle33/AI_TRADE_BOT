#!/usr/bin/env python3
"""Technical indicators for trading bot"""

import numpy as np
import pandas as pd
from typing import Tuple, Optional

class TechnicalIndicators:
    """All technical indicators for trading analysis"""
    
    @staticmethod
    def sma(prices: pd.Series, period: int) -> pd.Series:
        """Simple Moving Average"""
        return prices.rolling(window=period).mean()
    
    @staticmethod
    def ema(prices: pd.Series, period: int) -> pd.Series:
        """Exponential Moving Average"""
        return prices.ewm(span=period).mean()
    
    @staticmethod
    def rsi(prices: pd.Series, period: int = 14) -> pd.Series:
        """Relative Strength Index"""
        delta = prices.diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        
        avg_gain = gain.rolling(window=period).mean()
        avg_loss = loss.rolling(window=period).mean()
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    @staticmethod
    def macd(prices: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """MACD indicator"""
        ema_fast = TechnicalIndicators.ema(prices, fast)
        ema_slow = TechnicalIndicators.ema(prices, slow)
        
        macd_line = ema_fast - ema_slow
        signal_line = TechnicalIndicators.ema(macd_line, signal)
        histogram = macd_line - signal_line
        
        return macd_line, signal_line, histogram
    
    @staticmethod
    def bollinger_bands(prices: pd.Series, period: int = 20, std_dev: float = 2) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """Bollinger Bands"""
        sma = TechnicalIndicators.sma(prices, period)
        std = prices.rolling(window=period).std()
        
        upper_band = sma + (std * std_dev)
        lower_band = sma - (std * std_dev)
        
        return upper_band, sma, lower_band
    
    @staticmethod
    def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        """Average True Range"""
        high_low = high - low
        high_close = np.abs(high - close.shift())
        low_close = np.abs(low - close.shift())
        
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = ranges.max(axis=1)
        
        return true_range.rolling(window=period).mean()
    
    @staticmethod
    def stochastic(high: pd.Series, low: pd.Series, close: pd.Series, k_period: int = 14, d_period: int = 3) -> Tuple[pd.Series, pd.Series]:
        """Stochastic Oscillator"""
        lowest_low = low.rolling(window=k_period).min()
        highest_high = high.rolling(window=k_period).max()
        
        k_percent = 100 * ((close - lowest_low) / (highest_high - lowest_low))
        d_percent = k_percent.rolling(window=d_period).mean()
        
        return k_percent, d_percent
    
    @staticmethod
    def williams_r(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        """Williams %R"""
        highest_high = high.rolling(window=period).max()
        lowest_low = low.rolling(window=period).min()
        
        williams_r = -100 * ((highest_high - close) / (highest_high - lowest_low))
        
        return williams_r
    
    @staticmethod
    def cci(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 20) -> pd.Series:
        """Commodity Channel Index"""
        typical_price = (high + low + close) / 3
        sma_tp = typical_price.rolling(window=period).mean()
        mean_deviation = typical_price.rolling(window=period).apply(
            lambda x: np.mean(np.abs(x - np.mean(x)))
        )
        
        cci = (typical_price - sma_tp) / (0.015 * mean_deviation)
        
        return cci
    
    @staticmethod
    def obv(close: pd.Series, volume: pd.Series) -> pd.Series:
        """On Balance Volume"""
        price_change = close.diff()
        obv_values = []
        obv = 0
        
        for i in range(len(price_change)):
            if pd.isna(price_change.iloc[i]):
                obv_values.append(obv)
            elif price_change.iloc[i] > 0:
                obv += volume.iloc[i]
                obv_values.append(obv)
            elif price_change.iloc[i] < 0:
                obv -= volume.iloc[i]
                obv_values.append(obv)
            else:
                obv_values.append(obv)
        
        return pd.Series(obv_values, index=close.index)
    
    @staticmethod
    def vwap(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series) -> pd.Series:
        """Volume Weighted Average Price"""
        typical_price = (high + low + close) / 3
        return (typical_price * volume).cumsum() / volume.cumsum()
    
    @staticmethod
    def fibonacci_retracement(high_price: float, low_price: float) -> dict:
        """Fibonacci retracement levels"""
        diff = high_price - low_price
        
        return {
            'level_0': high_price,
            'level_23_6': high_price - 0.236 * diff,
            'level_38_2': high_price - 0.382 * diff,
            'level_50': high_price - 0.5 * diff,
            'level_61_8': high_price - 0.618 * diff,
            'level_100': low_price
        }
    
    @staticmethod
    def pivot_points(high: float, low: float, close: float) -> dict:
        """Pivot points and support/resistance levels"""
        pivot = (high + low + close) / 3
        
        return {
            'pivot': pivot,
            'resistance_1': 2 * pivot - low,
            'support_1': 2 * pivot - high,
            'resistance_2': pivot + (high - low),
            'support_2': pivot - (high - low),
            'resistance_3': high + 2 * (pivot - low),
            'support_3': low - 2 * (high - pivot)
        }
    
    @staticmethod
    def ichimoku_cloud(high: pd.Series, low: pd.Series, close: pd.Series) -> dict:
        """Ichimoku Cloud indicator"""
        # Conversion Line (Tenkan-sen)
        conversion_line = (high.rolling(9).max() + low.rolling(9).min()) / 2
        
        # Base Line (Kijun-sen)
        base_line = (high.rolling(26).max() + low.rolling(26).min()) / 2
        
        # Leading Span A (Senkou Span A)
        leading_span_a = ((conversion_line + base_line) / 2).shift(26)
        
        # Leading Span B (Senkou Span B)
        leading_span_b = ((high.rolling(52).max() + low.rolling(52).min()) / 2).shift(26)
        
        # Lagging Span (Chikou Span)
        lagging_span = close.shift(-26)
        
        return {
            'conversion_line': conversion_line,
            'base_line': base_line,
            'leading_span_a': leading_span_a,
            'leading_span_b': leading_span_b,
            'lagging_span': lagging_span
        }
    
    @staticmethod
    def add_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
        """Add all technical indicators to DataFrame"""
        # Price indicators
        df['sma_20'] = TechnicalIndicators.sma(df['close'], 20)
        df['sma_50'] = TechnicalIndicators.sma(df['close'], 50)
        df['ema_12'] = TechnicalIndicators.ema(df['close'], 12)
        df['ema_26'] = TechnicalIndicators.ema(df['close'], 26)
        
        # Momentum indicators
        df['rsi'] = TechnicalIndicators.rsi(df['close'])
        macd, signal, hist = TechnicalIndicators.macd(df['close'])
        df['macd'] = macd
        df['macd_signal'] = signal
        df['macd_histogram'] = hist
        
        # Volatility indicators
        upper, middle, lower = TechnicalIndicators.bollinger_bands(df['close'])
        df['bb_upper'] = upper
        df['bb_middle'] = middle
        df['bb_lower'] = lower
        df['atr'] = TechnicalIndicators.atr(df['high'], df['low'], df['close'])
        
        # Volume indicators
        df['obv'] = TechnicalIndicators.obv(df['close'], df['volume'])
        df['vwap'] = TechnicalIndicators.vwap(df['high'], df['low'], df['close'], df['volume'])
        
        # Oscillators
        stoch_k, stoch_d = TechnicalIndicators.stochastic(df['high'], df['low'], df['close'])
        df['stoch_k'] = stoch_k
        df['stoch_d'] = stoch_d
        df['williams_r'] = TechnicalIndicators.williams_r(df['high'], df['low'], df['close'])
        df['cci'] = TechnicalIndicators.cci(df['high'], df['low'], df['close'])
        
        # Trend indicators
        ichimoku = TechnicalIndicators.ichimoku_cloud(df['high'], df['low'], df['close'])
        df['ichimoku_conversion'] = ichimoku['conversion_line']
        df['ichimoku_base'] = ichimoku['base_line']
        df['ichimoku_span_a'] = ichimoku['leading_span_a']
        df['ichimoku_span_b'] = ichimoku['leading_span_b']
        
        return df