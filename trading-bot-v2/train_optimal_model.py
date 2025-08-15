#!/usr/bin/env python3
"""Train the optimal model using best timeframe setup"""

import os
import pickle
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from datetime import datetime, timedelta
import json

class OptimalTradingModel(nn.Module):
    def __init__(self, input_size, hidden_size=256, num_layers=3, dropout=0.3):
        super().__init__()
        
        # LSTM backbone
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0,
            batch_first=True,
            bidirectional=True  # Bidirectional for better feature extraction
        )
        
        # Attention mechanism
        self.attention = nn.MultiheadAttention(
            embed_dim=hidden_size * 2,  # *2 for bidirectional
            num_heads=8,
            dropout=dropout,
            batch_first=True
        )
        
        # Classification head
        self.classifier = nn.Sequential(
            nn.Linear(hidden_size * 2, hidden_size),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_size // 2, 3)
        )
        
    def forward(self, x):
        # LSTM processing
        lstm_out, _ = self.lstm(x)
        
        # Self-attention
        attn_out, _ = self.attention(lstm_out, lstm_out, lstm_out)
        
        # Use last timestep with attention
        final_features = attn_out[:, -1, :]
        
        return self.classifier(final_features)

def load_and_prepare_data(symbol="BTC_USD", timeframe="4h"):
    """Load and prepare the optimal dataset"""
    print(f"📊 Loading {symbol} {timeframe} data...")
    
    cache_file = f"dataset/historical_cache/{symbol}_{timeframe}.pkl"
    
    with open(cache_file, 'rb') as f:
        cache_data = pickle.load(f)
        
    df = cache_data['data']
    
    # Filter to last year for focused training
    one_year_ago = datetime.now() - timedelta(days=365)
    df = df[df.index >= one_year_ago]
    
    print(f"✅ Loaded {len(df)} rows from {df.index.min().date()} to {df.index.max().date()}")
    
    # Add comprehensive technical indicators
    df = df.copy()
    
    # Multiple timeframe moving averages
    for period in [5, 10, 20, 50, 100]:
        df[f'sma_{period}'] = df['close'].rolling(period).mean()
        df[f'ema_{period}'] = df['close'].ewm(span=period).mean()
    
    # Price momentum indicators
    for period in [1, 3, 5, 10, 20]:
        df[f'roc_{period}'] = df['close'].pct_change(period)
    
    # Volatility indicators
    df['volatility_5'] = df['close'].rolling(5).std()
    df['volatility_20'] = df['close'].rolling(20).std()
    df['volatility_50'] = df['close'].rolling(50).std()
    
    # Price position indicators
    for period in [10, 20, 50]:
        df[f'high_{period}'] = df['high'].rolling(period).max()
        df[f'low_{period}'] = df['low'].rolling(period).min()
        df[f'position_{period}'] = (df['close'] - df[f'low_{period}']) / (df[f'high_{period}'] - df[f'low_{period}'])
    
    # Bollinger Bands
    for period in [10, 20, 50]:
        bb_middle = df['close'].rolling(period).mean()
        bb_std = df['close'].rolling(period).std()
        df[f'bb_upper_{period}'] = bb_middle + (bb_std * 2)
        df[f'bb_lower_{period}'] = bb_middle - (bb_std * 2)
        df[f'bb_position_{period}'] = (df['close'] - df[f'bb_lower_{period}']) / (df[f'bb_upper_{period}'] - df[f'bb_lower_{period}'])
    
    # RSI approximation
    for period in [7, 14, 21]:
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
        rs = gain / loss
        df[f'rsi_{period}'] = 100 - (100 / (1 + rs))
    
    # MACD
    exp1 = df['close'].ewm(span=12).mean()
    exp2 = df['close'].ewm(span=26).mean()
    df['macd'] = exp1 - exp2
    df['macd_signal'] = df['macd'].ewm(span=9).mean()
    df['macd_histogram'] = df['macd'] - df['macd_signal']
    
    # Advanced volatility
    df['true_range'] = np.maximum(df['high'] - df['low'], 
                                 np.maximum(abs(df['high'] - df['close'].shift(1)),
                                          abs(df['low'] - df['close'].shift(1))))
    df['atr_14'] = df['true_range'].rolling(14).mean()
    
    # Create labels with dynamic thresholds
    lookahead = 6  # 6 periods ahead (24 hours for 4h timeframe)
    
    # Dynamic threshold based on recent volatility
    recent_volatility = df['close'].rolling(50).std()
    dynamic_threshold = recent_volatility * 0.5  # Half of recent volatility
    
    df['future_return'] = df['close'].shift(-lookahead) / df['close'] - 1
    
    # Create labels
    df['label'] = 1  # Hold
    df.loc[df['future_return'] > dynamic_threshold, 'label'] = 2  # Buy
    df.loc[df['future_return'] < -dynamic_threshold, 'label'] = 0  # Sell
    
    print(f"📊 Label distribution:")
    label_counts = df['label'].value_counts().sort_index()
    for label, count in label_counts.items():
        label_name = ['Sell', 'Hold', 'Buy'][int(label)]
        print(f"   {label_name}: {count} ({count/len(df)*100:.1f}%)")
    
    # Create sequences
    sequence_length = 100  # 100 periods = ~400 hours for 4h timeframe
    
    # Select features
    feature_cols = [col for col in df.columns 
                   if col not in ['label', 'future_return'] and not col.startswith('high_') and not col.startswith('low_')]
    
    # Remove rows with NaN
    df_clean = df.dropna()
    
    print(f"📊 Clean data: {len(df_clean)} rows, {len(feature_cols)} features")
    
    sequences = []
    labels = []
    
    for i in range(sequence_length, len(df_clean) - lookahead):
        seq = df_clean[feature_cols].iloc[i-sequence_length:i].values
        label = df_clean['label'].iloc[i]
        
        if not np.isnan(seq).any() and not np.isnan(label):
            sequences.append(seq)
            labels.append(label)
    
    sequences = np.array(sequences, dtype=np.float32)
    labels = np.array(labels, dtype=np.int64)
    
    print(f"✅ Created {len(sequences)} sequences with shape {sequences.shape}")
    
    # Split data (time-based split)
    n = len(sequences)
    train_end = int(n * 0.7)
    val_end = int(n * 0.85)
    
    return {
        'train_X': sequences[:train_end],
        'train_y': labels[:train_end],
        'val_X': sequences[train_end:val_end],
        'val_y': labels[train_end:val_end],
        'test_X': sequences[val_end:],
        'test_y': labels[val_end:],
        'feature_names': feature_cols,
        'sequence_length': sequence_length
    }

def train_optimal_model():
    """Train the optimal model"""
    print("🚀 TRAINING OPTIMAL MODEL")
    print("=" * 50)
    
    # Load data
    dataset = load_and_prepare_data("BTC_USD", "4h")
    
    # Create model
    input_size = dataset['train_X'].shape[2]
    model = OptimalTradingModel(
        input_size=input_size,
        hidden_size=512,  # Larger model for better performance
        num_layers=3,
        dropout=0.2
    )
    
    print(f"🧠 Model: {sum(p.numel() for p in model.parameters())} parameters")
    
    # Prepare data loaders
    train_dataset = TensorDataset(
        torch.FloatTensor(dataset['train_X']),
        torch.LongTensor(dataset['train_y'])
    )
    val_dataset = TensorDataset(
        torch.FloatTensor(dataset['val_X']),
        torch.LongTensor(dataset['val_y'])
    )
    test_dataset = TensorDataset(
        torch.FloatTensor(dataset['test_X']),
        torch.LongTensor(dataset['test_y'])
    )
    
    train_loader = DataLoader(train_dataset, batch_size=32, shuffle=True)
    val_loader = DataLoader(val_dataset, batch_size=32)
    test_loader = DataLoader(test_dataset, batch_size=32)
    
    # Training setup
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.01)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=5, factor=0.5)
    
    # Training loop
    best_val_acc = 0
    history = []
    
    print(f"\n🏋️ Training for 50 epochs...")
    
    for epoch in range(50):
        # Training
        model.train()
        train_loss = 0
        train_correct = 0
        train_total = 0
        
        for batch_X, batch_y in train_loader:
            optimizer.zero_grad()
            outputs = model(batch_X)
            loss = criterion(outputs, batch_y)
            loss.backward()
            optimizer.step()
            
            train_loss += loss.item()
            _, predicted = torch.max(outputs, 1)
            train_total += batch_y.size(0)
            train_correct += (predicted == batch_y).sum().item()
        
        # Validation
        model.eval()
        val_loss = 0
        val_correct = 0
        val_total = 0
        
        with torch.no_grad():
            for batch_X, batch_y in val_loader:
                outputs = model(batch_X)
                loss = criterion(outputs, batch_y)
                val_loss += loss.item()
                
                _, predicted = torch.max(outputs, 1)
                val_total += batch_y.size(0)
                val_correct += (predicted == batch_y).sum().item()
        
        train_acc = train_correct / train_total
        val_acc = val_correct / val_total
        
        scheduler.step(val_loss)
        
        # Save best model
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), 'optimal_model_best.pt')
            print(f"💾 New best model saved! Val Acc: {val_acc:.4f}")
        
        # Log progress
        history.append({
            'epoch': epoch + 1,
            'train_loss': train_loss / len(train_loader),
            'train_acc': train_acc,
            'val_loss': val_loss / len(val_loader),
            'val_acc': val_acc,
            'lr': optimizer.param_groups[0]['lr']
        })
        
        if (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}/50: Train Acc: {train_acc:.4f}, Val Acc: {val_acc:.4f}, LR: {optimizer.param_groups[0]['lr']:.6f}")
    
    # Final evaluation
    print(f"\n📊 FINAL EVALUATION")
    print("-" * 30)
    
    # Load best model
    model.load_state_dict(torch.load('optimal_model_best.pt'))
    model.eval()
    
    # Test evaluation
    test_loss = 0
    test_correct = 0
    test_total = 0
    all_predictions = []
    all_labels = []
    
    with torch.no_grad():
        for batch_X, batch_y in test_loader:
            outputs = model(batch_X)
            loss = criterion(outputs, batch_y)
            test_loss += loss.item()
            
            _, predicted = torch.max(outputs, 1)
            test_total += batch_y.size(0)
            test_correct += (predicted == batch_y).sum().item()
            
            all_predictions.extend(predicted.cpu().numpy())
            all_labels.extend(batch_y.cpu().numpy())
    
    test_acc = test_correct / test_total
    
    print(f"✅ Best Validation Accuracy: {best_val_acc:.4f}")
    print(f"✅ Test Accuracy: {test_acc:.4f}")
    
    # Detailed performance analysis
    predictions = np.array(all_predictions)
    labels = np.array(all_labels)
    
    print(f"\n📊 Per-class performance:")
    for class_idx, class_name in enumerate(['Sell', 'Hold', 'Buy']):
        class_mask = labels == class_idx
        if class_mask.sum() > 0:
            class_acc = (predictions[class_mask] == class_idx).mean()
            print(f"   {class_name}: {class_acc:.4f} ({class_mask.sum()} samples)")
    
    # Save results
    results = {
        'best_val_accuracy': best_val_acc,
        'test_accuracy': test_acc,
        'model_config': {
            'input_size': input_size,
            'hidden_size': 512,
            'num_layers': 3,
            'dropout': 0.2
        },
        'dataset_info': {
            'symbol': 'BTC_USD',
            'timeframe': '4h',
            'train_samples': len(dataset['train_X']),
            'val_samples': len(dataset['val_X']),
            'test_samples': len(dataset['test_X']),
            'features': len(dataset['feature_names'])
        },
        'training_history': history
    }
    
    with open('optimal_model_results.json', 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\n🎉 Training complete! Results saved to optimal_model_results.json")
    
    return results

if __name__ == "__main__":
    train_optimal_model()