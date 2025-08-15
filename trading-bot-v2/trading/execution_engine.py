# execution_engine.py
import asyncio
from typing import Dict, List, Optional
import numpy as np

class SmartExecutionEngine:
    """Smart order execution med slippage minimering"""
    
    def __init__(self, exchange_clients: Dict):
        self.exchanges = exchange_clients
        self.order_book_depth = 20
        
    async def execute_with_twap(self, 
                               order: Dict,
                               duration_minutes: int = 5) -> List[Dict]:
        """Time-Weighted Average Price execution"""
        
        total_size = order['size']
        num_slices = duration_minutes * 2  # Var 30:e sekund
        slice_size = total_size / num_slices
        
        executions = []
        
        for i in range(num_slices):
            # Randomisera lite för att undvika detection
            current_size = slice_size * (1 + np.random.uniform(-0.1, 0.1))
            
            execution = await self._execute_slice(
                {**order, 'size': current_size}
            )
            executions.append(execution)
            
            # Vänta med lite randomisering
            await asyncio.sleep(30 + np.random.uniform(-5, 5))
        
        return executions
    
    async def execute_with_iceberg(self,
                                  order: Dict,
                                  visible_percentage: float = 0.1) -> Dict:
        """Iceberg order för stora trades"""
        
        total_size = order['size']
        visible_size = total_size * visible_percentage
        hidden_size = total_size - visible_size
        
        # Placera synlig del
        visible_order = {**order, 'size': visible_size}
        result = await self._place_order(visible_order)
        
        # Fyll på när synlig del fylls
        while hidden_size > 0:
            if result['filled'] >= visible_size * 0.8:  # 80% fylld
                refill_size = min(visible_size, hidden_size)
                refill_order = {**order, 'size': refill_size}
                
                result = await self._place_order(refill_order)
                hidden_size -= refill_size
            
            await asyncio.sleep(1)
        
        return result
    
    async def smart_routing(self, order: Dict) -> Dict:
        """Route order till bästa exchange"""
        
        best_price = float('inf') if order['side'] == 'buy' else 0
        best_exchange = None
        
        # Kolla alla exchanges
        for name, client in self.exchanges.items():
            orderbook = await client.get_orderbook(order['symbol'])
            
            if order['side'] == 'buy':
                price = orderbook['asks'][0]['price']
                if price < best_price:
                    best_price = price
                    best_exchange = name
            else:
                price = orderbook['bids'][0]['price']
                if price > best_price:
                    best_price = price
                    best_exchange = name
        
        # Execute på bästa exchange
        return await self.exchanges[best_exchange].place_order(order)
    
    def calculate_slippage_estimate(self, 
                                   orderbook: Dict,
                                   size: float,
                                   side: str) -> float:
        """Estimera slippage för order"""
        
        levels = orderbook['asks'] if side == 'buy' else orderbook['bids']
        
        remaining_size = size
        total_cost = 0
        
        for level in levels:
            level_size = min(remaining_size, level['size'])
            total_cost += level_size * level['price']
            remaining_size -= level_size
            
            if remaining_size <= 0:
                break
        
        avg_price = total_cost / size if size > 0 else 0
        best_price = levels[0]['price'] if levels else 0
        
        slippage = abs(avg_price - best_price) / best_price if best_price > 0 else 0
        
        return slippage
    
    async def _execute_slice(self, order: Dict) -> Dict:
        """Execute a single order slice"""
        # Placeholder implementation
        return {
            'order_id': np.random.randint(100000, 999999),
            'filled': order['size'],
            'price': order.get('price', 50000),
            'status': 'filled'
        }
    
    async def _place_order(self, order: Dict) -> Dict:
        """Place an order on exchange"""
        # Placeholder implementation
        return {
            'order_id': np.random.randint(100000, 999999),
            'filled': order['size'],
            'price': order.get('price', 50000),
            'status': 'filled'
        }