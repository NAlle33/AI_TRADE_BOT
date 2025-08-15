# enhanced_features.py
import numpy as np
import pandas as pd
from scipy import stats
# import talib  # Optional - not required for core functionality

class AdvancedFeatures:
    """Sofistikerade trading features för bättre predictions"""
    
    def calculate_microstructure_features(self, orderbook_data):
        """Orderbok-baserade features"""
        features = {}
        
        # Order flow imbalance
        bid_volume = orderbook_data['bid_volume'].sum()
        ask_volume = orderbook_data['ask_volume'].sum()
        features['order_flow_imbalance'] = (bid_volume - ask_volume) / (bid_volume + ask_volume)
        
        # Bid-ask spread
        features['spread'] = orderbook_data['ask_price'][0] - orderbook_data['bid_price'][0]
        features['spread_pct'] = features['spread'] / orderbook_data['mid_price']
        
        # Order book depth imbalance
        features['depth_imbalance'] = self._calculate_depth_imbalance(orderbook_data)
        
        # Volume-weighted average price distance
        features['vwap_distance'] = (orderbook_data['price'] - orderbook_data['vwap']) / orderbook_data['vwap']
        
        return features
    
    def calculate_market_regime(self, prices, window=100):
        """Identifiera marknadsregim (trending/ranging/volatile)"""
        returns = prices.pct_change()
        
        # Hurst exponent för trend detection
        hurst = self._calculate_hurst_exponent(prices, window)
        
        # Regime classification
        if hurst > 0.6:
            regime = 'trending'
        elif hurst < 0.4:
            regime = 'mean_reverting'
        else:
            regime = 'random_walk'
        
        # Volatility regime
        vol = returns.rolling(window).std()
        vol_percentile = stats.percentileofscore(vol.dropna(), vol.iloc[-1])
        
        if vol_percentile > 80:
            vol_regime = 'high_volatility'
        elif vol_percentile < 20:
            vol_regime = 'low_volatility'
        else:
            vol_regime = 'normal_volatility'
        
        return {
            'market_regime': regime,
            'volatility_regime': vol_regime,
            'hurst_exponent': hurst
        }
    
    def calculate_cross_asset_correlations(self, btc_prices, eth_prices, sp500_prices):
        """Cross-asset korrelationer för makro-signaler"""
        
        # Rolling correlations
        btc_eth_corr = btc_prices.corr(eth_prices)
        btc_sp500_corr = btc_prices.corr(sp500_prices)
        
        # Correlation divergence
        historical_corr = btc_prices.rolling(100).corr(eth_prices).mean()
        corr_divergence = btc_eth_corr - historical_corr
        
        return {
            'btc_eth_correlation': btc_eth_corr,
            'btc_sp500_correlation': btc_sp500_corr,
            'correlation_divergence': corr_divergence
        }
    
    def calculate_smart_money_indicators(self, trades_data):
        """Identifiera 'smart money' movements"""
        
        # Large trades vs small trades
        large_trades = trades_data[trades_data['size'] > trades_data['size'].quantile(0.9)]
        small_trades = trades_data[trades_data['size'] < trades_data['size'].quantile(0.5)]
        
        # Smart money flow
        large_buy_volume = large_trades[large_trades['side'] == 'buy']['size'].sum()
        large_sell_volume = large_trades[large_trades['side'] == 'sell']['size'].sum()
        
        smart_money_flow = (large_buy_volume - large_sell_volume) / (large_buy_volume + large_sell_volume)
        
        # Whale accumulation/distribution
        whale_accumulation = large_buy_volume / large_trades['size'].sum()
        
        return {
            'smart_money_flow': smart_money_flow,
            'whale_accumulation': whale_accumulation,
            'large_vs_small_ratio': len(large_trades) / len(small_trades)
        }
    
    def _calculate_hurst_exponent(self, prices, window):
        """Beräkna Hurst exponent för trend detection"""
        lags = range(2, min(window // 2, 20))
        tau = []
        
        for lag in lags:
            price_diff = prices.diff(lag).dropna()
            tau.append(np.sqrt(np.mean(price_diff**2)))
        
        # Linear regression i log-log space
        poly = np.polyfit(np.log(lags), np.log(tau), 1)
        return poly[0]  # Hurst exponent
    
    def _calculate_depth_imbalance(self, orderbook_data):
        """Calculate order book depth imbalance"""
        # Sum bid and ask volumes at different levels
        bid_depth = orderbook_data.get('bid_volume', pd.Series([0])).sum()
        ask_depth = orderbook_data.get('ask_volume', pd.Series([0])).sum()
        
        if bid_depth + ask_depth > 0:
            return (bid_depth - ask_depth) / (bid_depth + ask_depth)
        return 0