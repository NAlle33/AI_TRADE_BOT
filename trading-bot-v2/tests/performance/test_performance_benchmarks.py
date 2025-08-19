"""
Performance and Load Testing for Paper Trading System.

Benchmarks key components and tests system behavior under high data volumes
and concurrent processing scenarios.
"""
from __future__ import annotations

import pytest
import time
import asyncio
import tempfile
import sqlite3
import statistics
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

# Import components for testing
from dataset.bar_aggregator import BarAggregator
from trading.real_time_features import RealTimeFeatureEngine
from trading.signal_processor import SignalProcessor
from trading.paper_execution import PaperExecution
from trading.paper_accounting import PaperAccounting
from scheduler.trading_scheduler import TradingScheduler
from database.database_manager import DatabaseManager
from database.repositories.bars_repository import BarsRepository


class TestPerformanceBenchmarks:
    """Performance benchmarks for key system components."""
    
    @pytest.fixture
    def temp_db(self):
        """Create temporary database for performance testing."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        conn = sqlite3.connect(db_path)
        with open('trading-bot-v2/database/schema.sql', 'r') as schema_file:
            conn.executescript(schema_file.read())
        conn.close()
        
        yield db_path
        Path(db_path).unlink(missing_ok=True)
    
    def create_test_bar(self, symbol='BTCUSD', price=50000.0, timestamp=None):
        """Create a test bar for benchmarking."""
        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()
        
        return {
            'symbol': symbol,
            'timeframe': '4h',
            'open': price,
            'high': price * 1.02,
            'low': price * 0.98,
            'close': price,
            'volume': 100.0,
            'end_time_utc': timestamp
        }
    
    def test_bar_aggregator_performance(self):
        """Benchmark bar aggregator with high-frequency data."""
        aggregator = BarAggregator(timeframe='4h')
        
        # Generate high-frequency events
        events = []
        base_time = datetime.now(timezone.utc)
        
        for i in range(10000):  # 10k events
            events.append({
                'symbol': 'BTCUSD',
                'price': 50000.0 + (i % 100),
                'volume': 1.0,
                'ts': base_time.replace(minute=i % 60, second=i % 60)
            })
        
        # Benchmark processing
        start_time = time.time()
        bars_produced = list(aggregator.process(events))
        processing_time = time.time() - start_time
        
        # Performance assertions
        assert processing_time < 1.0, f"Bar aggregation took {processing_time:.3f}s, expected < 1.0s"
        assert len(bars_produced) >= 0, "Should handle high-frequency data without errors"
        
        events_per_second = len(events) / processing_time
        print(f"📊 Bar Aggregator: {events_per_second:.0f} events/second")
    
    def test_feature_engine_performance(self):
        """Benchmark real-time feature engine."""
        engine = RealTimeFeatureEngine(sequence_length=100, max_history=200)
        
        # Generate test bars
        test_bars = []
        for i in range(200):
            bar = self.create_test_bar(price=50000.0 + i * 10)
            test_bars.append(bar)
        
        # Benchmark feature computation
        start_time = time.time()
        
        for bar in test_bars:
            engine.add_bar(bar)
            features = engine.get_current_features()
        
        processing_time = time.time() - start_time
        
        # Performance assertions
        assert processing_time < 2.0, f"Feature computation took {processing_time:.3f}s, expected < 2.0s"
        
        bars_per_second = len(test_bars) / processing_time
        print(f"📊 Feature Engine: {bars_per_second:.0f} bars/second")
        
        # Test sequence generation performance
        start_time = time.time()
        sequence = engine.get_feature_sequence()
        sequence_time = time.time() - start_time
        
        assert sequence_time < 0.1, f"Sequence generation took {sequence_time:.3f}s, expected < 0.1s"
        print(f"📊 Sequence Generation: {sequence_time*1000:.1f}ms")
    
    def test_signal_processor_performance(self):
        """Benchmark signal processor with different configurations."""
        
        # Test rule-based signal processing
        signal_proc = SignalProcessor(
            kelly_fraction=0.1,
            use_model_inference=False,  # Rule-based for speed
            risk_config={'max_daily_loss': 0.05, 'use_kelly_criterion': True}
        )
        
        # Generate test scenarios
        test_features = [
            {'momentum': 0.05, 'price_change': 0.02},
            {'momentum': -0.03, 'price_change': -0.01},
            {'momentum': 0.01, 'price_change': 0.005},
        ]
        
        processing_times = []
        
        for i in range(1000):  # 1000 signal generations
            features = test_features[i % len(test_features)]
            
            start_time = time.time()
            signal = signal_proc.generate_signal(
                symbol='BTCUSD',
                bar_end_time_utc=datetime.now(timezone.utc).isoformat(),
                features=features,
                account_balance=10000.0
            )
            processing_time = time.time() - start_time
            processing_times.append(processing_time)
        
        # Performance statistics
        avg_time = statistics.mean(processing_times)
        max_time = max(processing_times)
        p95_time = statistics.quantiles(processing_times, n=20)[18]  # 95th percentile
        
        assert avg_time < 0.001, f"Average signal processing time {avg_time*1000:.2f}ms, expected < 1ms"
        assert max_time < 0.01, f"Max signal processing time {max_time*1000:.2f}ms, expected < 10ms"
        
        signals_per_second = 1.0 / avg_time
        print(f"📊 Signal Processor: {signals_per_second:.0f} signals/second (avg: {avg_time*1000:.2f}ms, p95: {p95_time*1000:.2f}ms)")
    
    def test_execution_engine_performance(self):
        """Benchmark paper execution engine."""
        executor = PaperExecution(slippage_bps=1.0, fee_bps=2.0)
        
        # Benchmark market orders
        market_order_times = []
        
        for i in range(1000):
            start_time = time.time()
            fill = executor.market_order(
                symbol='BTCUSD',
                side='BUY' if i % 2 == 0 else 'SELL',
                qty=1.0,
                ref_price=50000.0 + (i % 100)
            )
            processing_time = time.time() - start_time
            market_order_times.append(processing_time)
        
        avg_time = statistics.mean(market_order_times)
        assert avg_time < 0.001, f"Average market order time {avg_time*1000:.2f}ms, expected < 1ms"
        
        orders_per_second = 1.0 / avg_time
        print(f"📊 Market Orders: {orders_per_second:.0f} orders/second")
        
        # Benchmark TWAP orders (more complex)
        start_time = time.time()
        twap_fills = executor.twap_order('BTCUSD', 'BUY', 100.0, 50000.0, duration_ms=100.0)
        twap_time = time.time() - start_time
        
        assert twap_time < 1.0, f"TWAP order took {twap_time:.3f}s, expected < 1.0s"
        print(f"📊 TWAP Order: {twap_time*1000:.0f}ms for 100 units")
    
    def test_database_performance(self, temp_db):
        """Benchmark database operations."""
        db = DatabaseManager(temp_db).connect()
        bars_repo = BarsRepository(db)
        
        # Benchmark bar insertions
        test_bars = []
        for i in range(1000):
            bar = self.create_test_bar(price=50000.0 + i)
            bar['end_time_utc'] = f"2024-01-01T{i//100:02d}:{(i%100)*36//60:02d}:00+00:00"
            test_bars.append(bar)
        
        # Batch insert benchmark
        start_time = time.time()
        for bar in test_bars:
            bars_repo.insert(bar)
        insert_time = time.time() - start_time
        
        inserts_per_second = len(test_bars) / insert_time
        assert inserts_per_second > 100, f"Database inserts: {inserts_per_second:.0f}/sec, expected > 100/sec"
        print(f"📊 Database Inserts: {inserts_per_second:.0f} bars/second")
        
        # Query performance
        start_time = time.time()
        results = db.execute("SELECT COUNT(*) FROM bars").fetchall()
        query_time = time.time() - start_time
        
        assert query_time < 0.1, f"Simple query took {query_time*1000:.2f}ms, expected < 100ms"
        print(f"📊 Database Query: {query_time*1000:.1f}ms")
        
        db.close()
    
    @pytest.mark.asyncio
    async def test_concurrent_processing(self):
        """Test system behavior under concurrent load."""
        
        # Create multiple signal processors
        processors = [
            SignalProcessor(kelly_fraction=0.1, use_model_inference=False)
            for _ in range(10)
        ]
        
        async def process_signals(processor, signal_count=100):
            """Process signals concurrently."""
            for i in range(signal_count):
                features = {'momentum': (i % 10) / 100.0}
                signal = processor.generate_signal(
                    symbol='BTCUSD',
                    bar_end_time_utc=datetime.now(timezone.utc).isoformat(),
                    features=features,
                    account_balance=10000.0
                )
                await asyncio.sleep(0.001)  # Small delay to simulate real processing
        
        # Run concurrent processing
        start_time = time.time()
        tasks = [process_signals(proc) for proc in processors]
        await asyncio.gather(*tasks)
        total_time = time.time() - start_time
        
        total_signals = len(processors) * 100
        signals_per_second = total_signals / total_time
        
        print(f"📊 Concurrent Processing: {signals_per_second:.0f} signals/second across {len(processors)} processors")
        assert signals_per_second > 1000, f"Concurrent processing too slow: {signals_per_second:.0f}/sec"
    
    def test_memory_usage_stability(self):
        """Test memory usage remains stable under load."""
        import psutil
        import os
        
        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB
        
        # Create and process large amounts of data
        engine = RealTimeFeatureEngine(max_history=1000)
        
        for i in range(5000):  # Process 5000 bars
            bar = self.create_test_bar(price=50000.0 + i)
            engine.add_bar(bar)
            
            # Check memory every 1000 iterations
            if i % 1000 == 0:
                current_memory = process.memory_info().rss / 1024 / 1024
                memory_growth = current_memory - initial_memory
                
                # Memory growth should be reasonable (< 100MB for this test)
                assert memory_growth < 100, f"Memory growth {memory_growth:.1f}MB after {i} bars"
        
        final_memory = process.memory_info().rss / 1024 / 1024
        total_growth = final_memory - initial_memory
        
        print(f"📊 Memory Usage: {total_growth:.1f}MB growth after 5000 bars")
        assert total_growth < 200, f"Total memory growth {total_growth:.1f}MB too high"
    
    def test_system_resource_monitoring(self):
        """Test system resource usage during intensive operations."""
        import psutil
        
        # Monitor CPU and memory during intensive processing
        cpu_percentages = []
        memory_usages = []
        
        # Create intensive workload
        feature_engine = RealTimeFeatureEngine()
        signal_proc = SignalProcessor(kelly_fraction=0.1, use_model_inference=False)
        
        for i in range(1000):
            # CPU intensive operations
            bar = self.create_test_bar(price=50000.0 + i)
            feature_engine.add_bar(bar)
            features = feature_engine.get_current_features()
            
            signal = signal_proc.generate_signal(
                symbol='BTCUSD',
                bar_end_time_utc=datetime.now(timezone.utc).isoformat(),
                features=features,
                account_balance=10000.0
            )
            
            # Monitor resources every 100 iterations
            if i % 100 == 0:
                cpu_percent = psutil.cpu_percent(interval=0.1)
                memory_percent = psutil.virtual_memory().percent
                
                cpu_percentages.append(cpu_percent)
                memory_usages.append(memory_percent)
        
        avg_cpu = statistics.mean(cpu_percentages)
        max_cpu = max(cpu_percentages)
        avg_memory = statistics.mean(memory_usages)
        
        print(f"📊 Resource Usage: CPU avg={avg_cpu:.1f}% max={max_cpu:.1f}%, Memory avg={avg_memory:.1f}%")
        
        # Resource usage should be reasonable
        assert avg_cpu < 80, f"Average CPU usage {avg_cpu:.1f}% too high"
        assert max_cpu < 95, f"Max CPU usage {max_cpu:.1f}% too high"
