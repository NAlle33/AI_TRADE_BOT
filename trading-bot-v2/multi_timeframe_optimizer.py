#!/usr/bin/env python3
"""Comprehensive multi-timeframe trading optimization"""

import os
import sys
import time
import pickle
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from datetime import datetime, timedelta
import optuna
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

class MultiTimeframeDatasetBuilder:
    def __init__(self, cache_dir="dataset/historical_cache"):
        self.cache_dir = cache_dir
        
    def load_timeframe_data(self, symbol, timeframe, min_year_data=True):
        """Load data for specific symbol and timeframe"""
        cache_file = os.path.join(self.cache_dir, f"{symbol}_{timeframe}.pkl")
        
        if not os.path.exists(cache_file):
            print(f"❌ No data for {symbol} {timeframe}")
            return None
            
        try:
            with open(cache_file, 'rb') as f:
                cache_data = pickle.load(f)
                
            df = cache_data['data']
            
            # Filter to last year if requested
            if min_year_data:
                one_year_ago = datetime.now() - timedelta(days=365)
                if df.index.min() > one_year_ago:
                    print(f"⚠️ {symbol} {timeframe} has insufficient history")
                    return None
                    
                # Filter to last year
                df = df[df.index >= one_year_ago]
                
            if len(df) < 100:
                print(f"⚠️ {symbol} {timeframe} has insufficient data ({len(df)} rows)")
                return None
                
            print(f"✅ {symbol} {timeframe}: {len(df)} rows from {df.index.min().date()} to {df.index.max().date()}")
            return df
            
        except Exception as e:
            print(f"❌ Error loading {symbol} {timeframe}: {e}")
            return None
    
    def add_technical_indicators(self, df):
        """Add technical indicators"""
        # Simple indicators that don't require TA-Lib
        df = df.copy()
        
        # Moving averages
        df['sma_20'] = df['close'].rolling(20).mean()
        df['sma_50'] = df['close'].rolling(50).mean()
        df['ema_12'] = df['close'].ewm(span=12).mean()
        df['ema_26'] = df['close'].ewm(span=26).mean()
        
        # Price momentum
        df['roc_5'] = df['close'].pct_change(5)
        df['roc_10'] = df['close'].pct_change(10)
        
        # Volatility
        df['volatility'] = df['close'].rolling(20).std()
        
        # Volume indicators (if available)
        if 'volume' in df.columns:
            df['volume_sma'] = df['volume'].rolling(20).mean()
            df['volume_ratio'] = df['volume'] / df['volume_sma']
        else:
            # Use price-based volume proxy
            df['price_change'] = df['close'].pct_change().abs()
            df['volume_proxy'] = df['price_change'].rolling(20).mean()
        
        # Price position
        df['price_position'] = (df['close'] - df['low'].rolling(20).min()) / (df['high'].rolling(20).max() - df['low'].rolling(20).min())
        
        # Bollinger Bands
        bb_period = 20
        bb_std = 2
        df['bb_middle'] = df['close'].rolling(bb_period).mean()
        bb_std_val = df['close'].rolling(bb_period).std()
        df['bb_upper'] = df['bb_middle'] + (bb_std_val * bb_std)
        df['bb_lower'] = df['bb_middle'] - (bb_std_val * bb_std)
        df['bb_position'] = (df['close'] - df['bb_lower']) / (df['bb_upper'] - df['bb_lower'])
        
        return df
    
    def create_labels(self, df, lookahead=5, threshold=0.02):
        """Create trading labels"""
        df = df.copy()
        df['future_return'] = df['close'].shift(-lookahead) / df['close'] - 1
        
        # Create labels
        df['label'] = 1  # Hold
        df.loc[df['future_return'] > threshold, 'label'] = 2  # Buy
        df.loc[df['future_return'] < -threshold, 'label'] = 0  # Sell
        
        return df
    
    def create_sequences(self, df, sequence_length=50):
        """Create sequences for model training"""
        # Select features (exclude labels and future returns)
        feature_cols = [col for col in df.columns 
                       if col not in ['label', 'future_return']]
        
        # Remove rows with NaN
        df_clean = df.dropna()
        
        if len(df_clean) < sequence_length + 10:
            return None, None, None
            
        sequences = []
        labels = []
        
        for i in range(sequence_length, len(df_clean) - 5):
            seq = df_clean[feature_cols].iloc[i-sequence_length:i].values
            label = df_clean['label'].iloc[i]
            
            if not np.isnan(seq).any() and not np.isnan(label):
                sequences.append(seq)
                labels.append(label)
                
        sequences = np.array(sequences)
        labels = np.array(labels)
        
        return sequences, labels, feature_cols
    
    def build_dataset(self, symbol, timeframe, sequence_length=50):
        """Build complete dataset for symbol/timeframe combination"""
        print(f"\n🔄 Building dataset for {symbol} {timeframe}")
        
        # Load data
        df = self.load_timeframe_data(symbol, timeframe)
        if df is None:
            return None
            
        # Add indicators
        df = self.add_technical_indicators(df)
        
        # Create labels
        df = self.create_labels(df)
        
        # Create sequences
        sequences, labels, feature_names = self.create_sequences(df, sequence_length)
        
        if sequences is None:
            print(f"❌ Failed to create sequences for {symbol} {timeframe}")
            return None
            
        print(f"✅ Created {len(sequences)} sequences with {sequences.shape[2]} features")
        
        # Split data
        n = len(sequences)
        train_end = int(n * 0.7)
        val_end = int(n * 0.85)
        
        result = {
            'symbol': symbol,
            'timeframe': timeframe,
            'train_X': sequences[:train_end],
            'train_y': labels[:train_end],
            'val_X': sequences[train_end:val_end],
            'val_y': labels[train_end:val_end],
            'test_X': sequences[val_end:],
            'test_y': labels[val_end:],
            'features': feature_names,
            'sequence_length': sequence_length
        }
        
        return result

class TradingModel(nn.Module):
    def __init__(self, input_size, hidden_size=256, num_layers=3, dropout=0.3):
        super().__init__()
        
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0,
            batch_first=True
        )
        
        self.classifier = nn.Sequential(
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_size // 2, 3)
        )
        
    def forward(self, x):
        lstm_out, _ = self.lstm(x)
        # Use last timestep
        last_output = lstm_out[:, -1, :]
        return self.classifier(last_output)

class MultiTimeframeOptimizer:
    def __init__(self):
        self.results = {}
        
    def objective(self, trial, dataset):
        """Optuna objective function"""
        
        # Suggest hyperparameters
        hidden_size = trial.suggest_categorical('hidden_size', [128, 256, 512])
        num_layers = trial.suggest_int('num_layers', 2, 4)
        dropout = trial.suggest_float('dropout', 0.1, 0.5)
        lr = trial.suggest_float('lr', 1e-5, 1e-3, log=True)
        batch_size = trial.suggest_categorical('batch_size', [16, 32, 64])
        
        try:
            # Create model
            input_size = dataset['train_X'].shape[2]
            model = TradingModel(input_size, hidden_size, num_layers, dropout)
            
            # Prepare data
            train_dataset = TensorDataset(
                torch.FloatTensor(dataset['train_X']),
                torch.LongTensor(dataset['train_y'])
            )
            val_dataset = TensorDataset(
                torch.FloatTensor(dataset['val_X']),
                torch.LongTensor(dataset['val_y'])
            )
            
            train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True)
            val_loader = DataLoader(val_dataset, batch_size=batch_size)
            
            # Training setup
            criterion = nn.CrossEntropyLoss()
            optimizer = torch.optim.Adam(model.parameters(), lr=lr)
            
            # Training loop (faster for optimization)
            model.train()
            for epoch in range(5):  # Reduced epochs for speed
                epoch_loss = 0
                for i, (batch_X, batch_y) in enumerate(train_loader):
                    if i > 10:  # Limit batches per epoch for speed
                        break
                    optimizer.zero_grad()
                    outputs = model(batch_X)
                    loss = criterion(outputs, batch_y)
                    loss.backward()
                    optimizer.step()
                    epoch_loss += loss.item()
            
            # Validation
            model.eval()
            val_loss = 0
            correct = 0
            total = 0
            
            with torch.no_grad():
                for batch_X, batch_y in val_loader:
                    outputs = model(batch_X)
                    loss = criterion(outputs, batch_y)
                    val_loss += loss.item()
                    
                    _, predicted = torch.max(outputs, 1)
                    total += batch_y.size(0)
                    correct += (predicted == batch_y).sum().item()
            
            accuracy = correct / total
            
            # Return negative loss (Optuna maximizes)
            return -val_loss / len(val_loader)
            
        except Exception as e:
            print(f"Trial failed: {e}")
            return -1000  # Large penalty for failed trials
    
    def optimize_timeframe(self, symbol, timeframe, n_trials=30):
        """Optimize hyperparameters for specific timeframe"""
        print(f"\n🎯 OPTIMIZING {symbol} {timeframe}")
        print("=" * 50)
        
        # Build dataset
        builder = MultiTimeframeDatasetBuilder()
        dataset = builder.build_dataset(symbol, timeframe)
        
        if dataset is None:
            print(f"❌ Skipping {symbol} {timeframe} - no data")
            return None
            
        # Create study
        study = optuna.create_study(direction='maximize')
        
        # Optimize
        study.optimize(
            lambda trial: self.objective(trial, dataset),
            n_trials=n_trials,
            timeout=180  # 3 minutes max per timeframe
        )
        
        # Results
        best_params = study.best_params
        best_score = study.best_value
        
        result = {
            'symbol': symbol,
            'timeframe': timeframe,
            'best_params': best_params,
            'best_score': best_score,
            'n_trials': len(study.trials),
            'dataset_info': {
                'train_samples': len(dataset['train_X']),
                'val_samples': len(dataset['val_X']),
                'test_samples': len(dataset['test_X']),
                'features': len(dataset['features'])
            }
        }
        
        print(f"✅ Best score: {best_score:.4f}")
        print(f"✅ Best params: {best_params}")
        
        return result
    
    def run_comprehensive_optimization(self):
        """Run optimization across all viable timeframes"""
        print("🚀 COMPREHENSIVE MULTI-TIMEFRAME OPTIMIZATION")
        print("=" * 60)
        
        # Test configurations
        test_configs = [
            ('BTC_USD', '4h'),
            ('BTC_USD', '1day'),
            ('ETH_USD', '4h'),
            ('ETH_USD', '1day'),
            ('SOL_USD', '4h'),
            ('SOL_USD', '1day'),
        ]
        
        all_results = []
        
        for symbol, timeframe in test_configs:
            result = self.optimize_timeframe(symbol, timeframe, n_trials=15)
            if result:
                all_results.append(result)
                
                # Save intermediate results
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                with open(f'optimization_results_{timestamp}.json', 'w') as f:
                    json.dump(all_results, f, indent=2, default=str)
        
        # Analyze results
        self.analyze_results(all_results)
        
        return all_results
    
    def analyze_results(self, results):
        """Analyze optimization results"""
        print("\n📊 OPTIMIZATION RESULTS ANALYSIS")
        print("=" * 60)
        
        if not results:
            print("❌ No results to analyze")
            return
            
        # Sort by performance
        results.sort(key=lambda x: x['best_score'], reverse=True)
        
        print(f"\n🏆 TOP PERFORMING CONFIGURATIONS:")
        print("-" * 60)
        
        for i, result in enumerate(results[:5], 1):
            symbol = result['symbol']
            timeframe = result['timeframe']
            score = result['best_score']
            params = result['best_params']
            
            print(f"{i}. {symbol} {timeframe:6} - Score: {score:7.4f}")
            print(f"   Params: {params}")
            print(f"   Data: {result['dataset_info']['train_samples']} train, {result['dataset_info']['test_samples']} test")
            print()
        
        # Best overall setup
        best = results[0]
        print(f"🎯 BEST OVERALL SETUP:")
        print(f"   Symbol: {best['symbol']}")
        print(f"   Timeframe: {best['timeframe']}")
        print(f"   Score: {best['best_score']:.4f}")
        print(f"   Parameters: {best['best_params']}")
        
        return best

if __name__ == "__main__":
    optimizer = MultiTimeframeOptimizer()
    results = optimizer.run_comprehensive_optimization()