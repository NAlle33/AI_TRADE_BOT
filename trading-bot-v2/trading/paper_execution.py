"""
Enhanced paper execution simulator with realistic order management and execution models.
Supports TWAP/VWAP simulation, order state tracking, and advanced slippage models.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import random
import time
from enum import Enum

class OrderStatus(Enum):
    PENDING = "PENDING"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"

class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    TWAP = "TWAP"
    VWAP = "VWAP"

@dataclass
class Order:
    symbol: str
    side: str  # BUY/SELL
    qty: float
    price: Optional[float]
    order_type: OrderType = OrderType.MARKET
    status: OrderStatus = OrderStatus.PENDING
    order_id: Optional[str] = None
    created_at: Optional[datetime] = None
    filled_qty: float = 0.0
    remaining_qty: Optional[float] = None
    avg_fill_price: float = 0.0

    def __post_init__(self):
        if self.remaining_qty is None:
            self.remaining_qty = self.qty
        if self.created_at is None:
            self.created_at = datetime.now(timezone.utc)
        if self.order_id is None:
            self.order_id = f"{self.symbol}_{int(time.time() * 1000000)}"

@dataclass
class Fill:
    order: Order
    fill_price: float
    fill_qty: float
    fee: float = 0.0
    fill_id: Optional[str] = None
    timestamp: Optional[datetime] = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc)
        if self.fill_id is None:
            self.fill_id = f"fill_{int(time.time() * 1000000)}"

@dataclass
class ExecutionConfig:
    """Configuration for execution simulation parameters."""
    base_slippage_bps: float = 1.0
    fee_bps: float = 2.0
    latency_ms: float = 50.0
    volume_impact_factor: float = 0.1
    market_impact_decay: float = 0.95
    max_order_size_ratio: float = 0.1  # Max order size as ratio of typical volume
    twap_slice_duration_ms: float = 1000.0
    vwap_participation_rate: float = 0.1

class PaperExecution:
    """
    Enhanced paper execution engine with realistic order management.

    Features:
    - Multiple order types (Market, Limit, TWAP, VWAP)
    - Realistic slippage and market impact modeling
    - Order state tracking and partial fills
    - Latency simulation
    - Volume-based impact calculations
    """

    def __init__(self,
                 slippage_bps: float = 1.0,
                 fee_bps: float = 2.0,
                 config: Optional[ExecutionConfig] = None):
        """
        Initialize paper execution engine.

        Args:
            slippage_bps: Base slippage in basis points
            fee_bps: Trading fees in basis points
            config: Advanced execution configuration
        """
        self.config = config or ExecutionConfig(
            base_slippage_bps=slippage_bps,
            fee_bps=fee_bps
        )

        # Order tracking
        self.active_orders: Dict[str, Order] = {}
        self.order_history: List[Order] = []
        self.fill_history: List[Fill] = []

        # Market state simulation
        self.recent_volume: Dict[str, float] = {}
        self.market_impact: Dict[str, float] = {}

    def market_order(self, symbol: str, side: str, qty: float, ref_price: float) -> Fill:
        """
        Execute a market order with realistic slippage and impact.

        Args:
            symbol: Trading symbol
            side: BUY or SELL
            qty: Order quantity
            ref_price: Reference price for execution

        Returns:
            Fill object with execution details
        """
        order = Order(
            symbol=symbol,
            side=side.upper(),
            qty=qty,
            price=None,  # Market order has no limit price
            order_type=OrderType.MARKET
        )

        # Calculate execution price with slippage and impact
        fill_price = self._calculate_execution_price(order, ref_price)

        # Simulate latency
        if self.config.latency_ms > 0:
            time.sleep(self.config.latency_ms / 1000.0)

        # Create fill
        fill = self._execute_order(order, fill_price, qty)

        return fill

    def limit_order(self, symbol: str, side: str, qty: float, limit_price: float, ref_price: float) -> Order:
        """
        Place a limit order.

        Args:
            symbol: Trading symbol
            side: BUY or SELL
            qty: Order quantity
            limit_price: Limit price
            ref_price: Current market price

        Returns:
            Order object
        """
        order = Order(
            symbol=symbol,
            side=side.upper(),
            qty=qty,
            price=limit_price,
            order_type=OrderType.LIMIT
        )

        # Check if order can be immediately filled
        can_fill = ((side.upper() == "BUY" and ref_price <= limit_price) or
                   (side.upper() == "SELL" and ref_price >= limit_price))

        if can_fill:
            fill_price = min(limit_price, ref_price) if side.upper() == "BUY" else max(limit_price, ref_price)
            self._execute_order(order, fill_price, qty)
        else:
            order.status = OrderStatus.PENDING
            self.active_orders[order.order_id] = order

        return order

    def twap_order(self, symbol: str, side: str, qty: float, ref_price: float, duration_ms: float = None) -> List[Fill]:
        """
        Execute a TWAP (Time-Weighted Average Price) order.

        Args:
            symbol: Trading symbol
            side: BUY or SELL
            qty: Total order quantity
            ref_price: Reference price
            duration_ms: Duration to spread the order over

        Returns:
            List of fills from the TWAP execution
        """
        duration_ms = duration_ms or self.config.twap_slice_duration_ms

        order = Order(
            symbol=symbol,
            side=side.upper(),
            qty=qty,
            price=None,
            order_type=OrderType.TWAP
        )

        # Calculate number of slices (minimum 2, maximum 10)
        num_slices = max(2, min(10, int(qty / 100)))  # Rough heuristic
        slice_qty = qty / num_slices
        slice_interval = duration_ms / num_slices / 1000.0  # Convert to seconds

        fills = []
        remaining_qty = qty

        for i in range(num_slices):
            if remaining_qty <= 0:
                break

            current_slice_qty = min(slice_qty, remaining_qty)

            # Add some randomness to slice timing and pricing
            price_variance = ref_price * 0.001 * random.uniform(-1, 1)  # ±0.1% variance
            slice_price = ref_price + price_variance

            fill = self._execute_order(order, slice_price, current_slice_qty)
            fills.append(fill)

            remaining_qty -= current_slice_qty

            # Wait between slices (except for the last one)
            if i < num_slices - 1 and slice_interval > 0:
                time.sleep(slice_interval)

        return fills

    def vwap_order(self, symbol: str, side: str, qty: float, ref_price: float,
                   participation_rate: float = None) -> List[Fill]:
        """
        Execute a VWAP (Volume-Weighted Average Price) order.

        Args:
            symbol: Trading symbol
            side: BUY or SELL
            qty: Total order quantity
            ref_price: Reference price
            participation_rate: Participation rate in market volume

        Returns:
            List of fills from the VWAP execution
        """
        participation_rate = participation_rate or self.config.vwap_participation_rate

        order = Order(
            symbol=symbol,
            side=side.upper(),
            qty=qty,
            price=None,
            order_type=OrderType.VWAP
        )

        # Simulate volume-based execution
        estimated_market_volume = qty / participation_rate
        num_slices = max(3, min(15, int(estimated_market_volume / qty * 10)))

        fills = []
        remaining_qty = qty

        for i in range(num_slices):
            if remaining_qty <= 0:
                break

            # Simulate varying market volume
            volume_factor = random.uniform(0.5, 2.0)
            slice_qty = min(remaining_qty, qty / num_slices * volume_factor)

            # VWAP typically gets better prices due to volume participation
            vwap_improvement = self.config.base_slippage_bps * 0.3 / 10000.0
            if side.upper() == "BUY":
                slice_price = ref_price - vwap_improvement
            else:
                slice_price = ref_price + vwap_improvement

            fill = self._execute_order(order, slice_price, slice_qty)
            fills.append(fill)

            remaining_qty -= slice_qty

            # Small delay between slices
            time.sleep(0.1)

        return fills

    def cancel_order(self, order_id: str) -> bool:
        """
        Cancel an active order.

        Args:
            order_id: ID of the order to cancel

        Returns:
            True if order was cancelled, False if not found or already filled
        """
        if order_id in self.active_orders:
            order = self.active_orders[order_id]
            if order.status == OrderStatus.PENDING:
                order.status = OrderStatus.CANCELLED
                del self.active_orders[order_id]
                self.order_history.append(order)
                return True
        return False

    def get_order_status(self, order_id: str) -> Optional[OrderStatus]:
        """Get the status of an order."""
        if order_id in self.active_orders:
            return self.active_orders[order_id].status

        # Check order history
        for order in self.order_history:
            if order.order_id == order_id:
                return order.status

        return None

    def get_active_orders(self, symbol: Optional[str] = None) -> List[Order]:
        """Get list of active orders, optionally filtered by symbol."""
        orders = list(self.active_orders.values())
        if symbol:
            orders = [order for order in orders if order.symbol == symbol]
        return orders

    def _calculate_execution_price(self, order: Order, ref_price: float) -> float:
        """Calculate execution price including slippage and market impact."""
        # Base slippage
        base_slippage = ref_price * (self.config.base_slippage_bps / 10000.0)

        # Volume impact (larger orders have more impact)
        typical_volume = self.recent_volume.get(order.symbol, order.qty * 10)
        volume_ratio = order.qty / typical_volume
        volume_impact = ref_price * (self.config.volume_impact_factor * volume_ratio / 100.0)

        # Existing market impact decay
        existing_impact = self.market_impact.get(order.symbol, 0.0)
        existing_impact *= self.config.market_impact_decay

        # Total impact
        total_impact = base_slippage + volume_impact + existing_impact

        # Apply impact based on side
        if order.side == "BUY":
            execution_price = ref_price + total_impact
        else:
            execution_price = ref_price - total_impact

        # Update market impact
        self.market_impact[order.symbol] = total_impact

        return max(0.01, execution_price)  # Ensure positive price

    def _execute_order(self, order: Order, fill_price: float, fill_qty: float) -> Fill:
        """Execute an order and create a fill."""
        # Calculate fees
        notional = fill_price * fill_qty
        fee = notional * (self.config.fee_bps / 10000.0)

        # Create fill
        fill = Fill(
            order=order,
            fill_price=fill_price,
            fill_qty=fill_qty,
            fee=fee
        )

        # Update order
        order.filled_qty += fill_qty
        order.remaining_qty -= fill_qty
        order.avg_fill_price = ((order.avg_fill_price * (order.filled_qty - fill_qty)) +
                               (fill_price * fill_qty)) / order.filled_qty

        if order.remaining_qty <= 0:
            order.status = OrderStatus.FILLED
            if order.order_id in self.active_orders:
                del self.active_orders[order.order_id]
            self.order_history.append(order)
        else:
            order.status = OrderStatus.PARTIALLY_FILLED

        # Update volume tracking
        self.recent_volume[order.symbol] = self.recent_volume.get(order.symbol, 0) + fill_qty

        # Store fill
        self.fill_history.append(fill)

        return fill

    def get_execution_stats(self) -> Dict[str, Any]:
        """Get execution statistics."""
        if not self.fill_history:
            return {}

        total_fills = len(self.fill_history)
        total_volume = sum(fill.fill_qty for fill in self.fill_history)
        total_fees = sum(fill.fee for fill in self.fill_history)

        # Calculate average slippage
        total_slippage = 0.0
        slippage_count = 0

        for fill in self.fill_history:
            # This is a simplified slippage calculation
            # In practice, you'd need the reference price at execution time
            if hasattr(fill, 'reference_price'):
                if fill.order.side == "BUY":
                    slippage = (fill.fill_price - fill.reference_price) / fill.reference_price
                else:
                    slippage = (fill.reference_price - fill.fill_price) / fill.reference_price
                total_slippage += slippage
                slippage_count += 1

        avg_slippage = total_slippage / slippage_count if slippage_count > 0 else 0.0

        return {
            'total_fills': total_fills,
            'total_volume': total_volume,
            'total_fees': total_fees,
            'average_slippage_bps': avg_slippage * 10000,
            'active_orders': len(self.active_orders)
        }

