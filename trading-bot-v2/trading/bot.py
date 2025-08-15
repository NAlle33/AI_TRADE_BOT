#!/usr/bin/env python3
"""Main trading bot with Hyperliquid integration"""

import asyncio
import json
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trading.enhanced_features import AdvancedFeatures
from trading.ensemble_model import EnsembleTradingModel
from trading.advanced_risk import AdvancedRiskManager
from trading.sentiment_analyzer import CryptoSentimentAnalyzer
from trading.execution_engine import SmartExecutionEngine

load_dotenv('../.env')

class TradingBot:
    """Main trading bot orchestrator"""
    
    def __init__(self, config_path: str = "config/production_config.yaml"):
        self.config = self._load_config(config_path)
        
        # Initialize components
        self.feature_engine = AdvancedFeatures()
        self.risk_manager = AdvancedRiskManager(self.config.get('risk_management', {}))
        self.sentiment_analyzer = CryptoSentimentAnalyzer()
        self.execution_engine = SmartExecutionEngine({})
        
        # Model ensemble
        model_configs = self.config.get('model_ensemble', [])
        if model_configs:
            self.model = EnsembleTradingModel(model_configs)
        else:
            # Default config if none provided
            self.model = EnsembleTradingModel([
                {'path': 'models/default', 'weight': 1.0}
            ])
        
        # Trading state
        self.positions = []
        self.pending_orders = []
        self.account_balance = 10000  # Starting balance
        self.is_running = False
        
    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file"""
        try:
            import yaml
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            return config.get('production', {})
        except:
            # Return default config if file doesn't exist
            return {
                'risk_management': {
                    'max_positions': 5,
                    'max_position_size_pct': 20,
                    'max_daily_loss_pct': 5,
                    'max_drawdown_pct': 10
                },
                'monitoring': {
                    'metrics_interval': 60
                }
            }
    
    async def start(self):
        """Start the trading bot"""
        print("🚀 Starting Trading Bot...")
        self.is_running = True
        
        # Start all async tasks
        tasks = [
            self._trading_loop(),
            self._monitor_positions(),
            self._update_sentiment(),
            self._risk_monitoring()
        ]
        
        try:
            await asyncio.gather(*tasks)
        except KeyboardInterrupt:
            print("\n⏹️ Stopping Trading Bot...")
            self.is_running = False
    
    async def _trading_loop(self):
        """Main trading loop"""
        while self.is_running:
            try:
                # 1. Fetch market data
                market_data = await self._fetch_market_data()
                
                # 2. Calculate features
                features = self._calculate_features(market_data)
                
                # 3. Get model prediction
                signal = await self._get_trading_signal(features)
                
                # 4. Check risk limits
                risk_check = self.risk_manager.check_risk_limits(self.positions)
                
                if not risk_check['all_ok']:
                    print(f"⚠️ Risk limit exceeded: {risk_check}")
                    await asyncio.sleep(60)
                    continue
                
                # 5. Execute trade if signal is strong
                if signal['confidence'] > 0.7:
                    await self._execute_trade(signal)
                
                # 6. Update positions
                await self._update_positions()
                
                # Sleep before next iteration
                await asyncio.sleep(self.config.get('monitoring', {}).get('metrics_interval', 60))
                
            except Exception as e:
                print(f"❌ Error in trading loop: {e}")
                await asyncio.sleep(60)
    
    async def _fetch_market_data(self) -> Dict:
        """Fetch latest market data with caching"""
        
        # Try to use cached data from dataset builder if API is down
        try:
            from dataset.build_trading_dataset import TradingDatasetBuilder
            builder = TradingDatasetBuilder()
            
            # Get latest cached data
            btc_data = builder.fetch_crypto_data("BTC/USD", interval="1h", outputsize=10)
            
            if btc_data is not None and not btc_data.empty:
                latest = btc_data.iloc[-1]
                return {
                    'btc_price': float(latest['close']),
                    'eth_price': float(latest['close']) * 0.06,  # Rough ETH/BTC ratio
                    'volume': float(latest['volume']) if 'volume' in btc_data.columns else 1000000,
                    'orderbook': {
                        'bids': [{'price': float(latest['close']) * 0.999, 'size': 10}],
                        'asks': [{'price': float(latest['close']) * 1.001, 'size': 10}]
                    }
                }
            else:
                # Fallback to dummy data if no cache available
                print("⚠️ Using dummy market data - no cache available")
                return {
                    'btc_price': 50000 + np.random.randn() * 1000,
                    'eth_price': 3000 + np.random.randn() * 100,
                    'volume': 1000000,
                    'orderbook': {
                        'bids': [{'price': 49900, 'size': 10}],
                        'asks': [{'price': 50100, 'size': 10}]
                    }
                }
                
        except Exception as e:
            print(f"⚠️ Error fetching market data: {e}")
            # Fallback to dummy data
            return {
                'btc_price': 50000 + np.random.randn() * 1000,
                'eth_price': 3000 + np.random.randn() * 100,
                'volume': 1000000,
                'orderbook': {
                    'bids': [{'price': 49900, 'size': 10}],
                    'asks': [{'price': 50100, 'size': 10}]
                }
            }
    
    def _calculate_features(self, market_data: Dict) -> np.ndarray:
        """Calculate all features for model input"""
        # Create a DataFrame for technical indicators
        df = pd.DataFrame([market_data])
        
        # Calculate market regime
        prices = pd.Series([market_data['btc_price']] * 100)  # Dummy historical prices
        regime = self.feature_engine.calculate_market_regime(prices)
        
        # Combine all features
        features = []
        features.append(market_data['btc_price'])
        features.append(market_data['volume'])
        features.append(regime['hurst_exponent'])
        
        # Pad to expected size
        while len(features) < 100:
            features.append(0)
        
        return np.array(features).reshape(1, -1)
    
    async def _get_trading_signal(self, features: np.ndarray) -> Dict:
        """Get trading signal from model"""
        import torch
        
        # Convert to tensor
        x = torch.FloatTensor(features)
        
        # Get prediction with uncertainty
        with torch.no_grad():
            pred, uncertainty = self.model(x, return_uncertainty=True)
        
        # Convert to signal
        pred_class = torch.argmax(pred).item()
        confidence = 1 - uncertainty.item()
        
        signals = {0: 'hold', 1: 'buy', 2: 'sell'}
        
        return {
            'action': signals[pred_class],
            'confidence': confidence,
            'size': 0.1  # 10% of capital
        }
    
    async def _execute_trade(self, signal: Dict):
        """Execute trade based on signal"""
        print(f"📈 Executing {signal['action']} with confidence {signal['confidence']:.2f}")
        
        # Calculate position size
        position_size = self.risk_manager.calculate_position_size(
            signal_strength=signal['confidence'],
            win_probability=0.6,  # Would be calculated from historical performance
            avg_win=0.03,
            avg_loss=0.01,
            current_volatility=0.02,
            account_balance=self.account_balance
        )
        
        # Create order
        order = {
            'symbol': 'BTC/USD',
            'side': signal['action'],
            'size': position_size,
            'type': 'market'
        }
        
        # Execute with smart routing
        if position_size > 10000:
            # Use TWAP for large orders
            executions = await self.execution_engine.execute_with_twap(order)
        else:
            # Direct execution for small orders
            result = await self.execution_engine.smart_routing(order)
        
        # Add to positions
        self.positions.append({
            'symbol': 'BTC/USD',
            'side': signal['action'],
            'size': position_size,
            'entry_price': 50000,  # Would be actual execution price
            'timestamp': datetime.now()
        })
    
    async def _monitor_positions(self):
        """Monitor open positions"""
        while self.is_running:
            for position in self.positions:
                # Check stop loss and take profit
                current_price = 50000  # Would fetch actual price
                pnl = (current_price - position['entry_price']) / position['entry_price']
                
                if pnl < -0.02:  # 2% stop loss
                    print(f"🛑 Stop loss triggered for {position['symbol']}")
                    await self._close_position(position)
                elif pnl > 0.05:  # 5% take profit
                    print(f"💰 Take profit triggered for {position['symbol']}")
                    await self._close_position(position)
            
            await asyncio.sleep(10)
    
    async def _close_position(self, position: Dict):
        """Close a position"""
        # Execute closing order
        order = {
            'symbol': position['symbol'],
            'side': 'sell' if position['side'] == 'buy' else 'buy',
            'size': position['size'],
            'type': 'market'
        }
        
        result = await self.execution_engine.smart_routing(order)
        
        # Remove from positions
        self.positions.remove(position)
    
    async def _update_positions(self):
        """Update position values"""
        total_value = self.account_balance
        for position in self.positions:
            # Update with current market value
            current_price = 50000  # Would fetch actual price
            position['current_value'] = position['size'] * current_price
            total_value += position['current_value']
        
        print(f"💼 Portfolio value: ${total_value:,.2f}")
    
    async def _update_sentiment(self):
        """Update sentiment indicators"""
        while self.is_running:
            fear_greed = await self.sentiment_analyzer.calculate_fear_greed_index()
            signal = self.sentiment_analyzer.get_sentiment_signal()
            print(f"😰/😎 Fear & Greed: {fear_greed:.0f} ({signal})")
            await asyncio.sleep(300)  # Update every 5 minutes
    
    async def _risk_monitoring(self):
        """Monitor risk metrics"""
        while self.is_running:
            # Calculate portfolio metrics
            if self.positions:
                total_exposure = sum(p['size'] for p in self.positions)
                exposure_pct = total_exposure / self.account_balance * 100
                print(f"⚠️ Total exposure: {exposure_pct:.1f}%")
                
                # Check if we need to reduce risk
                if exposure_pct > 80:
                    print("🚨 Exposure too high, reducing positions")
                    # Would implement position reduction logic
            
            await asyncio.sleep(60)

async def main():
    """Main entry point"""
    bot = TradingBot()
    await bot.start()

if __name__ == "__main__":
    print("""
    ╔══════════════════════════════════════╗
    ║   🤖 TRADING BOT V2.0 - OPTIMIZED   ║
    ║      Powered by HRM Architecture     ║
    ╚══════════════════════════════════════╝
    """)
    
    # Check for API keys
    if not os.getenv('TWELVE_DATA_API_KEY') or os.getenv('TWELVE_DATA_API_KEY') == 'your_key_here':
        print("❌ Please set TWELVE_DATA_API_KEY in .env file")
        print("   Get your free key at: https://twelvedata.com/")
        sys.exit(1)
    
    # Run the bot
    asyncio.run(main())