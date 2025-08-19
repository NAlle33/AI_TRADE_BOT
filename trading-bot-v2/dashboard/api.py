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
            
            # Get performance metrics
            perf_query = """
                SELECT pm.total_return, pm.sharpe_ratio, pm.max_drawdown, pm.var_95, pm.created_at_utc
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
                    "total_return": perf_data[0] if perf_data else 0.0,
                    "sharpe_ratio": perf_data[1] if perf_data else 0.0,
                    "max_drawdown": perf_data[2] if perf_data else 0.0,
                    "var_95": perf_data[3] if perf_data else 0.0,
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
                SELECT symbol, qty, avg_price, created_at_utc, updated_at_utc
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
                    "created_at": pos[3],
                    "updated_at": pos[4]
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


# Initialize dashboard API
dashboard_api = DashboardAPI()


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
