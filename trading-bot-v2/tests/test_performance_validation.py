"""
Performance validation tests to ensure optimizations are effective under load.
"""
import os
import sys
import time
import threading
import concurrent.futures
import sqlite3
import psutil
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_database_connection_pool_performance():
    """Test database connection pool performance under concurrent load."""
    print("🔍 Testing database connection pool performance...")
    
    try:
        from database.connection_pool import DatabaseConnectionPool
        
        # Create test database
        test_db_path = "test_data/test_perf_pool.db"
        os.makedirs("test_data", exist_ok=True)
        
        try:
            # Initialize connection pool
            pool = DatabaseConnectionPool(test_db_path, pool_size=10, max_connections=20)
            
            # Create test table
            with pool.get_connection() as conn:
                conn.connection.execute("""
                    CREATE TABLE IF NOT EXISTS perf_test (
                        id INTEGER PRIMARY KEY,
                        data TEXT,
                        timestamp REAL
                    )
                """)
                conn.connection.commit()
            
            # Performance test function
            def worker_function(worker_id, operations=100):
                start_time = time.time()
                for i in range(operations):
                    with pool.get_connection() as conn:
                        # Insert operation
                        conn.connection.execute(
                            "INSERT INTO perf_test (data, timestamp) VALUES (?, ?)",
                            (f"worker_{worker_id}_data_{i}", time.time())
                        )
                        conn.connection.commit()
                        
                        # Read operation
                        result = conn.connection.execute(
                            "SELECT COUNT(*) FROM perf_test WHERE data LIKE ?",
                            (f"worker_{worker_id}%",)
                        ).fetchone()
                
                end_time = time.time()
                return end_time - start_time, operations
            
            # Run concurrent performance test
            num_workers = 5
            operations_per_worker = 50
            
            start_time = time.time()
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as executor:
                futures = [
                    executor.submit(worker_function, worker_id, operations_per_worker)
                    for worker_id in range(num_workers)
                ]
                
                results = [future.result() for future in concurrent.futures.as_completed(futures)]
            
            end_time = time.time()
            total_time = end_time - start_time
            
            # Calculate performance metrics
            total_operations = sum(result[1] for result in results)
            avg_worker_time = sum(result[0] for result in results) / len(results)
            operations_per_second = total_operations / total_time
            
            print(f"✅ Total operations: {total_operations}")
            print(f"✅ Total time: {total_time:.2f}s")
            print(f"✅ Average worker time: {avg_worker_time:.2f}s")
            print(f"✅ Operations per second: {operations_per_second:.1f}")
            
            # Verify data integrity
            with pool.get_connection() as conn:
                count = conn.connection.execute("SELECT COUNT(*) FROM perf_test").fetchone()[0]
                assert count == total_operations, f"Data integrity issue: {count} != {total_operations}"
            
            # Check pool statistics
            stats = pool.get_stats()
            print(f"✅ Pool stats: {stats['total_connections']} connections, {stats['total_queries']} queries")
            
            # Performance should be reasonable
            if operations_per_second > 50:  # At least 50 ops/sec
                print("✅ Database connection pool performance test passed")
                return True
            else:
                print(f"⚠️  Performance below threshold: {operations_per_second:.1f} ops/sec")
                return False
            
        finally:
            # Cleanup
            try:
                pool.shutdown()
                if os.path.exists(test_db_path):
                    os.unlink(test_db_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ Database connection pool performance test failed: {e}")
        return False

def test_memory_usage_stability():
    """Test memory usage stability under load."""
    print("🔍 Testing memory usage stability...")
    
    try:
        import gc
        
        process = psutil.Process()
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB
        
        print(f"Initial memory usage: {initial_memory:.1f} MB")
        
        # Memory stress test
        from monitoring.production_monitor import get_production_monitor
        
        monitor = get_production_monitor({
            "retention_hours": 1,
            "collection_interval": 0.1
        })
        
        monitor.start()
        
        try:
            # Simulate intensive operations
            for batch in range(10):
                # Record many metrics
                for i in range(100):
                    monitor.record_business_metric(f"test_metric_{i % 10}", float(i))
                
                # Force garbage collection
                gc.collect()
                
                # Check memory usage
                current_memory = process.memory_info().rss / 1024 / 1024
                memory_growth = current_memory - initial_memory
                
                print(f"Batch {batch + 1}: {current_memory:.1f} MB (+{memory_growth:.1f} MB)")
                
                # Memory growth should be reasonable
                if memory_growth > 100:  # More than 100MB growth
                    print(f"⚠️  High memory growth detected: {memory_growth:.1f} MB")
                    break
                
                time.sleep(0.1)  # Brief pause
            
            # Final memory check
            final_memory = process.memory_info().rss / 1024 / 1024
            total_growth = final_memory - initial_memory
            
            print(f"Final memory usage: {final_memory:.1f} MB")
            print(f"Total memory growth: {total_growth:.1f} MB")
            
            # Memory growth should be reasonable
            if total_growth < 50:  # Less than 50MB growth
                print("✅ Memory usage stability test passed")
                return True
            else:
                print(f"⚠️  Memory growth above threshold: {total_growth:.1f} MB")
                return False
            
        finally:
            monitor.stop()
            
    except Exception as e:
        print(f"❌ Memory usage stability test failed: {e}")
        return False

def test_concurrent_api_performance():
    """Test API performance under concurrent load."""
    print("🔍 Testing concurrent API performance...")
    
    try:
        # Set environment for testing
        os.environ["ENVIRONMENT"] = "testing"
        os.environ["ENABLE_DASHBOARD_AUTH"] = "false"
        os.environ["TRUSTED_HOSTS"] = "*"
        
        from dashboard.api import app
        from fastapi.testclient import TestClient
        
        client = TestClient(app)
        
        def api_worker(worker_id, requests_per_worker=20):
            """Worker function for concurrent API testing."""
            start_time = time.time()
            successful_requests = 0
            
            for i in range(requests_per_worker):
                try:
                    response = client.get("/")
                    if response.status_code == 200:
                        successful_requests += 1
                except Exception:
                    pass
            
            end_time = time.time()
            return end_time - start_time, successful_requests
        
        # Run concurrent API test
        num_workers = 5
        requests_per_worker = 10
        
        start_time = time.time()
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as executor:
            futures = [
                executor.submit(api_worker, worker_id, requests_per_worker)
                for worker_id in range(num_workers)
            ]
            
            results = [future.result() for future in concurrent.futures.as_completed(futures)]
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Calculate performance metrics
        total_requests = sum(result[1] for result in results)
        avg_worker_time = sum(result[0] for result in results) / len(results)
        requests_per_second = total_requests / total_time
        
        print(f"✅ Total successful requests: {total_requests}")
        print(f"✅ Total time: {total_time:.2f}s")
        print(f"✅ Average worker time: {avg_worker_time:.2f}s")
        print(f"✅ Requests per second: {requests_per_second:.1f}")
        
        # Performance should be reasonable
        if requests_per_second > 10:  # At least 10 requests/sec
            print("✅ Concurrent API performance test passed")
            return True
        else:
            print(f"⚠️  API performance below threshold: {requests_per_second:.1f} req/sec")
            return False
        
    except Exception as e:
        print(f"❌ Concurrent API performance test failed: {e}")
        return False

def test_monitoring_system_performance():
    """Test monitoring system performance under load."""
    print("🔍 Testing monitoring system performance...")
    
    try:
        from monitoring.production_monitor import get_production_monitor
        
        monitor = get_production_monitor({
            "retention_hours": 1,
            "collection_interval": 0.1
        })
        
        monitor.start()
        
        try:
            # Performance test for metrics recording
            start_time = time.time()
            num_metrics = 1000
            
            for i in range(num_metrics):
                monitor.record_business_metric("perf_test_metric", float(i))
                if i % 100 == 0:
                    # Get status periodically
                    status = monitor.get_system_status()
            
            end_time = time.time()
            total_time = end_time - start_time
            metrics_per_second = num_metrics / total_time
            
            print(f"✅ Recorded {num_metrics} metrics in {total_time:.2f}s")
            print(f"✅ Metrics per second: {metrics_per_second:.1f}")
            
            # Test metrics retrieval performance
            start_time = time.time()
            summary = monitor.get_metrics_summary(hours=1)
            retrieval_time = time.time() - start_time
            
            print(f"✅ Metrics retrieval time: {retrieval_time:.3f}s")
            
            # Verify metrics were recorded
            assert "perf_test_metric" in summary
            assert summary["perf_test_metric"]["count"] == num_metrics
            
            # Performance should be reasonable
            if metrics_per_second > 100 and retrieval_time < 1.0:
                print("✅ Monitoring system performance test passed")
                return True
            else:
                print(f"⚠️  Monitoring performance issues: {metrics_per_second:.1f} metrics/sec, {retrieval_time:.3f}s retrieval")
                return False
            
        finally:
            monitor.stop()
            
    except Exception as e:
        print(f"❌ Monitoring system performance test failed: {e}")
        return False

def test_system_resource_usage():
    """Test system resource usage under load."""
    print("🔍 Testing system resource usage...")
    
    try:
        import psutil
        
        # Get initial system state
        initial_cpu = psutil.cpu_percent(interval=1)
        initial_memory = psutil.virtual_memory().percent
        
        print(f"Initial CPU usage: {initial_cpu:.1f}%")
        print(f"Initial memory usage: {initial_memory:.1f}%")
        
        # Run multiple components simultaneously
        from monitoring.production_monitor import get_production_monitor
        from database.connection_pool import DatabaseConnectionPool
        
        # Start monitoring
        monitor = get_production_monitor({
            "retention_hours": 1,
            "collection_interval": 0.2
        })
        monitor.start()
        
        # Create database pool
        test_db_path = "test_data/test_resource_usage.db"
        os.makedirs("test_data", exist_ok=True)
        
        try:
            pool = DatabaseConnectionPool(test_db_path, pool_size=5)
            
            # Create test table
            with pool.get_connection() as conn:
                conn.connection.execute("CREATE TABLE test_load (id INTEGER, data TEXT)")
                conn.connection.commit()
            
            # Simulate load
            def load_worker():
                for i in range(50):
                    # Database operations
                    with pool.get_connection() as conn:
                        conn.connection.execute("INSERT INTO test_load VALUES (?, ?)", (i, f"data_{i}"))
                        conn.connection.commit()
                    
                    # Monitoring operations
                    monitor.record_business_metric("load_test", float(i))
                    
                    time.sleep(0.01)  # Small delay
            
            # Run load test
            start_time = time.time()
            
            threads = []
            for i in range(3):  # 3 concurrent workers
                thread = threading.Thread(target=load_worker)
                threads.append(thread)
                thread.start()
            
            # Monitor resource usage during load
            max_cpu = initial_cpu
            max_memory = initial_memory
            
            while any(thread.is_alive() for thread in threads):
                current_cpu = psutil.cpu_percent(interval=0.1)
                current_memory = psutil.virtual_memory().percent
                
                max_cpu = max(max_cpu, current_cpu)
                max_memory = max(max_memory, current_memory)
                
                time.sleep(0.1)
            
            # Wait for all threads to complete
            for thread in threads:
                thread.join()
            
            end_time = time.time()
            total_time = end_time - start_time
            
            print(f"✅ Load test completed in {total_time:.2f}s")
            print(f"✅ Peak CPU usage: {max_cpu:.1f}%")
            print(f"✅ Peak memory usage: {max_memory:.1f}%")
            
            # Resource usage should be reasonable
            cpu_increase = max_cpu - initial_cpu
            memory_increase = max_memory - initial_memory
            
            print(f"✅ CPU increase: {cpu_increase:.1f}%")
            print(f"✅ Memory increase: {memory_increase:.1f}%")
            
            # Should not consume excessive resources
            if cpu_increase < 50 and memory_increase < 20:
                print("✅ System resource usage test passed")
                return True
            else:
                print(f"⚠️  High resource usage: CPU +{cpu_increase:.1f}%, Memory +{memory_increase:.1f}%")
                return False
            
        finally:
            # Cleanup
            try:
                monitor.stop()
                pool.shutdown()
                if os.path.exists(test_db_path):
                    os.unlink(test_db_path)
            except:
                pass
                
    except Exception as e:
        print(f"❌ System resource usage test failed: {e}")
        return False

def test_response_time_optimization():
    """Test API response time optimization."""
    print("🔍 Testing response time optimization...")
    
    try:
        # Set environment for testing
        os.environ["ENVIRONMENT"] = "testing"
        os.environ["ENABLE_DASHBOARD_AUTH"] = "false"
        os.environ["TRUSTED_HOSTS"] = "*"
        
        from dashboard.api import app
        from fastapi.testclient import TestClient
        
        client = TestClient(app)
        
        # Test different endpoints for response times
        endpoints = [
            "/",
            "/api/health",
        ]
        
        response_times = {}
        
        for endpoint in endpoints:
            times = []
            
            # Warm up
            for _ in range(3):
                try:
                    client.get(endpoint)
                except:
                    pass
            
            # Measure response times
            for _ in range(10):
                start_time = time.time()
                try:
                    response = client.get(endpoint)
                    end_time = time.time()
                    
                    if response.status_code in [200, 403]:  # Accept both success and auth failure
                        times.append((end_time - start_time) * 1000)  # Convert to ms
                except Exception:
                    pass
            
            if times:
                avg_time = sum(times) / len(times)
                max_time = max(times)
                min_time = min(times)
                
                response_times[endpoint] = {
                    "avg": avg_time,
                    "max": max_time,
                    "min": min_time,
                    "count": len(times)
                }
                
                print(f"✅ {endpoint}: avg={avg_time:.1f}ms, max={max_time:.1f}ms, min={min_time:.1f}ms")
        
        # Check if response times are reasonable
        acceptable_avg_time = 100  # 100ms average
        acceptable_max_time = 500  # 500ms max
        
        all_good = True
        for endpoint, times in response_times.items():
            if times["avg"] > acceptable_avg_time:
                print(f"⚠️  {endpoint} average response time too high: {times['avg']:.1f}ms")
                all_good = False
            if times["max"] > acceptable_max_time:
                print(f"⚠️  {endpoint} max response time too high: {times['max']:.1f}ms")
                all_good = False
        
        if all_good and response_times:
            print("✅ Response time optimization test passed")
            return True
        else:
            print("⚠️  Response times need optimization")
            return False
        
    except Exception as e:
        print(f"❌ Response time optimization test failed: {e}")
        return False

def run_performance_validation():
    """Run all performance validation tests."""
    print("⚡ Running Performance Validation Tests...")
    print("=" * 60)
    
    tests = [
        ("Database Connection Pool Performance", test_database_connection_pool_performance),
        ("Memory Usage Stability", test_memory_usage_stability),
        ("Concurrent API Performance", test_concurrent_api_performance),
        ("Monitoring System Performance", test_monitoring_system_performance),
        ("System Resource Usage", test_system_resource_usage),
        ("Response Time Optimization", test_response_time_optimization),
    ]
    
    results = []
    for test_name, test_func in tests:
        print(f"\n🔍 Running {test_name}...")
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"❌ {test_name} failed with exception: {e}")
            results.append((test_name, False))
    
    print("\n" + "=" * 60)
    print("📊 Performance Validation Results:")
    print("=" * 60)
    
    passed = 0
    failed = 0
    
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name}: {status}")
        if result:
            passed += 1
        else:
            failed += 1
    
    print(f"\nTotal: {len(results)} tests")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Success Rate: {(passed/len(results)*100):.1f}%")
    
    if failed == 0:
        print("\n🎉 All performance validation tests passed!")
        print("✅ Performance optimizations are effective")
    else:
        print(f"\n⚠️  {failed} test(s) failed")
        print("❌ Address performance issues")
    
    return failed == 0

if __name__ == "__main__":
    success = run_performance_validation()
    sys.exit(0 if success else 1)
