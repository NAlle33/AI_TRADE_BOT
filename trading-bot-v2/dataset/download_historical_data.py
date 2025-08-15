#!/usr/bin/env python3
"""Comprehensive historical data downloader for all timeframes"""

import os
import sys
import time
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import hashlib
import pickle
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

load_dotenv('../.env')

class HistoricalDataDownloader:
    def __init__(self, cache_dir="historical_cache"):
        self.api_key = os.getenv('TWELVE_DATA_API_KEY')
        self.cache_dir = cache_dir
        
        # Set cache directory relative to this file's location
        if not os.path.isabs(cache_dir):
            script_dir = os.path.dirname(os.path.abspath(__file__))
            self.cache_dir = os.path.join(script_dir, cache_dir)
            
        os.makedirs(self.cache_dir, exist_ok=True)
        
        # Initialize API client if available
        if self.api_key and self.api_key != 'your_key_here':
            from twelvedata import TDClient
            self.td = TDClient(apikey=self.api_key)
            print(f"✅ API client initialized with key: {self.api_key[:10]}...")
        else:
            self.td = None
            print("⚠️ No API key - will only manage existing cache")
        
        # Define comprehensive symbol and timeframe lists
        self.symbols = [
            # Major Cryptocurrencies
            "BTC/USD", "ETH/USD", "SOL/USD", "ADA/USD", "DOT/USD",
            "LINK/USD", "AVAX/USD", "MATIC/USD", "UNI/USD", "ATOM/USD",
            
            # Traditional Markets (for correlation analysis)
            "SPY", "QQQ", "DXY", "GLD", "TLT",
            
            # Forex (major pairs)
            "EUR/USD", "GBP/USD", "JPY/USD", "CHF/USD", "CAD/USD"
        ]
        
        self.timeframes = {
            # High frequency (recent data only)
            '1min': {'days': 7, 'max_points': 10080},     # 1 week
            '5min': {'days': 30, 'max_points': 8640},     # 1 month  
            '15min': {'days': 90, 'max_points': 8640},    # 3 months
            '30min': {'days': 180, 'max_points': 8640},   # 6 months
            
            # Medium frequency 
            '1h': {'days': 365, 'max_points': 8760},      # 1 year
            '4h': {'days': 730, 'max_points': 4380},      # 2 years
            '12h': {'days': 1095, 'max_points': 2190},    # 3 years
            
            # Daily frequency (maximum history)
            '1day': {'days': 1825, 'max_points': 1825},   # 5 years
            '1week': {'days': 3650, 'max_points': 520},   # 10 years
            '1month': {'days': 7300, 'max_points': 240},  # 20 years
        }
        
        # Rate limiting
        self.request_delay = 0.5  # 500ms between requests
        self.max_retries = 3
        
    def _get_cache_path(self, symbol, timeframe):
        """Generate cache file path"""
        safe_symbol = symbol.replace("/", "_")
        return os.path.join(self.cache_dir, f"{safe_symbol}_{timeframe}.pkl")
    
    def _is_cache_valid(self, cache_path, max_age_hours=24):
        """Check if cache is valid and recent"""
        if not os.path.exists(cache_path):
            return False
            
        try:
            cache_age = time.time() - os.path.getmtime(cache_path)
            return cache_age < (max_age_hours * 3600)
        except:
            return False
    
    def _save_to_cache(self, data, cache_path, metadata=None):
        """Save data and metadata to cache"""
        try:
            cache_data = {
                'data': data,
                'metadata': metadata or {},
                'cached_at': datetime.now().isoformat(),
                'rows': len(data) if data is not None else 0
            }
            
            with open(cache_path, 'wb') as f:
                pickle.dump(cache_data, f)
            
            file_size = os.path.getsize(cache_path) / 1024  # KB
            print(f"💾 Saved: {os.path.basename(cache_path)} ({file_size:.1f}KB, {len(data)} rows)")
            
        except Exception as e:
            print(f"❌ Cache save error: {e}")
    
    def _load_from_cache(self, cache_path):
        """Load data from cache"""
        try:
            with open(cache_path, 'rb') as f:
                cache_data = pickle.load(f)
            return cache_data
        except Exception as e:
            print(f"⚠️ Cache load error: {e}")
            return None
    
    def download_symbol_data(self, symbol, timeframe, force_refresh=False):
        """Download data for specific symbol and timeframe"""
        cache_path = self._get_cache_path(symbol, timeframe)
        
        # Check cache first (unless force refresh)
        if not force_refresh and self._is_cache_valid(cache_path):
            cached = self._load_from_cache(cache_path)
            if cached and cached['data'] is not None:
                print(f"💾 {symbol} {timeframe}: Using cache ({cached['rows']} rows)")
                return cached['data']
        
        # Download from API if available
        if self.td is None:
            print(f"❌ {symbol} {timeframe}: No API key")
            return None
            
        try:
            print(f"🌐 {symbol} {timeframe}: Downloading...")
            
            # Get timeframe config
            tf_config = self.timeframes[timeframe]
            outputsize = min(tf_config['max_points'], 5000)  # API limit
            
            # Add delay for rate limiting
            time.sleep(self.request_delay)
            
            # Download data
            ts = self.td.time_series(
                symbol=symbol,
                interval=timeframe,
                outputsize=outputsize,
                timezone="UTC"
            )
            
            df = ts.as_pandas()
            
            if df.empty:
                print(f"❌ {symbol} {timeframe}: No data returned")
                return None
            
            # Ensure proper column order and data types
            expected_columns = ['open', 'high', 'low', 'close', 'volume']
            available_columns = [col for col in expected_columns if col in df.columns]
            df = df[available_columns]
            
            # Convert to numeric
            for col in available_columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # Sort by date (oldest first)
            df = df.sort_index()
            
            # Remove any NaN rows
            df = df.dropna()
            
            # Save to cache with metadata
            metadata = {
                'symbol': symbol,
                'timeframe': timeframe,
                'start_date': df.index.min().isoformat(),
                'end_date': df.index.max().isoformat(),
                'columns': df.columns.tolist(),
                'download_date': datetime.now().isoformat()
            }
            
            self._save_to_cache(df, cache_path, metadata)
            
            print(f"✅ {symbol} {timeframe}: {len(df)} rows ({df.index.min().date()} to {df.index.max().date()})")
            return df
            
        except Exception as e:
            print(f"❌ {symbol} {timeframe}: {str(e)[:100]}...")
            
            # Try to use old cache as fallback
            cached = self._load_from_cache(cache_path)
            if cached:
                print(f"🔄 {symbol} {timeframe}: Using old cache ({cached['rows']} rows)")
                return cached['data']
            
            return None
    
    def download_all_data(self, force_refresh=False, max_workers=3):
        """Download all symbols and timeframes with threading"""
        
        print(f"🚀 Starting comprehensive data download")
        print(f"📊 Symbols: {len(self.symbols)}")
        print(f"⏰ Timeframes: {len(self.timeframes)}")
        print(f"📈 Total combinations: {len(self.symbols) * len(self.timeframes)}")
        print(f"🔄 Force refresh: {force_refresh}")
        print(f"🧵 Max workers: {max_workers}")
        print("-" * 60)
        
        start_time = time.time()
        successful_downloads = 0
        failed_downloads = 0
        cached_loads = 0
        
        # Create list of all download tasks
        tasks = []
        for symbol in self.symbols:
            for timeframe in self.timeframes:
                tasks.append((symbol, timeframe))
        
        # Process with thread pool
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_task = {
                executor.submit(self.download_symbol_data, symbol, timeframe, force_refresh): (symbol, timeframe)
                for symbol, timeframe in tasks
            }
            
            # Process completed tasks
            for future in as_completed(future_to_task):
                symbol, timeframe = future_to_task[future]
                
                try:
                    result = future.result()
                    if result is not None:
                        successful_downloads += 1
                    else:
                        failed_downloads += 1
                        
                except Exception as e:
                    print(f"❌ Thread error for {symbol} {timeframe}: {e}")
                    failed_downloads += 1
        
        # Summary
        elapsed_time = time.time() - start_time
        total_tasks = len(tasks)
        
        print("\n" + "=" * 60)
        print(f"📋 DOWNLOAD SUMMARY")
        print("=" * 60)
        print(f"✅ Successful: {successful_downloads}/{total_tasks}")
        print(f"❌ Failed: {failed_downloads}/{total_tasks}")
        print(f"⏱️ Time: {elapsed_time:.1f} seconds")
        print(f"📊 Rate: {total_tasks/elapsed_time:.1f} tasks/second")
        
        # Cache statistics
        self.show_cache_stats()
        
    def show_cache_stats(self):
        """Show comprehensive cache statistics"""
        
        cache_files = [f for f in os.listdir(self.cache_dir) if f.endswith('.pkl')]
        
        if not cache_files:
            print("📁 Cache is empty")
            return
            
        print(f"\n📁 CACHE STATISTICS")
        print("-" * 60)
        
        total_size = 0
        symbol_counts = {}
        timeframe_counts = {}
        total_rows = 0
        
        for file in cache_files:
            file_path = os.path.join(self.cache_dir, file)
            file_size = os.path.getsize(file_path)
            total_size += file_size
            
            # Parse filename
            parts = file.replace('.pkl', '').split('_')
            if len(parts) >= 2:
                symbol = '_'.join(parts[:-1])
                timeframe = parts[-1]
                
                symbol_counts[symbol] = symbol_counts.get(symbol, 0) + 1
                timeframe_counts[timeframe] = timeframe_counts.get(timeframe, 0) + 1
            
            # Load data to get row count
            try:
                cached = self._load_from_cache(file_path)
                if cached and cached.get('data') is not None:
                    total_rows += len(cached['data'])
            except:
                pass
        
        print(f"📄 Total files: {len(cache_files)}")
        print(f"💾 Total size: {total_size/1024/1024:.1f} MB")
        print(f"📊 Total rows: {total_rows:,}")
        
        print(f"\n🔤 Symbols ({len(symbol_counts)}):")
        for symbol, count in sorted(symbol_counts.items()):
            print(f"   {symbol}: {count} timeframes")
            
        print(f"\n⏰ Timeframes ({len(timeframe_counts)}):")
        for tf, count in sorted(timeframe_counts.items()):
            print(f"   {tf}: {count} symbols")
    
    def clear_cache(self):
        """Clear all cached data"""
        try:
            import shutil
            shutil.rmtree(self.cache_dir)
            os.makedirs(self.cache_dir, exist_ok=True)
            print("🗑️ Cache cleared")
        except Exception as e:
            print(f"❌ Error clearing cache: {e}")
    
    def export_to_csv(self, symbol, timeframe):
        """Export cached data to CSV"""
        cache_path = self._get_cache_path(symbol, timeframe)
        cached = self._load_from_cache(cache_path)
        
        if not cached or cached['data'] is None:
            print(f"❌ No data found for {symbol} {timeframe}")
            return
            
        df = cached['data']
        csv_path = cache_path.replace('.pkl', '.csv')
        df.to_csv(csv_path)
        
        print(f"📄 Exported {symbol} {timeframe}: {csv_path}")
        print(f"   Rows: {len(df)}, Size: {os.path.getsize(csv_path)/1024:.1f}KB")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Download comprehensive historical trading data')
    parser.add_argument('--force-refresh', action='store_true',
                       help='Force download from API (ignore cache)')
    parser.add_argument('--clear-cache', action='store_true',
                       help='Clear all cached data')
    parser.add_argument('--stats', action='store_true',
                       help='Show cache statistics')
    parser.add_argument('--symbol', type=str,
                       help='Download specific symbol only')
    parser.add_argument('--timeframe', type=str,
                       help='Download specific timeframe only')
    parser.add_argument('--export', nargs=2, metavar=('SYMBOL', 'TIMEFRAME'),
                       help='Export specific data to CSV')
    parser.add_argument('--workers', type=int, default=3,
                       help='Number of concurrent download threads (default: 3)')
    
    args = parser.parse_args()
    
    downloader = HistoricalDataDownloader()
    
    if args.clear_cache:
        downloader.clear_cache()
    
    if args.stats:
        downloader.show_cache_stats()
    
    if args.export:
        symbol, timeframe = args.export
        downloader.export_to_csv(symbol, timeframe)
    
    if not (args.clear_cache or args.stats or args.export):
        if args.symbol and args.timeframe:
            # Download specific symbol/timeframe
            downloader.download_symbol_data(args.symbol, args.timeframe, args.force_refresh)
        else:
            # Download all data
            downloader.download_all_data(args.force_refresh, args.workers)