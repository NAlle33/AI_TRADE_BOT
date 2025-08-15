#!/usr/bin/env python3
"""Quick test of different timeframes to identify promising setups"""

import os
import pickle
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

def quick_timeframe_analysis():
    """Quick analysis of data quality across timeframes"""
    cache_dir = "dataset/historical_cache"
    
    # Test configurations
    test_configs = [
        ('BTC_USD', '4h'),
        ('BTC_USD', '1day'),
        ('ETH_USD', '4h'), 
        ('ETH_USD', '1day'),
        ('SOL_USD', '4h'),
        ('SOL_USD', '1day'),
    ]
    
    results = []
    
    print("🔍 QUICK TIMEFRAME ANALYSIS")
    print("=" * 50)
    
    for symbol, timeframe in test_configs:
        cache_file = os.path.join(cache_dir, f"{symbol}_{timeframe}.pkl")
        
        if not os.path.exists(cache_file):
            continue
            
        try:
            with open(cache_file, 'rb') as f:
                cache_data = pickle.load(f)
                
            df = cache_data['data']
            
            # Filter to last year
            one_year_ago = datetime.now() - timedelta(days=365)
            df_year = df[df.index >= one_year_ago] if df.index.min() <= one_year_ago else df
            
            # Basic technical indicators
            df_year = df_year.copy()
            df_year['sma_20'] = df_year['close'].rolling(20).mean()
            df_year['volatility'] = df_year['close'].rolling(20).std()
            df_year['returns'] = df_year['close'].pct_change()
            
            # Remove NaN
            df_clean = df_year.dropna()
            
            if len(df_clean) < 100:
                continue
                
            # Calculate basic metrics
            total_return = (df_clean['close'].iloc[-1] / df_clean['close'].iloc[0] - 1) * 100
            volatility = df_clean['returns'].std() * np.sqrt(252 if '1day' in timeframe else 365) * 100
            sharpe_approx = (total_return / volatility) if volatility > 0 else 0
            
            # Data quality score
            data_quality = min(len(df_clean) / 1000, 1.0) * 100  # More data = better
            
            result = {
                'symbol': symbol,
                'timeframe': timeframe,
                'rows': len(df_clean),
                'start_date': df_clean.index.min().strftime('%Y-%m-%d'),
                'end_date': df_clean.index.max().strftime('%Y-%m-%d'),
                'total_return': total_return,
                'volatility': volatility,
                'sharpe_approx': sharpe_approx,
                'data_quality': data_quality
            }
            
            results.append(result)
            
            print(f"\n📊 {symbol} {timeframe}")
            print(f"   Rows: {len(df_clean)}")
            print(f"   Period: {result['start_date']} to {result['end_date']}")
            print(f"   Return: {total_return:+6.1f}%")
            print(f"   Volatility: {volatility:5.1f}%")
            print(f"   Approx Sharpe: {sharpe_approx:5.2f}")
            print(f"   Data Quality: {data_quality:5.1f}%")
            
        except Exception as e:
            print(f"❌ Error processing {symbol} {timeframe}: {e}")
    
    # Rank results
    print(f"\n🏆 RANKING BY POTENTIAL (Sharpe * Data Quality):")
    print("-" * 60)
    
    for result in results:
        result['score'] = result['sharpe_approx'] * (result['data_quality'] / 100)
    
    results.sort(key=lambda x: x['score'], reverse=True)
    
    for i, result in enumerate(results, 1):
        symbol = result['symbol']
        timeframe = result['timeframe']
        score = result['score']
        sharpe = result['sharpe_approx']
        quality = result['data_quality']
        
        print(f"{i}. {symbol} {timeframe:6} - Score: {score:6.2f} (Sharpe: {sharpe:5.2f}, Quality: {quality:5.1f}%)")
    
    print(f"\n💡 RECOMMENDATIONS:")
    top_3 = results[:3]
    for i, result in enumerate(top_3, 1):
        print(f"   {i}. {result['symbol']} {result['timeframe']} - Best combination of returns and data quality")
    
    return results

if __name__ == "__main__":
    quick_timeframe_analysis()