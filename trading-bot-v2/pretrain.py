#!/usr/bin/env python3
"""Model pretraining script for trading bot"""

import os
import sys
import argparse
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from torch.cuda.amp import autocast, GradScaler
import json
from datetime import datetime

# Add paths
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'HRM'))

class TradingDataset:
    """Dataset loader for trading data"""
    
    def __init__(self, data_path: str):
        self.data_path = data_path
        # Check if we need to use trading-bot-v2/data instead
        if not os.path.exists(data_path) and os.path.exists('trading-bot-v2/data'):
            self.data_path = 'trading-bot-v2/data'
        
    def load_data(self, split: str = 'train'):
        """Load data split (train/val/test)"""
        file_path = os.path.join(self.data_path, f'{split}.npz')
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Data file not found: {file_path}")
        
        data = np.load(file_path)
        sequences = data['sequences']
        labels = data['labels']
        
        return sequences, labels
    
    def create_dataloaders(self, batch_size: int = 32):
        """Create PyTorch DataLoaders"""
        dataloaders = {}
        
        for split in ['train', 'val', 'test']:
            try:
                sequences, labels = self.load_data(split)
                
                # Convert to tensors
                sequences_tensor = torch.FloatTensor(sequences)
                labels_tensor = torch.LongTensor(labels)
                
                # Create dataset
                dataset = TensorDataset(sequences_tensor, labels_tensor)
                dataloader = DataLoader(dataset, batch_size=batch_size, shuffle=(split == 'train'))
                
                dataloaders[split] = dataloader
                print(f"✅ {split}: {len(dataset)} samples")
                
            except FileNotFoundError:
                print(f"⚠️ {split} data not found")
        
        return dataloaders

class SimpleTradingModel(nn.Module):
    """Simple trading model (fallback if HRM not available)"""
    
    def __init__(self, input_size: int, hidden_size: int = 512, num_classes: int = 3):
        super().__init__()
        
        self.features = nn.Sequential(
            nn.Linear(input_size, hidden_size),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(hidden_size // 2, hidden_size // 4),
            nn.ReLU()
        )
        
        self.classifier = nn.Linear(hidden_size // 4, num_classes)
        
    def forward(self, x):
        if len(x.shape) == 3:
            # If input is sequences, take the last timestep
            x = x[:, -1, :]
        
        features = self.features(x)
        logits = self.classifier(features)
        
        return {'loss': None, 'logits': logits}

class TradingTrainer:
    """Training orchestrator"""
    
    def __init__(self, model, dataloaders, config):
        self.model = model
        self.dataloaders = dataloaders
        self.config = config
        
        # Training setup
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.model.to(self.device)
        
        # Optimizer and scheduler
        self.optimizer = torch.optim.AdamW(
            self.model.parameters(),
            lr=config.get('lr', 1e-4),
            weight_decay=config.get('weight_decay', 1e-5)
        )
        
        self.scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            self.optimizer, mode='min', patience=5, factor=0.5
        )
        
        # Loss function
        self.criterion = nn.CrossEntropyLoss()
        
        # Mixed precision
        self.scaler = GradScaler()
        
        # Metrics
        self.train_losses = []
        self.val_losses = []
        self.best_val_loss = float('inf')
        
    def train_epoch(self):
        """Train for one epoch"""
        self.model.train()
        total_loss = 0
        num_batches = 0
        
        for batch_idx, (sequences, labels) in enumerate(self.dataloaders['train']):
            sequences = sequences.to(self.device)
            labels = labels.to(self.device)
            
            self.optimizer.zero_grad()
            
            # Mixed precision forward
            with autocast():
                outputs = self.model(sequences)
                
                if 'loss' in outputs and outputs['loss'] is not None:
                    loss = outputs['loss']
                else:
                    loss = self.criterion(outputs['logits'], labels)
            
            # Backward pass
            self.scaler.scale(loss).backward()
            
            # Gradient clipping
            self.scaler.unscale_(self.optimizer)
            torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
            
            # Optimizer step
            self.scaler.step(self.optimizer)
            self.scaler.update()
            
            total_loss += loss.item()
            num_batches += 1
            
            if batch_idx % 100 == 0:
                print(f"  Batch {batch_idx}, Loss: {loss.item():.4f}")
        
        return total_loss / num_batches
    
    def validate(self):
        """Validate model"""
        self.model.eval()
        total_loss = 0
        correct = 0
        total = 0
        
        with torch.no_grad():
            for sequences, labels in self.dataloaders['val']:
                sequences = sequences.to(self.device)
                labels = labels.to(self.device)
                
                outputs = self.model(sequences)
                
                if 'loss' in outputs and outputs['loss'] is not None:
                    loss = outputs['loss']
                else:
                    loss = self.criterion(outputs['logits'], labels)
                
                total_loss += loss.item()
                
                # Accuracy
                _, predicted = torch.max(outputs['logits'], 1)
                total += labels.size(0)
                correct += (predicted == labels).sum().item()
        
        avg_loss = total_loss / len(self.dataloaders['val'])
        accuracy = correct / total
        
        return avg_loss, accuracy
    
    def train(self, num_epochs: int):
        """Full training loop"""
        print(f"\n🚀 Starting training for {num_epochs} epochs...")
        print(f"Device: {self.device}")
        print(f"Model parameters: {sum(p.numel() for p in self.model.parameters()):,}")
        
        for epoch in range(num_epochs):
            print(f"\nEpoch {epoch + 1}/{num_epochs}")
            print("-" * 50)
            
            # Train
            train_loss = self.train_epoch()
            self.train_losses.append(train_loss)
            
            # Validate
            val_loss, val_acc = self.validate()
            self.val_losses.append(val_loss)
            
            # Learning rate scheduling
            self.scheduler.step(val_loss)
            
            print(f"Train Loss: {train_loss:.4f}")
            print(f"Val Loss: {val_loss:.4f}, Val Acc: {val_acc:.4f}")
            
            # Save best model
            if val_loss < self.best_val_loss:
                self.best_val_loss = val_loss
                self.save_model(f"best_model_epoch_{epoch + 1}.pt")
                print(f"💾 New best model saved!")
            
            # Save checkpoint
            if (epoch + 1) % 10 == 0:
                self.save_checkpoint(epoch + 1)
    
    def save_model(self, filename: str):
        """Save model"""
        os.makedirs('checkpoints', exist_ok=True)
        torch.save(self.model.state_dict(), os.path.join('checkpoints', filename))
    
    def save_checkpoint(self, epoch: int):
        """Save training checkpoint"""
        os.makedirs('checkpoints', exist_ok=True)
        
        checkpoint = {
            'epoch': epoch,
            'model_state_dict': self.model.state_dict(),
            'optimizer_state_dict': self.optimizer.state_dict(),
            'scheduler_state_dict': self.scheduler.state_dict(),
            'train_losses': self.train_losses,
            'val_losses': self.val_losses,
            'best_val_loss': self.best_val_loss
        }
        
        torch.save(checkpoint, f'checkpoints/checkpoint_epoch_{epoch}.pt')

def load_hrm_model():
    """Try to load HRM model"""
    try:
        from models.hrm.hrm_act_v1 import HierarchicalReasoningModel_ACTV1
        
        # Default HRM config
        config = {
            'H_cycles': 3,
            'L_cycles': 4,
            'H_layers': 6,
            'L_layers': 6,
            'hidden_size': 512,
            'num_heads': 8,
            'vocab_size': 1000,  # Will be adjusted
            'max_seq_length': 100,
            'num_classes': 3  # buy, sell, hold
        }
        
        model = HierarchicalReasoningModel_ACTV1(**config)
        print("✅ Loaded HRM model")
        return model
        
    except ImportError as e:
        print(f"⚠️ Could not load HRM model: {e}")
        print("Using simple fallback model instead")
        return None

def main():
    parser = argparse.ArgumentParser(description='Train trading model')
    parser.add_argument('--data_path', type=str, default='data', help='Path to training data')
    parser.add_argument('--epochs', type=int, default=100, help='Number of epochs')
    parser.add_argument('--batch_size', type=int, default=32, help='Batch size')
    parser.add_argument('--lr', type=float, default=1e-4, help='Learning rate')
    parser.add_argument('--weight_decay', type=float, default=1e-5, help='Weight decay')
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("🤖 TRADING BOT MODEL TRAINING")
    print("=" * 60)
    
    # Load data
    print("\n📊 Loading data...")
    dataset = TradingDataset(args.data_path)
    
    try:
        dataloaders = dataset.create_dataloaders(args.batch_size)
        
        if 'train' not in dataloaders:
            print("❌ No training data found. Please run dataset/build_trading_dataset.py first")
            return
        
    except Exception as e:
        print(f"❌ Error loading data: {e}")
        print("Please run: python dataset/build_trading_dataset.py")
        return
    
    # Load model
    print("\n🧠 Loading model...")
    model = load_hrm_model()
    
    if model is None:
        # Fallback to simple model
        # Get input size from data
        sample_batch = next(iter(dataloaders['train']))
        input_size = sample_batch[0].shape[-1]
        model = SimpleTradingModel(input_size)
        print(f"✅ Created simple model with input size {input_size}")
    
    # Training config
    config = {
        'lr': args.lr,
        'weight_decay': args.weight_decay,
        'epochs': args.epochs
    }
    
    # Create trainer
    trainer = TradingTrainer(model, dataloaders, config)
    
    # Start training
    trainer.train(args.epochs)
    
    print("\n🎉 Training completed!")
    print(f"Best validation loss: {trainer.best_val_loss:.4f}")
    print(f"Model saved in checkpoints/")
    
    # Save final model
    trainer.save_model('final_model.pt')
    
    # Save training history
    history = {
        'train_losses': trainer.train_losses,
        'val_losses': trainer.val_losses,
        'config': config,
        'timestamp': datetime.now().isoformat()
    }
    
    with open('training_history.json', 'w') as f:
        json.dump(history, f, indent=2)
    
    print("📈 Training history saved to training_history.json")

if __name__ == "__main__":
    main()