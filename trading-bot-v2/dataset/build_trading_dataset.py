#!/usr/bin/env python3
"""Build trading dataset from Twelve Data API with intelligent caching"""

import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import hashlib
import pickle
import time
from dotenv import load_dotenv
from typing import Dict, Any, List, Optional

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

load_dotenv('../.env')

class TradingDatasetBuilder:
    def __init__(self, cache_dir="cache"):
        self.api_key = os.getenv('TWELVE_DATA_API_KEY')
        
        # Set cache directory relative to this file's location
        if not os.path.isabs(cache_dir):
            script_dir = os.path.dirname(os.path.abspath(__file__))
            self.cache_dir = os.path.join(script_dir, cache_dir)
        else:
            self.cache_dir = cache_dir
            
        self.use_cache = True
        
        # Create cache directory
        os.makedirs(self.cache_dir, exist_ok=True)
        
        # Initialize Twelve Data client only if we have API key
        if self.api_key and self.api_key != 'your_key_here':
            from twelvedata import TDClient
            self.td = TDClient(apikey=self.api_key)
        else:
            self.td = None
            print("⚠️ No API key found - will only use cached data")
        
    def _get_cache_path(self, symbol, interval, outputsize):
        """Generate cache file path"""
        # Create a unique hash for the request parameters
        cache_key = f"{symbol}_{interval}_{outputsize}_{datetime.now().strftime('%Y%m%d')}"
        cache_hash = hashlib.md5(cache_key.encode()).hexdigest()[:8]
        safe_symbol = symbol.replace("/", "_")
        return os.path.join(self.cache_dir, f"{safe_symbol}_{interval}_{cache_hash}.pkl")
    
    def _load_from_cache(self, cache_path):
        """Load data from cache if it exists and is recent"""
        if not os.path.exists(cache_path):
            return None
            
        try:
            # Check if cache is less than 1 day old
            cache_age = time.time() - os.path.getmtime(cache_path)
            if cache_age > 86400:  # 24 hours
                print("🗑️ Cache expired, will fetch new data")
                return None
            
            with open(cache_path, 'rb') as f:
                data = pickle.load(f)
            print(f"💾 Loaded from cache: {len(data)} rows")
            return data
            
        except Exception as e:
            print(f"⚠️ Cache read error: {e}")
            return None
    
    def _save_to_cache(self, data, cache_path):
        """Save data to cache"""
        try:
            with open(cache_path, 'wb') as f:
                pickle.dump(data, f)
            print(f"💾 Saved to cache: {cache_path}")
        except Exception as e:
            print(f"⚠️ Cache write error: {e}")
    
    def fetch_crypto_data(self, symbol="BTC/USD", interval="1h", outputsize=5000):
        """Fetch historical crypto data with intelligent caching"""
        print(f"📊 Fetching {symbol} data...")
        
        # Check cache first
        cache_path = self._get_cache_path(symbol, interval, outputsize)
        
        if self.use_cache:
            cached_data = self._load_from_cache(cache_path)
            if cached_data is not None:
                return cached_data
        
        # If no API client available, return None
        if self.td is None:
            print(f"❌ No API key and no cached data for {symbol}")
            return None
            
        try:
            print(f"🌐 Fetching from API...")
            # Get time series data from API
            ts = self.td.time_series(
                symbol=symbol,
                interval=interval,
                outputsize=outputsize,
                timezone="UTC"
            )
            
            df = ts.as_pandas()
            
            if df.empty:
                print(f"❌ No data returned for {symbol}")
                return None
            
            # Save to cache
            if self.use_cache:
                self._save_to_cache(df, cache_path)
                
            print(f"✅ Got {len(df)} rows for {symbol}")
            return df
            
        except Exception as e:
            print(f"❌ Error fetching {symbol}: {e}")
            
            # Try to use old cache as fallback
            cache_files = [f for f in os.listdir(self.cache_dir) 
                          if f.startswith(symbol.replace("/", "_")) and f.endswith('.pkl')]
            
            if cache_files:
                # Use the most recent cache file
                latest_cache = max(cache_files, key=lambda x: os.path.getmtime(os.path.join(self.cache_dir, x)))
                cache_path = os.path.join(self.cache_dir, latest_cache)
                print(f"🔄 Using fallback cache: {latest_cache}")
                
                try:
                    with open(cache_path, 'rb') as f:
                        return pickle.load(f)
                except Exception as cache_error:
                    print(f"❌ Fallback cache error: {cache_error}")
            
            return None
            
    def add_technical_indicators(self, df):
        """Add technical indicators to dataframe"""
        print("📈 Adding technical indicators...")
        
        # Import TA-Lib
        try:
            import talib
        except ImportError:
            print("⚠️ TA-Lib not installed, skipping indicators")
            return df
            
        # Price indicators
        df['sma_20'] = talib.SMA(df['close'], timeperiod=20)
        df['sma_50'] = talib.SMA(df['close'], timeperiod=50)
        df['ema_12'] = talib.EMA(df['close'], timeperiod=12)
        df['ema_26'] = talib.EMA(df['close'], timeperiod=26)
        
        # MACD
        df['macd'], df['macd_signal'], df['macd_hist'] = talib.MACD(
            df['close'], fastperiod=12, slowperiod=26, signalperiod=9
        )
        
        # RSI
        df['rsi'] = talib.RSI(df['close'], timeperiod=14)
        
        # Bollinger Bands
        df['bb_upper'], df['bb_middle'], df['bb_lower'] = talib.BBANDS(
            df['close'], timeperiod=20, nbdevup=2, nbdevdn=2
        )
        
        # ATR (volatility)
        df['atr'] = talib.ATR(df['high'], df['low'], df['close'], timeperiod=14)
        
        # Volume indicators
        df['obv'] = talib.OBV(df['close'], df['volume'])
        df['ad'] = talib.AD(df['high'], df['low'], df['close'], df['volume'])
        
        # Candlestick patterns
        df['doji'] = talib.CDLDOJI(df['open'], df['high'], df['low'], df['close'])
        df['hammer'] = talib.CDLHAMMER(df['open'], df['high'], df['low'], df['close'])
        df['engulfing'] = talib.CDLENGULFING(df['open'], df['high'], df['low'], df['close'])
        
        print(f"✅ Added {len([c for c in df.columns if c not in ['open', 'high', 'low', 'close', 'volume']])} indicators")
        
        return df
        
    def create_labels(self, df, lookahead=5, threshold=0.02):
        """Create trading labels (buy/sell/hold)"""
        print("🎯 Creating trading labels...")
        
        df['future_return'] = df['close'].shift(-lookahead) / df['close'] - 1
        
        # Create labels based on future returns
        df['label'] = 1  # Hold (class 1)
        df.loc[df['future_return'] > threshold, 'label'] = 2  # Buy (class 2)
        df.loc[df['future_return'] < -threshold, 'label'] = 0  # Sell (class 0)
        
        # Distribution
        print(f"Label distribution:")
        print(f"  Buy: {(df['label'] == 2).sum()} ({(df['label'] == 2).mean():.1%})")
        print(f"  Hold: {(df['label'] == 1).sum()} ({(df['label'] == 1).mean():.1%})")
        print(f"  Sell: {(df['label'] == 0).sum()} ({(df['label'] == 0).mean():.1%})")
        
        return df
        
    def create_sequences(self, df, sequence_length=100):
        """Create sequences for model training"""
        print(f"📦 Creating sequences (length={sequence_length})...")
        
        # Select features
        feature_cols = [col for col in df.columns 
                       if col not in ['label', 'future_return', 'datetime']]
        
        sequences = []
        labels = []
        
        for i in range(sequence_length, len(df) - 5):  # -5 for lookahead
            seq = df[feature_cols].iloc[i-sequence_length:i].values
            label = df['label'].iloc[i]
            
            if not np.isnan(seq).any() and not np.isnan(label):
                sequences.append(seq)
                labels.append(label)
                
        sequences = np.array(sequences)
        labels = np.array(labels)
        
        print(f"✅ Created {len(sequences)} sequences")
        print(f"   Shape: {sequences.shape}")
        
        return sequences, labels, feature_cols
        
    def save_dataset(self, sequences, labels, feature_names, output_dir="data"):
        """Save dataset to disk"""
        os.makedirs(output_dir, exist_ok=True)
        
        # Split into train/val/test
        n = len(sequences)
        train_end = int(n * 0.7)
        val_end = int(n * 0.85)
        
        train_data = {
            'sequences': sequences[:train_end],
            'labels': labels[:train_end]
        }
        val_data = {
            'sequences': sequences[train_end:val_end],
            'labels': labels[train_end:val_end]
        }
        test_data = {
            'sequences': sequences[val_end:],
            'labels': labels[val_end:]
        }
        
        # Save as numpy arrays
        np.savez_compressed(f"{output_dir}/train.npz", **train_data)
        np.savez_compressed(f"{output_dir}/val.npz", **val_data)
        np.savez_compressed(f"{output_dir}/test.npz", **test_data)
        
        # Save metadata
        metadata = {
            'feature_names': feature_names,
            'sequence_length': sequences.shape[1] if len(sequences.shape) > 1 else 0,
            'num_features': sequences.shape[2] if len(sequences.shape) > 2 else 0,
            'train_samples': len(train_data['sequences']),
            'val_samples': len(val_data['sequences']),
            'test_samples': len(test_data['sequences']),
            'created_at': datetime.now().isoformat()
        }
        
        with open(f"{output_dir}/metadata.json", 'w') as f:
            json.dump(metadata, f, indent=2)
            
        print(f"\n✅ Dataset saved to {output_dir}/")
        print(f"   Train: {metadata['train_samples']} samples")
        print(f"   Val: {metadata['val_samples']} samples")
        print(f"   Test: {metadata['test_samples']} samples")
        
    def clear_cache(self):
        """Clear all cached data"""
        if os.path.exists(self.cache_dir):
            import shutil
            shutil.rmtree(self.cache_dir)
            os.makedirs(self.cache_dir, exist_ok=True)
            print("🗑️ Cache cleared")
    
    def list_cache(self):
        """List all cached files"""
        if not os.path.exists(self.cache_dir):
            print("📁 No cache directory")
            return
            
        cache_files = [f for f in os.listdir(self.cache_dir) if f.endswith('.pkl')]
        if not cache_files:
            print("📁 Cache is empty")
            return
            
        print(f"📁 Cache contains {len(cache_files)} files:")
        for file in sorted(cache_files):
            file_path = os.path.join(self.cache_dir, file)
            size = os.path.getsize(file_path) / 1024  # KB
            age = time.time() - os.path.getmtime(file_path)
            age_hours = age / 3600
            print(f"   📄 {file} ({size:.1f}KB, {age_hours:.1f}h old)")
    
    def build_multi_asset_dataset(self, force_refresh=False):
        """Build dataset with multiple crypto assets"""
        print("\n🚀 Building Multi-Asset Trading Dataset\n")
        
        if force_refresh:
            print("🔄 Force refresh enabled - clearing cache")
            self.use_cache = False
        
        symbols = ["BTC/USD", "ETH/USD", "SOL/USD"]
        all_data = {}
        
        for symbol in symbols:
            df = self.fetch_crypto_data(symbol)
            if df is not None:
                df = self.add_technical_indicators(df)
                all_data[symbol] = df
                
        if not all_data:
            print("❌ No data available (API down and no cache)")
            return
            
        # Merge all dataframes
        print("\n🔄 Merging multi-asset data...")
        
        # Use BTC as base
        base_df = all_data["BTC/USD"].copy()
        base_df = self.create_labels(base_df)
        
        # Add correlation features from other assets
        if "ETH/USD" in all_data:
            base_df['eth_close'] = all_data["ETH/USD"]['close']
            base_df['btc_eth_corr'] = base_df['close'].rolling(20).corr(base_df['eth_close'])
            
        if "SOL/USD" in all_data:
            base_df['sol_close'] = all_data["SOL/USD"]['close']
            base_df['btc_sol_corr'] = base_df['close'].rolling(20).corr(base_df['sol_close'])
            
        # Drop NaN values
        base_df = base_df.dropna()
        
        # Create sequences
        sequences, labels, feature_names = self.create_sequences(base_df)
        
        # Save dataset
        self.save_dataset(sequences, labels, feature_names)
        
        print("\n🎉 Dataset building complete!")

    def build_realtime_dataset(self, duration_minutes: int = 60, merge_with_historical: bool = True):
        """
        Build dataset using real-time data ingestion.

        Args:
            duration_minutes: How long to collect real-time data
            merge_with_historical: Whether to merge with existing historical data
        """
        print(f"🔄 Starting real-time dataset building for {duration_minutes} minutes...")

        try:
            # Import real-time components
            from real_time_client import RealTimeClient
            from bar_aggregator import BarAggregator

            # Initialize real-time client
            if not self.api_key:
                print("❌ API key required for real-time data collection")
                return

            client = RealTimeClient(api_key=self.api_key)
            aggregator = BarAggregator(timeframe="4h")

            # Subscribe to symbols
            symbols = ["BTC/USD", "ETH/USD", "SOL/USD"]
            client.subscribe(symbols)

            print(f"📡 Collecting real-time data for {symbols}...")

            # Collect real-time bars
            realtime_bars = []
            start_time = datetime.now()

            try:
                events = client.stream()
                for bar in aggregator.process(events):
                    realtime_bars.append(bar)
                    print(f"📊 Collected bar: {bar['symbol']} at {bar['end_time_utc']}")

                    # Check if duration exceeded
                    if (datetime.now() - start_time).total_seconds() > duration_minutes * 60:
                        break

            except KeyboardInterrupt:
                print("\n⏹️ Real-time collection stopped by user")

            if not realtime_bars:
                print("⚠️ No real-time bars collected")
                return

            print(f"✅ Collected {len(realtime_bars)} real-time bars")

            # Convert to DataFrame for processing
            realtime_df = pd.DataFrame(realtime_bars)
            realtime_df['datetime'] = pd.to_datetime(realtime_df['end_time_utc'])
            realtime_df.set_index('datetime', inplace=True)

            # Merge with historical data if requested
            if merge_with_historical:
                print("🔄 Merging with historical data...")
                historical_data = self._load_historical_data(symbols)

                if historical_data is not None:
                    # Merge datasets, prioritizing real-time data for overlaps
                    merged_data = self._merge_datasets(historical_data, realtime_df)
                    print(f"✅ Merged dataset contains {len(merged_data)} total bars")
                else:
                    merged_data = realtime_df
                    print("⚠️ No historical data found, using only real-time data")
            else:
                merged_data = realtime_df

            # Process and save the dataset
            self._process_and_save_realtime_dataset(merged_data)

        except ImportError as e:
            print(f"❌ Real-time components not available: {e}")
            print("💡 Make sure you're running from the trading-bot-v2 directory")
        except Exception as e:
            print(f"❌ Error in real-time dataset building: {e}")

    def _load_historical_data(self, symbols: List[str]) -> Optional[pd.DataFrame]:
        """Load existing historical data for merging."""
        try:
            # Look for existing cached data
            historical_dfs = []

            for symbol in symbols:
                cache_files = [f for f in os.listdir(self.cache_dir)
                             if f.startswith(symbol.replace("/", "_")) and f.endswith('.pkl')]

                if cache_files:
                    # Load the most recent cache file
                    latest_file = max(cache_files, key=lambda x: os.path.getctime(os.path.join(self.cache_dir, x)))
                    cache_path = os.path.join(self.cache_dir, latest_file)

                    with open(cache_path, 'rb') as f:
                        data = pickle.load(f)
                        if isinstance(data, pd.DataFrame) and not data.empty:
                            data['symbol'] = symbol.replace("/", "")
                            historical_dfs.append(data)

            if historical_dfs:
                return pd.concat(historical_dfs, ignore_index=True)
            return None

        except Exception as e:
            print(f"⚠️ Could not load historical data: {e}")
            return None

    def _merge_datasets(self, historical_df: pd.DataFrame, realtime_df: pd.DataFrame) -> pd.DataFrame:
        """Merge historical and real-time datasets, handling overlaps."""
        try:
            # Ensure both have datetime index
            if 'datetime' not in historical_df.columns:
                historical_df.reset_index(inplace=True)
            if not isinstance(historical_df.index, pd.DatetimeIndex):
                historical_df['datetime'] = pd.to_datetime(historical_df['datetime'])
                historical_df.set_index('datetime', inplace=True)

            # Find overlap period
            hist_end = historical_df.index.max()
            realtime_start = realtime_df.index.min()

            if hist_end >= realtime_start:
                # Remove overlapping historical data (real-time takes precedence)
                historical_df = historical_df[historical_df.index < realtime_start]
                print(f"🔄 Removed {(hist_end - realtime_start).total_seconds() / 3600:.1f} hours of overlapping historical data")

            # Combine datasets
            merged_df = pd.concat([historical_df, realtime_df])
            merged_df.sort_index(inplace=True)

            return merged_df

        except Exception as e:
            print(f"⚠️ Error merging datasets: {e}")
            return realtime_df

    def _process_and_save_realtime_dataset(self, data: pd.DataFrame):
        """Process and save the real-time enhanced dataset."""
        try:
            # Add timestamp to filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"realtime_dataset_{timestamp}.pkl"
            output_path = os.path.join(self.cache_dir, output_file)

            # Save the processed dataset
            with open(output_path, 'wb') as f:
                pickle.dump(data, f)

            print(f"💾 Real-time dataset saved to: {output_path}")
            print(f"📊 Dataset contains {len(data)} bars from {data.index.min()} to {data.index.max()}")

            # Also save as CSV for easy inspection
            csv_path = output_path.replace('.pkl', '.csv')
            data.to_csv(csv_path)
            print(f"📄 CSV export saved to: {csv_path}")

        except Exception as e:
            print(f"❌ Error saving real-time dataset: {e}")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Build trading dataset with caching')
    parser.add_argument('--force-refresh', action='store_true',
                       help='Force refresh data from API (ignore cache)')
    parser.add_argument('--clear-cache', action='store_true',
                       help='Clear all cached data')
    parser.add_argument('--list-cache', action='store_true',
                       help='List cached files')
    parser.add_argument('--no-cache', action='store_true',
                       help='Disable caching for this run')
    parser.add_argument('--real-time', action='store_true',
                       help='Use real-time data ingestion mode')
    parser.add_argument('--duration-minutes', type=int, default=60,
                       help='Duration for real-time data collection (default: 60)')
    parser.add_argument('--no-merge', action='store_true',
                       help='Do not merge with historical data (real-time only)')
    
    args = parser.parse_args()
    
    builder = TradingDatasetBuilder()
    
    if args.no_cache:
        builder.use_cache = False
        
    if args.clear_cache:
        builder.clear_cache()
        
    if args.list_cache:
        builder.list_cache()
        
    if not (args.clear_cache or args.list_cache):
        if args.real_time:
            builder.build_realtime_dataset(
                duration_minutes=args.duration_minutes,
                merge_with_historical=not args.no_merge
            )
        else:
            builder.build_multi_asset_dataset(force_refresh=args.force_refresh)