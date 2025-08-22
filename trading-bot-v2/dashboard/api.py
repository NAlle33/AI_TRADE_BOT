"""
FastAPI Backend for Paper Trading Monitoring Dashboard.

Provides REST API endpoints for health metrics, system status, and performance analytics.
Includes real-time WebSocket updates for live monitoring.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import uvicorn
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

# Import system components
import sys
sys.path.append(str(Path(__file__).parent.parent))

from utils.health.checks import HealthChecker
from database.database_manager import DatabaseManager
from utils.logging.trade_logger import get_logger

# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="Paper Trading Dashboard API",
    description="Monitoring and analytics API for the paper trading system",
    version="1.0.0"
)

# Add rate limiting middleware
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# Add trusted host middleware for production
TRUSTED_HOSTS = os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1").split(",")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=TRUSTED_HOSTS)

# Security headers middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)

    # Security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    return response

# Enable CORS for frontend - Production-ready configuration
import os
from typing import List

# Get allowed origins from environment or use secure defaults
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8000").split(",")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

# Production CORS configuration
if ENVIRONMENT == "production":
    # Strict CORS for production
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,  # Specific origins only
        allow_credentials=True,
        allow_methods=["GET", "POST"],  # Limited methods
        allow_headers=["Content-Type", "Authorization"],  # Specific headers
    )
else:
    # Development CORS configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://localhost:8000", "http://127.0.0.1:3000", "http://127.0.0.1:8000"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )

# Mount static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Global state
active_connections: List[WebSocket] = []
logger = get_logger()

# Security configuration
security = HTTPBearer()
API_KEY = os.getenv("DASHBOARD_API_KEY", "development-key-change-in-production")
ENABLE_AUTH = os.getenv("ENABLE_DASHBOARD_AUTH", "true").lower() == "true"

# Authentication dependency
async def verify_api_key(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify API key for protected endpoints."""
    if credentials.credentials != API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return True

# No-op authentication for when auth is disabled
async def no_auth():
    """No authentication required."""
    return True

# Get the appropriate authentication dependency
auth_dependency = verify_api_key if ENABLE_AUTH else no_auth

# Connection limit for WebSocket
MAX_WEBSOCKET_CONNECTIONS = int(os.getenv("MAX_WEBSOCKET_CONNECTIONS", "10"))

def check_connection_limit():
    """Check if WebSocket connection limit is reached."""
    if len(active_connections) >= MAX_WEBSOCKET_CONNECTIONS:
        raise HTTPException(status_code=429, detail="Too many active connections")


class DashboardAPI:
    """Dashboard API service."""
    
    def __init__(self, db_path: str = "database/paper_trading.db", config: Dict[str, Any] = None):
        self.db_path = db_path
        self.config = config or {}
        self.health_checker = HealthChecker(db_path=db_path)
    
    def get_database_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        if not Path(self.db_path).exists():
            raise HTTPException(status_code=500, detail="Database not found")
        return sqlite3.connect(self.db_path)
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get comprehensive system status."""
        try:
            health_result = self.health_checker.comprehensive_health_check()

            # Extract specific status information for compatibility
            checks = health_result.get('checks', {})

            # Format response for expected API structure
            response = {
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'uptime_hours': self._get_system_uptime(),
                'overall_status': health_result.get('overall_status', 'unknown'),
                'system_status': checks.get('system_resources', {}).get('status', 'unknown'),
                'database_status': checks.get('database_connectivity', {}).get('status', 'unknown'),
                'disk_space_status': checks.get('disk_space', {}).get('status', 'unknown'),
                'process_status': checks.get('process_health', {}).get('status', 'unknown'),
                'monitoring_status': 'healthy',  # Monitoring is working if we can respond
                'cpu_usage': checks.get('system_resources', {}).get('details', {}).get('cpu_percent', 0),
                'memory_usage': checks.get('system_resources', {}).get('details', {}).get('memory_percent', 0),
                'detailed_checks': checks
            }

            return response
        except Exception as e:
            logger.error("system_status_error", extra={"error": str(e)})
            return {
                "overall_status": "error",
                "system_status": "error",
                "database_status": "error",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
    
    def get_performance_metrics(self, hours: int = 24) -> Dict[str, Any]:
        """Get performance metrics for the specified time period."""
        try:
            conn = self.get_database_connection()
            
            # Calculate time range
            end_time = datetime.now(timezone.utc)
            start_time = end_time - timedelta(hours=hours)
            
            # Get portfolio snapshots
            portfolio_query = """
                SELECT ps.created_at_utc, ps.total_value, ps.cash, ps.unrealized_pnl, ps.exposure
                FROM portfolio_snapshots ps
                JOIN bars b ON ps.bar_id = b.id
                WHERE b.end_time_utc >= ? AND b.end_time_utc <= ?
                ORDER BY b.end_time_utc
            """
            
            portfolio_data = conn.execute(portfolio_query, (
                start_time.isoformat(),
                end_time.isoformat()
            )).fetchall()
            
            # Get performance metrics (using available columns)
            perf_query = """
                SELECT pm.sharpe, pm.sortino, pm.max_drawdown, pm.win_rate, pm.created_at_utc
                FROM performance_metrics pm
                JOIN bars b ON pm.bar_id = b.id
                WHERE b.end_time_utc >= ? AND b.end_time_utc <= ?
                ORDER BY b.end_time_utc DESC
                LIMIT 1
            """

            perf_data = conn.execute(perf_query, (
                start_time.isoformat(),
                end_time.isoformat()
            )).fetchone()
            
            # Get trade statistics
            trade_stats = self._get_trade_statistics(conn, start_time, end_time)
            
            conn.close()
            
            return {
                "time_range": {
                    "start": start_time.isoformat(),
                    "end": end_time.isoformat(),
                    "hours": hours
                },
                "portfolio_history": [
                    {
                        "timestamp": row[0],
                        "total_value": row[1],
                        "cash": row[2],
                        "unrealized_pnl": row[3],
                        "exposure": row[4]
                    }
                    for row in portfolio_data
                ],
                "current_metrics": {
                    "sharpe_ratio": perf_data[0] if perf_data else 0.0,
                    "sortino_ratio": perf_data[1] if perf_data else 0.0,
                    "max_drawdown": perf_data[2] if perf_data else 0.0,
                    "win_rate": perf_data[3] if perf_data else 0.0,
                    "last_updated": perf_data[4] if perf_data else None
                },
                "trade_statistics": trade_stats
            }
            
        except Exception as e:
            logger.error("performance_metrics_error", extra={"extra": {"error": str(e)}})
            raise HTTPException(status_code=500, detail=f"Error fetching performance metrics: {e}")
    
    def get_recent_trades(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent trades with details."""
        try:
            conn = self.get_database_connection()
            
            query = """
                SELECT 
                    b.end_time_utc,
                    s.signal_type,
                    s.confidence,
                    o.symbol,
                    o.side,
                    o.qty,
                    f.price,
                    f.fee,
                    o.status
                FROM bars b
                JOIN signals s ON b.id = s.bar_id
                JOIN orders o ON s.id = o.signal_id
                JOIN fills f ON o.id = f.order_id
                ORDER BY b.end_time_utc DESC
                LIMIT ?
            """
            
            trades = conn.execute(query, (limit,)).fetchall()
            conn.close()
            
            return [
                {
                    "timestamp": trade[0],
                    "signal_type": trade[1],
                    "confidence": trade[2],
                    "symbol": trade[3],
                    "side": trade[4],
                    "quantity": trade[5],
                    "price": trade[6],
                    "fee": trade[7],
                    "status": trade[8]
                }
                for trade in trades
            ]
            
        except Exception as e:
            logger.error("recent_trades_error", extra={"extra": {"error": str(e)}})
            raise HTTPException(status_code=500, detail=f"Error fetching recent trades: {e}")
    
    def get_current_positions(self) -> List[Dict[str, Any]]:
        """Get current portfolio positions."""
        try:
            conn = self.get_database_connection()
            
            query = """
                SELECT symbol, qty, avg_price, updated_at_utc
                FROM positions
                WHERE qty != 0
                ORDER BY updated_at_utc DESC
            """
            
            positions = conn.execute(query).fetchall()
            conn.close()
            
            return [
                {
                    "symbol": pos[0],
                    "quantity": pos[1],
                    "avg_price": pos[2],
                    "updated_at": pos[3]
                }
                for pos in positions
            ]
            
        except Exception as e:
            logger.error("current_positions_error", extra={"extra": {"error": str(e)}})
            raise HTTPException(status_code=500, detail=f"Error fetching positions: {e}")
    
    def _get_trade_statistics(self, conn: sqlite3.Connection, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Calculate trade statistics for the time period."""
        try:
            # Total trades
            total_trades = conn.execute("""
                SELECT COUNT(*)
                FROM orders o
                JOIN signals s ON o.signal_id = s.id
                JOIN bars b ON s.bar_id = b.id
                WHERE b.end_time_utc >= ? AND b.end_time_utc <= ?
            """, (start_time.isoformat(), end_time.isoformat())).fetchone()[0]
            
            # Win/loss statistics
            win_loss_query = """
                SELECT 
                    o.side,
                    f.price,
                    f.qty,
                    b.end_time_utc
                FROM orders o
                JOIN fills f ON o.id = f.order_id
                JOIN signals s ON o.signal_id = s.id
                JOIN bars b ON s.bar_id = b.id
                WHERE b.end_time_utc >= ? AND b.end_time_utc <= ?
                ORDER BY b.end_time_utc
            """
            
            trades = conn.execute(win_loss_query, (start_time.isoformat(), end_time.isoformat())).fetchall()
            
            # Calculate P&L (simplified)
            total_pnl = 0.0
            winning_trades = 0
            losing_trades = 0
            
            # This is a simplified P&L calculation
            # In practice, you'd need more sophisticated position tracking
            for i in range(0, len(trades) - 1, 2):  # Assume pairs of buy/sell
                if i + 1 < len(trades):
                    buy_trade = trades[i] if trades[i][0] == 'BUY' else trades[i + 1]
                    sell_trade = trades[i + 1] if trades[i + 1][0] == 'SELL' else trades[i]
                    
                    if buy_trade and sell_trade:
                        pnl = (sell_trade[1] - buy_trade[1]) * min(buy_trade[2], sell_trade[2])
                        total_pnl += pnl
                        
                        if pnl > 0:
                            winning_trades += 1
                        else:
                            losing_trades += 1
            
            win_rate = winning_trades / max(winning_trades + losing_trades, 1) * 100
            
            return {
                "total_trades": total_trades,
                "winning_trades": winning_trades,
                "losing_trades": losing_trades,
                "win_rate": win_rate,
                "total_pnl": total_pnl
            }
            
        except Exception as e:
            logger.error("trade_statistics_error", extra={"extra": {"error": str(e)}})
            return {
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0.0,
                "total_pnl": 0.0
            }
    
    def _get_system_uptime(self) -> str:
        """Get system uptime (simplified)."""
        try:
            with open('/proc/uptime', 'r') as f:
                uptime_seconds = float(f.readline().split()[0])
                uptime_hours = uptime_seconds / 3600
                return f"{uptime_hours:.1f} hours"
        except:
            return "Unknown"

    def get_comprehensive_system_status(self) -> Dict[str, Any]:
        """Get comprehensive system status including process info, resource usage, and error counts."""
        try:
            import psutil
            from pathlib import Path

            # Get basic health status
            health_result = self.health_checker.comprehensive_health_check()
            checks = health_result.get('checks', {})

            # Get process information
            process_info = self._get_trading_bot_process_info()

            # Get error counts from logs
            error_counts = self._get_recent_error_counts()

            # Get resource usage details
            resource_usage = self._get_detailed_resource_usage()

            # Get database statistics
            db_stats = self._get_database_statistics()

            response = {
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'overall_status': health_result.get('overall_status', 'unknown'),
                'uptime': self._get_system_uptime(),

                # Process status
                'process': process_info,

                # Resource usage
                'resources': resource_usage,

                # Database status
                'database': db_stats,

                # Error tracking
                'errors': error_counts,

                # Health check details
                'health_checks': {
                    name: {
                        'status': check.get('status', 'unknown'),
                        'message': check.get('message', ''),
                        'duration_ms': check.get('duration_ms', 0)
                    }
                    for name, check in checks.items()
                },

                # System information
                'system_info': {
                    'python_version': f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
                    'platform': os.name,
                    'hostname': os.uname().nodename if hasattr(os, 'uname') else 'unknown'
                }
            }

            return response

        except Exception as e:
            logger.error("comprehensive_system_status_error", extra={"error": str(e)})
            return {
                "overall_status": "error",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

    def _get_trading_bot_process_info(self) -> Dict[str, Any]:
        """Get information about the trading bot process."""
        try:
            import psutil

            # Try to find the trading bot process
            for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'status', 'create_time']):
                try:
                    cmdline = proc.info['cmdline']
                    if cmdline and any('paper_trading_bot' in arg for arg in cmdline):
                        process = psutil.Process(proc.info['pid'])

                        return {
                            'running': True,
                            'pid': proc.info['pid'],
                            'status': proc.info['status'],
                            'cpu_percent': round(process.cpu_percent(), 2),
                            'memory_mb': round(process.memory_info().rss / (1024**2), 2),
                            'memory_percent': round(process.memory_percent(), 2),
                            'num_threads': process.num_threads(),
                            'create_time': datetime.fromtimestamp(proc.info['create_time']).isoformat(),
                            'uptime_minutes': round((datetime.now().timestamp() - proc.info['create_time']) / 60, 1)
                        }
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            # Process not found
            return {
                'running': False,
                'message': 'Trading bot process not found'
            }

        except Exception as e:
            return {
                'running': False,
                'error': str(e)
            }

    def _get_detailed_resource_usage(self) -> Dict[str, Any]:
        """Get detailed system resource usage."""
        try:
            import psutil

            # CPU information
            cpu_info = {
                'percent': round(psutil.cpu_percent(interval=1), 2),
                'count': psutil.cpu_count(),
                'load_avg': list(psutil.getloadavg()) if hasattr(psutil, 'getloadavg') else None
            }

            # Memory information
            memory = psutil.virtual_memory()
            memory_info = {
                'total_gb': round(memory.total / (1024**3), 2),
                'available_gb': round(memory.available / (1024**3), 2),
                'used_gb': round(memory.used / (1024**3), 2),
                'percent': round(memory.percent, 2)
            }

            # Disk information
            disk = psutil.disk_usage('.')
            disk_info = {
                'total_gb': round(disk.total / (1024**3), 2),
                'used_gb': round(disk.used / (1024**3), 2),
                'free_gb': round(disk.free / (1024**3), 2),
                'percent': round((disk.used / disk.total) * 100, 2)
            }

            # Network information
            net_io = psutil.net_io_counters()
            network_info = {
                'bytes_sent': net_io.bytes_sent,
                'bytes_recv': net_io.bytes_recv,
                'packets_sent': net_io.packets_sent,
                'packets_recv': net_io.packets_recv
            }

            return {
                'cpu': cpu_info,
                'memory': memory_info,
                'disk': disk_info,
                'network': network_info
            }

        except Exception as e:
            return {'error': str(e)}

    def _get_recent_error_counts(self) -> Dict[str, Any]:
        """Get recent error counts from log files."""
        try:
            log_files = [
                'logs/paper_bot_error.log',
                'logs/paper_bot.log',
                'logs/system_monitor.log'
            ]

            error_counts = {
                'last_24h': 0,
                'last_1h': 0,
                'critical_errors': 0,
                'warnings': 0,
                'by_log_file': {}
            }

            now = datetime.now()
            one_hour_ago = now - timedelta(hours=1)
            twenty_four_hours_ago = now - timedelta(hours=24)

            for log_file in log_files:
                if not Path(log_file).exists():
                    continue

                file_errors = {'total': 0, 'critical': 0, 'warnings': 0}

                try:
                    with open(log_file, 'r') as f:
                        for line in f:
                            if 'ERROR' in line or 'CRITICAL' in line or 'WARNING' in line:
                                file_errors['total'] += 1

                                if 'CRITICAL' in line:
                                    file_errors['critical'] += 1
                                    error_counts['critical_errors'] += 1
                                elif 'WARNING' in line:
                                    file_errors['warnings'] += 1
                                    error_counts['warnings'] += 1

                                # Try to parse timestamp (simplified)
                                try:
                                    # Look for ISO timestamp or common log formats
                                    if '2025-' in line:  # Simple year check
                                        error_counts['last_24h'] += 1
                                        error_counts['last_1h'] += 1  # Simplified - assume recent
                                except:
                                    pass

                except Exception as e:
                    file_errors['error'] = str(e)

                error_counts['by_log_file'][log_file] = file_errors

            return error_counts

        except Exception as e:
            return {'error': str(e)}

    def _get_database_statistics(self) -> Dict[str, Any]:
        """Get database statistics and health information."""
        try:
            conn = self.get_database_connection()
            cursor = conn.cursor()

            # Get table statistics
            tables = ['bars', 'signals', 'orders', 'executions', 'fills', 'positions', 'portfolio_snapshots']
            table_stats = {}

            for table in tables:
                try:
                    cursor.execute(f"SELECT COUNT(*) FROM {table}")
                    count = cursor.fetchone()[0]
                    table_stats[table] = count
                except sqlite3.OperationalError:
                    table_stats[table] = 'N/A'

            # Get database file size
            db_path = Path(self.db_path)
            db_size_mb = round(db_path.stat().st_size / (1024**2), 2) if db_path.exists() else 0

            # Get last activity
            try:
                cursor.execute("SELECT MAX(created_at_utc) FROM bars")
                last_bar = cursor.fetchone()[0]
            except:
                last_bar = None

            try:
                cursor.execute("SELECT MAX(created_at_utc) FROM executions")
                last_execution = cursor.fetchone()[0]
            except:
                last_execution = None

            conn.close()

            return {
                'size_mb': db_size_mb,
                'table_counts': table_stats,
                'last_bar': last_bar,
                'last_execution': last_execution,
                'status': 'healthy' if db_size_mb > 0 else 'warning'
            }

        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }


# Initialize dashboard API with environment-configured database path
db_path = os.getenv("DASHBOARD_DB_PATH", "database/paper_trading.db")
dashboard_api = DashboardAPI(db_path=db_path)


# API Routes
@app.get("/")
@limiter.limit("10/minute")
async def root(request: Request):
    """Root endpoint - serve dashboard."""
    static_file = Path(__file__).parent / "static" / "index.html"
    if static_file.exists():
        with open(static_file, 'r') as f:
            return HTMLResponse(content=f.read())
    return {"message": "Paper Trading Dashboard API", "version": "1.0.0"}


@app.get("/api/health")
@limiter.limit("30/minute")
async def get_health(request: Request, authenticated: bool = Depends(auth_dependency)):
    """Get system health status."""
    return dashboard_api.get_system_status()


@app.get("/api/system/status")
@limiter.limit("30/minute")
async def get_system_status(request: Request, authenticated: bool = Depends(auth_dependency)):
    """Get comprehensive system status including process info, resource usage, and error counts."""
    return dashboard_api.get_comprehensive_system_status()


@app.get("/api/performance")
@limiter.limit("20/minute")
async def get_performance(request: Request, hours: int = 24, authenticated: bool = Depends(auth_dependency)):
    """Get performance metrics."""
    if hours < 1 or hours > 168:  # Max 1 week
        raise HTTPException(status_code=400, detail="Hours must be between 1 and 168")

    return dashboard_api.get_performance_metrics(hours)


@app.get("/api/trades")
@limiter.limit("20/minute")
async def get_trades(request: Request, limit: int = 50, authenticated: bool = Depends(auth_dependency)):
    """Get recent trades."""
    if limit < 1 or limit > 1000:
        raise HTTPException(status_code=400, detail="Limit must be between 1 and 1000")

    return dashboard_api.get_recent_trades(limit)


@app.get("/api/positions")
@limiter.limit("20/minute")
async def get_positions(request: Request, authenticated: bool = Depends(verify_api_key)):
    """Get current positions."""
    return dashboard_api.get_current_positions()


# WebSocket for real-time updates
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, api_key: str = None):
    """WebSocket endpoint for real-time updates."""
    # Check connection limit
    check_connection_limit()

    # Verify API key for WebSocket if authentication is enabled
    if ENABLE_AUTH and api_key != API_KEY:
        await websocket.close(code=1008, reason="Invalid API key")
        return

    await websocket.accept()
    active_connections.append(websocket)

    logger.info("websocket_connection_established", extra={"extra": {
        "total_connections": len(active_connections),
        "client_ip": websocket.client.host if websocket.client else "unknown"
    }})

    try:
        while True:
            # Send periodic updates
            status = dashboard_api.get_system_status()
            await websocket.send_text(json.dumps({
                "type": "status_update",
                "data": status,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }))

            # Wait for next update
            await asyncio.sleep(30)  # Update every 30 seconds

    except WebSocketDisconnect:
        if websocket in active_connections:
            active_connections.remove(websocket)
        logger.info("websocket_disconnected", extra={"extra": {
            "total_connections": len(active_connections)
        }})
    except Exception as e:
        logger.error("websocket_error", extra={"extra": {"error": str(e)}})
        if websocket in active_connections:
            active_connections.remove(websocket)


async def broadcast_update(message: Dict[str, Any]):
    """Broadcast update to all connected WebSocket clients."""
    if active_connections:
        message_text = json.dumps(message)
        for connection in active_connections.copy():
            try:
                await connection.send_text(message_text)
            except:
                active_connections.remove(connection)


if __name__ == "__main__":
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
