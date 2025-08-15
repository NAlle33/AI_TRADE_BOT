#!/usr/bin/env python3
"""Detaljerad analys av trading-prestanda för BTC 4h setup"""

import os
import pickle
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import json

def analyze_trading_performance():
    """Analysera exakt trading-prestanda"""
    
    print("📊 TRADING PERFORMANCE ANALYSIS - BTC/USD 4H")
    print("=" * 60)
    
    # Ladda BTC 4h data
    cache_file = "dataset/historical_cache/BTC_USD_4h.pkl"
    
    with open(cache_file, 'rb') as f:
        cache_data = pickle.load(f)
        
    df = cache_data['data']
    
    # Filtrera till senaste året
    one_year_ago = datetime.now() - timedelta(days=365)
    df = df[df.index >= one_year_ago]
    
    print(f"📅 Analysperiod: {df.index.min().date()} till {df.index.max().date()}")
    print(f"📊 Total datapoints: {len(df)}")
    
    # Lägg till tekniska indikatorer (förenklad version)
    df = df.copy()
    
    # Grundläggande indikatorer
    df['sma_20'] = df['close'].rolling(20).mean()
    df['sma_50'] = df['close'].rolling(50).mean()
    df['ema_12'] = df['close'].ewm(span=12).mean()
    df['volatility'] = df['close'].rolling(20).std()
    df['roc_5'] = df['close'].pct_change(5)
    
    # Dynamic threshold baserat på procent-volatilitet
    df['returns'] = df['close'].pct_change()
    recent_volatility = df['returns'].rolling(20).std()
    dynamic_threshold = recent_volatility * 1.5  # 1.5x av procent-volatilitet som threshold
    
    # Framtida avkastning (6 perioder = 24 timmar för 4h)
    lookahead = 6
    df['future_return'] = df['close'].shift(-lookahead) / df['close'] - 1
    
    # Skapa trading-signaler
    df['signal'] = 0  # Hold
    df.loc[df['future_return'] > dynamic_threshold, 'signal'] = 1  # Buy
    df.loc[df['future_return'] < -dynamic_threshold, 'signal'] = -1  # Sell
    
    # Ta bort NaN
    df_clean = df.dropna()
    
    # Debug info
    buy_signals = (df_clean['signal'] == 1).sum()
    sell_signals = (df_clean['signal'] == -1).sum()
    hold_signals = (df_clean['signal'] == 0).sum()
    
    print(f"📊 Clean data: {len(df_clean)} punkter")
    print(f"🔍 Signaler - Buy: {buy_signals}, Sell: {sell_signals}, Hold: {hold_signals}")
    print(f"🔍 Genomsnittlig threshold: {dynamic_threshold.mean():.4f}")
    print(f"🔍 Genomsnittlig future_return: {df_clean['future_return'].mean():.4f}")
    print(f"🔍 Max future_return: {df_clean['future_return'].max():.4f}")
    print(f"🔍 Min future_return: {df_clean['future_return'].min():.4f}")
    
    # Simulera trading med realistiska parametrar
    def simulate_trading(df, initial_capital=10000, transaction_cost=0.001):
        """Simulera trading med realistisk execution"""
        
        capital = initial_capital
        position = 0  # 0 = ingen position, 1 = long, -1 = short
        trades = []
        portfolio_value = [initial_capital]
        
        for i in range(len(df)):
            current_price = df['close'].iloc[i]
            signal = df['signal'].iloc[i]
            
            # Entry logic
            if position == 0 and signal != 0:
                # Öppna position
                position_size = 0.95 * capital / current_price  # 95% av kapital, 5% cash buffer
                entry_cost = position_size * current_price * transaction_cost
                
                if signal == 1:  # Buy
                    position = position_size
                    capital -= (position_size * current_price + entry_cost)
                    trade_type = 'BUY'
                elif signal == -1:  # Sell (short)
                    position = -position_size
                    capital += (position_size * current_price - entry_cost)
                    trade_type = 'SELL'
                
                trades.append({
                    'entry_time': df.index[i],
                    'entry_price': current_price,
                    'entry_type': trade_type,
                    'position_size': abs(position),
                    'entry_cost': entry_cost
                })
            
            # Exit logic (efter 6 perioder eller vid motriktad signal)
            elif position != 0:
                should_exit = False
                exit_reason = ""
                
                # Tidsbaserad exit (6 perioder = 24h)
                if len(trades) > 0:
                    entry_time = trades[-1]['entry_time']
                    if df.index[i] >= entry_time + timedelta(hours=24):
                        should_exit = True
                        exit_reason = "TIME_EXIT"
                
                # Signal-baserad exit
                if position > 0 and signal == -1:  # Long position, sell signal
                    should_exit = True
                    exit_reason = "SIGNAL_EXIT"
                elif position < 0 and signal == 1:  # Short position, buy signal
                    should_exit = True
                    exit_reason = "SIGNAL_EXIT"
                
                if should_exit and len(trades) > 0:
                    exit_cost = abs(position) * current_price * transaction_cost
                    
                    if position > 0:  # Close long
                        capital += (position * current_price - exit_cost)
                    else:  # Close short
                        capital -= (abs(position) * current_price + exit_cost)
                    
                    # Uppdatera senaste trade
                    trades[-1].update({
                        'exit_time': df.index[i],
                        'exit_price': current_price,
                        'exit_reason': exit_reason,
                        'exit_cost': exit_cost,
                        'pnl': capital + (position * current_price if position > 0 else -abs(position) * current_price) - initial_capital,
                        'return_pct': ((capital - initial_capital) / initial_capital) * 100
                    })
                    
                    position = 0
            
            # Beräkna nuvarande portfolio-värde
            if position != 0:
                unrealized_pnl = position * current_price if position > 0 else -abs(position) * current_price
                total_value = capital + unrealized_pnl
            else:
                total_value = capital
            
            portfolio_value.append(total_value)
        
        return trades, portfolio_value, capital
    
    # Kör trading-simulering
    trades, portfolio_value, final_capital = simulate_trading(df_clean)
    
    print(f"\\n🎯 TRADING RESULTS:")
    print("-" * 40)
    
    # Grundläggande statistik
    total_trades = len([t for t in trades if 'exit_time' in t])
    winning_trades = len([t for t in trades if 'exit_time' in t and t.get('pnl', 0) > 0])
    losing_trades = total_trades - winning_trades
    
    win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
    
    print(f"💼 Total trades: {total_trades}")
    print(f"✅ Winning trades: {winning_trades}")
    print(f"❌ Losing trades: {losing_trades}")
    print(f"🎯 Win Rate: {win_rate:.1f}%")
    
    # Tidsanalys
    completed_trades = [t for t in trades if 'exit_time' in t]
    
    if completed_trades:
        # Trades per månad
        trade_dates = [t['entry_time'] for t in completed_trades]
        months = pd.to_datetime(trade_dates).to_period('M').value_counts()
        avg_trades_per_month = months.mean()
        
        print(f"📅 Trades per månad (genomsnitt): {avg_trades_per_month:.1f}")
        print(f"📅 Trades per månad (median): {months.median():.1f}")
        
        # Trade-varaktighet
        durations = []
        for trade in completed_trades:
            if 'exit_time' in trade:
                duration = trade['exit_time'] - trade['entry_time']
                durations.append(duration.total_seconds() / 3600)  # timmar
        
        if durations:
            avg_duration = np.mean(durations)
            print(f"⏱️ Genomsnittlig trade-varaktighet: {avg_duration:.1f} timmar")
    else:
        avg_trades_per_month = 0
        print(f"📅 Inga kompletta trades funna")
    
    # Avkastningsanalys
    initial_capital = 10000
    total_return = ((final_capital - initial_capital) / initial_capital) * 100
    
    # Tidsperiod för annualisering
    days_traded = (df_clean.index[-1] - df_clean.index[0]).days
    years_traded = days_traded / 365.25
    
    annual_return = ((final_capital / initial_capital) ** (1/years_traded) - 1) * 100
    
    print(f"\\n💰 RETURN ANALYSIS:")
    print("-" * 40)
    print(f"💵 Start kapital: ${initial_capital:,.0f}")
    print(f"💵 Slut kapital: ${final_capital:,.0f}")
    print(f"📈 Total return: {total_return:+.1f}%")
    print(f"📊 Annualiserad return: {annual_return:+.1f}%")
    print(f"📅 Handelsperiod: {days_traded} dagar ({years_traded:.1f} år)")
    
    # Risk-analys
    returns = pd.Series(portfolio_value).pct_change().dropna()
    volatility = returns.std() * np.sqrt(365 * 6)  # 6 datapunkter per dag för 4h
    sharpe_ratio = (annual_return / 100) / volatility if volatility > 0 else 0
    
    # Max drawdown
    portfolio_series = pd.Series(portfolio_value)
    rolling_max = portfolio_series.expanding().max()
    drawdown = (portfolio_series - rolling_max) / rolling_max
    max_drawdown = drawdown.min() * 100
    
    print(f"\\n⚠️ RISK METRICS:")
    print("-" * 40)
    print(f"📉 Max Drawdown: {max_drawdown:.1f}%")
    print(f"📊 Volatilitet: {volatility*100:.1f}%")
    print(f"🎯 Sharpe Ratio: {sharpe_ratio:.2f}")
    
    # Månatlig breakdown
    if total_trades > 0:
        print(f"\\n📊 MONTHLY BREAKDOWN:")
        print("-" * 40)
        
        monthly_data = []
        for month in months.index:
            month_trades = [t for t in completed_trades 
                           if pd.to_datetime(t['entry_time']).to_period('M') == month]
            
            if month_trades:
                month_returns = [t.get('pnl', 0) for t in month_trades if 'pnl' in t]
                monthly_data.append({
                    'month': str(month),
                    'trades': len(month_trades),
                    'total_pnl': sum(month_returns),
                    'avg_pnl': np.mean(month_returns) if month_returns else 0
                })
        
        for data in sorted(monthly_data, key=lambda x: x['month'])[-6:]:  # Senaste 6 månaderna
            print(f"  {data['month']}: {data['trades']} trades, PnL: ${data['total_pnl']:+.0f}")
    
    # Sammanfattning för användaren
    print(f"\\n🎯 SAMMANFATTNING:")
    print("=" * 60)
    print(f"🔸 Trades per månad: ~{avg_trades_per_month:.0f}")
    print(f"🔸 Win Rate: {win_rate:.1f}%")
    print(f"🔸 Årlig avkastning: {annual_return:+.1f}%")
    print(f"🔸 Max Drawdown: {max_drawdown:.1f}%")
    print(f"🔸 Sharpe Ratio: {sharpe_ratio:.2f}")
    
    # Spara resultat
    results = {
        'trading_summary': {
            'total_trades': total_trades,
            'win_rate_percent': win_rate,
            'avg_trades_per_month': avg_trades_per_month,
            'annual_return_percent': annual_return,
            'max_drawdown_percent': max_drawdown,
            'sharpe_ratio': sharpe_ratio
        },
        'performance_details': {
            'initial_capital': initial_capital,
            'final_capital': final_capital,
            'total_return_percent': total_return,
            'trading_period_days': days_traded,
            'volatility_percent': volatility * 100
        },
        'all_trades': trades
    }
    
    with open('trading_performance_results.json', 'w') as f:
        json.dump(results, f, indent=2, default=str)
    
    print(f"\\n💾 Detaljerade resultat sparade i: trading_performance_results.json")
    
    return results

if __name__ == "__main__":
    analyze_trading_performance()