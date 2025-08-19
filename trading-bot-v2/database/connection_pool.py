"""
Database connection pool manager for improved performance and resource management.
Provides connection pooling, automatic retry, and connection health monitoring.
"""
import sqlite3
import threading
import time
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Dict, Any
from queue import Queue, Empty
from dataclasses import dataclass
import psutil

logger = logging.getLogger(__name__)

@dataclass
class ConnectionStats:
    """Connection pool statistics."""
    total_connections: int = 0
    active_connections: int = 0
    idle_connections: int = 0
    failed_connections: int = 0
    total_queries: int = 0
    avg_query_time: float = 0.0
    last_error: Optional[str] = None

class PooledConnection:
    """Wrapper for pooled database connections."""
    
    def __init__(self, connection: sqlite3.Connection, pool: 'DatabaseConnectionPool'):
        self.connection = connection
        self.pool = pool
        self.created_at = time.time()
        self.last_used = time.time()
        self.query_count = 0
        self.is_healthy = True
        
    def execute(self, query: str, params: tuple = None):
        """Execute query with timing and error handling."""
        start_time = time.time()
        try:
            self.last_used = time.time()
            self.query_count += 1
            
            if params:
                result = self.connection.execute(query, params)
            else:
                result = self.connection.execute(query)
            
            # Update pool statistics
            query_time = time.time() - start_time
            self.pool._update_query_stats(query_time)
            
            return result
            
        except Exception as e:
            self.is_healthy = False
            self.pool.stats.failed_connections += 1
            self.pool.stats.last_error = str(e)
            logger.error(f"Database query failed: {e}")
            raise
    
    def commit(self):
        """Commit transaction."""
        return self.connection.commit()
    
    def rollback(self):
        """Rollback transaction."""
        return self.connection.rollback()
    
    def close(self):
        """Return connection to pool."""
        self.pool._return_connection(self)

class DatabaseConnectionPool:
    """
    Thread-safe database connection pool with health monitoring and automatic recovery.
    """
    
    def __init__(self, db_path: str, pool_size: int = 10, max_connections: int = 20, 
                 connection_timeout: int = 30, health_check_interval: int = 300):
        self.db_path = db_path
        self.pool_size = pool_size
        self.max_connections = max_connections
        self.connection_timeout = connection_timeout
        self.health_check_interval = health_check_interval
        
        # Connection management
        self._pool = Queue(maxsize=max_connections)
        self._active_connections = set()
        self._lock = threading.RLock()
        self._shutdown = False
        
        # Statistics and monitoring
        self.stats = ConnectionStats()
        self._query_times = []
        self._last_health_check = 0
        
        # Initialize pool
        self._initialize_pool()
        
        # Start health check thread
        self._health_check_thread = threading.Thread(target=self._health_check_loop, daemon=True)
        self._health_check_thread.start()
    
    def _initialize_pool(self):
        """Initialize the connection pool with initial connections."""
        logger.info(f"Initializing database connection pool: {self.pool_size} connections")
        
        # Ensure database directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        for i in range(self.pool_size):
            try:
                conn = self._create_connection()
                pooled_conn = PooledConnection(conn, self)
                self._pool.put(pooled_conn, block=False)
                self.stats.total_connections += 1
                self.stats.idle_connections += 1
            except Exception as e:
                logger.error(f"Failed to create initial connection {i}: {e}")
                self.stats.failed_connections += 1
    
    def _create_connection(self) -> sqlite3.Connection:
        """Create a new database connection with optimized settings."""
        conn = sqlite3.connect(
            self.db_path,
            detect_types=sqlite3.PARSE_DECLTYPES,
            timeout=self.connection_timeout,
            check_same_thread=False  # Allow sharing between threads
        )
        
        # Optimize SQLite settings for performance
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")  # Write-Ahead Logging for better concurrency
        conn.execute("PRAGMA synchronous = NORMAL")  # Balance between safety and performance
        conn.execute("PRAGMA cache_size = -64000")  # 64MB cache
        conn.execute("PRAGMA temp_store = MEMORY")  # Store temp tables in memory
        conn.execute("PRAGMA mmap_size = 268435456")  # 256MB memory-mapped I/O
        
        return conn
    
    @contextmanager
    def get_connection(self):
        """Get a connection from the pool (context manager)."""
        connection = None
        try:
            connection = self._get_connection()
            yield connection
        finally:
            if connection:
                self._return_connection(connection)
    
    def _get_connection(self) -> PooledConnection:
        """Get a connection from the pool."""
        if self._shutdown:
            raise RuntimeError("Connection pool is shutdown")
        
        try:
            # Try to get connection from pool
            connection = self._pool.get(timeout=self.connection_timeout)
            
            with self._lock:
                self._active_connections.add(connection)
                self.stats.active_connections = len(self._active_connections)
                self.stats.idle_connections = self._pool.qsize()
            
            # Health check connection
            if not self._is_connection_healthy(connection):
                logger.warning("Unhealthy connection detected, creating new one")
                self._close_connection(connection)
                connection = PooledConnection(self._create_connection(), self)
            
            return connection
            
        except Empty:
            # Pool is empty, try to create new connection if under limit
            with self._lock:
                if self.stats.total_connections < self.max_connections:
                    try:
                        conn = self._create_connection()
                        connection = PooledConnection(conn, self)
                        self.stats.total_connections += 1
                        self._active_connections.add(connection)
                        self.stats.active_connections = len(self._active_connections)
                        return connection
                    except Exception as e:
                        logger.error(f"Failed to create new connection: {e}")
                        raise
                else:
                    raise RuntimeError(f"Connection pool exhausted (max: {self.max_connections})")
    
    def _return_connection(self, connection: PooledConnection):
        """Return a connection to the pool."""
        with self._lock:
            if connection in self._active_connections:
                self._active_connections.remove(connection)
                self.stats.active_connections = len(self._active_connections)
            
            if self._is_connection_healthy(connection) and not self._shutdown:
                try:
                    self._pool.put(connection, block=False)
                    self.stats.idle_connections = self._pool.qsize()
                except:
                    # Pool is full, close the connection
                    self._close_connection(connection)
            else:
                self._close_connection(connection)
    
    def _is_connection_healthy(self, connection: PooledConnection) -> bool:
        """Check if a connection is healthy."""
        if not connection.is_healthy:
            return False
        
        try:
            # Simple health check query
            connection.connection.execute("SELECT 1").fetchone()
            return True
        except Exception as e:
            logger.warning(f"Connection health check failed: {e}")
            return False
    
    def _close_connection(self, connection: PooledConnection):
        """Close a connection and update statistics."""
        try:
            connection.connection.close()
        except Exception as e:
            logger.warning(f"Error closing connection: {e}")
        
        with self._lock:
            if self.stats.total_connections > 0:
                self.stats.total_connections -= 1
    
    def _update_query_stats(self, query_time: float):
        """Update query performance statistics."""
        self.stats.total_queries += 1
        self._query_times.append(query_time)
        
        # Keep only last 1000 query times for average calculation
        if len(self._query_times) > 1000:
            self._query_times = self._query_times[-1000:]
        
        self.stats.avg_query_time = sum(self._query_times) / len(self._query_times)
    
    def _health_check_loop(self):
        """Background health check loop."""
        while not self._shutdown:
            try:
                time.sleep(self.health_check_interval)
                self._perform_health_check()
            except Exception as e:
                logger.error(f"Health check error: {e}")
    
    def _perform_health_check(self):
        """Perform comprehensive health check."""
        current_time = time.time()
        self._last_health_check = current_time
        
        # Check system resources
        memory_usage = psutil.virtual_memory().percent
        disk_usage = psutil.disk_usage(Path(self.db_path).parent).percent
        
        # Log health status
        logger.info(f"Database pool health check - "
                   f"Connections: {self.stats.active_connections}/{self.stats.total_connections}, "
                   f"Queries: {self.stats.total_queries}, "
                   f"Avg query time: {self.stats.avg_query_time:.3f}s, "
                   f"Memory: {memory_usage:.1f}%, "
                   f"Disk: {disk_usage:.1f}%")
        
        # Alert on high resource usage
        if memory_usage > 90:
            logger.warning(f"High memory usage: {memory_usage:.1f}%")
        if disk_usage > 90:
            logger.warning(f"High disk usage: {disk_usage:.1f}%")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get current pool statistics."""
        return {
            "total_connections": self.stats.total_connections,
            "active_connections": self.stats.active_connections,
            "idle_connections": self.stats.idle_connections,
            "failed_connections": self.stats.failed_connections,
            "total_queries": self.stats.total_queries,
            "avg_query_time": self.stats.avg_query_time,
            "last_error": self.stats.last_error,
            "last_health_check": self._last_health_check,
            "pool_size": self.pool_size,
            "max_connections": self.max_connections
        }
    
    def shutdown(self):
        """Shutdown the connection pool."""
        logger.info("Shutting down database connection pool")
        self._shutdown = True
        
        # Close all connections
        with self._lock:
            # Close active connections
            for conn in list(self._active_connections):
                self._close_connection(conn)
            
            # Close idle connections
            while not self._pool.empty():
                try:
                    conn = self._pool.get_nowait()
                    self._close_connection(conn)
                except Empty:
                    break

# Global connection pool instance
_connection_pool: Optional[DatabaseConnectionPool] = None

def get_connection_pool(db_path: str = None, **kwargs) -> DatabaseConnectionPool:
    """Get or create the global connection pool."""
    global _connection_pool
    
    if _connection_pool is None and db_path:
        _connection_pool = DatabaseConnectionPool(db_path, **kwargs)
    
    return _connection_pool

def shutdown_connection_pool():
    """Shutdown the global connection pool."""
    global _connection_pool
    
    if _connection_pool:
        _connection_pool.shutdown()
        _connection_pool = None
