"""
Alert Dashboard API for managing and monitoring alert system.

Provides REST API endpoints for:
- Alert history and search
- Configuration management
- Manual alert testing
- Statistics and metrics
- Real-time alert monitoring
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional, Union
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, Depends, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from .alert_manager import AlertManager, Alert, AlertType, AlertPriority
from .config_loader import load_alert_config

# Import database manager with proper path handling
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))
from database.database_manager import DatabaseManager

# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)

# Pydantic models for API
class AlertHistoryResponse(BaseModel):
    """Response model for alert history."""
    id: int
    alert_type: str
    priority: str
    title: str
    message: str
    details: Dict[str, Any]
    correlation_id: Optional[str]
    timestamp_utc: str
    sent_via_email: bool
    sent_via_sms: bool
    delivery_status: str
    created_at_utc: str

class AlertStatisticsResponse(BaseModel):
    """Response model for alert statistics."""
    date_utc: str
    alert_type: str
    priority: str
    count: int
    delivery_success_rate: float
    avg_response_time_ms: int

class ManualAlertRequest(BaseModel):
    """Request model for manual alert testing."""
    alert_type: str = Field(..., description="Type of alert (signal, performance, error, system)")
    priority: str = Field(..., description="Priority level (low, medium, high, critical)")
    title: str = Field(..., description="Alert title")
    message: str = Field(..., description="Alert message")
    details: Dict[str, Any] = Field(default_factory=dict, description="Additional alert details")
    test_mode: bool = Field(default=True, description="Whether this is a test alert")

class AlertConfigUpdateRequest(BaseModel):
    """Request model for updating alert configuration."""
    config_section: str = Field(..., description="Configuration section to update")
    config_data: Dict[str, Any] = Field(..., description="Configuration data")

class AlertDashboardAPI:
    """Alert Dashboard API service."""
    
    def __init__(self, db_path: str = "database/paper_trading.db", config_path: str = "config/alert_config.yaml"):
        self.db_path = db_path
        self.config_path = config_path
        self.db_manager = DatabaseManager(db_path)
        
        # Load alert configuration
        try:
            self.alert_config = load_alert_config(config_path)
            self.alert_manager = AlertManager(self.alert_config.get('alerts', {}))
        except Exception as e:
            self.alert_config = {}
            self.alert_manager = None
            print(f"Warning: Could not load alert configuration: {e}")
    
    def get_database_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        if not Path(self.db_path).exists():
            raise HTTPException(status_code=500, detail="Database not found")
        return sqlite3.connect(self.db_path)
    
    def store_alert_history(self, alert: Alert, delivery_status: str = "pending", 
                          sent_via_email: bool = False, sent_via_sms: bool = False) -> int:
        """Store alert in history for tracking and analytics."""
        with self.get_database_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO alert_history (
                    alert_type, priority, title, message, details_json, 
                    correlation_id, timestamp_utc, sent_via_email, sent_via_sms, 
                    delivery_status, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                alert.alert_type.value,
                alert.priority.value,
                alert.title,
                alert.message,
                json.dumps(alert.details),
                alert.correlation_id,
                alert.timestamp.isoformat(),
                sent_via_email,
                sent_via_sms,
                delivery_status,
                datetime.now(timezone.utc).isoformat()
            ))
            conn.commit()
            return cursor.lastrowid
    
    def get_alert_history(self, limit: int = 100, offset: int = 0, 
                         alert_type: Optional[str] = None, 
                         priority: Optional[str] = None,
                         start_date: Optional[str] = None,
                         end_date: Optional[str] = None) -> List[AlertHistoryResponse]:
        """Get alert history with filtering and pagination."""
        with self.get_database_connection() as conn:
            query = """
                SELECT id, alert_type, priority, title, message, details_json,
                       correlation_id, timestamp_utc, sent_via_email, sent_via_sms,
                       delivery_status, created_at_utc
                FROM alert_history
                WHERE 1=1
            """
            params = []
            
            if alert_type:
                query += " AND alert_type = ?"
                params.append(alert_type)
            
            if priority:
                query += " AND priority = ?"
                params.append(priority)
            
            if start_date:
                query += " AND timestamp_utc >= ?"
                params.append(start_date)
            
            if end_date:
                query += " AND timestamp_utc <= ?"
                params.append(end_date)
            
            query += " ORDER BY timestamp_utc DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            
            return [
                AlertHistoryResponse(
                    id=row[0],
                    alert_type=row[1],
                    priority=row[2],
                    title=row[3],
                    message=row[4],
                    details=json.loads(row[5]) if row[5] else {},
                    correlation_id=row[6],
                    timestamp_utc=row[7],
                    sent_via_email=bool(row[8]),
                    sent_via_sms=bool(row[9]),
                    delivery_status=row[10],
                    created_at_utc=row[11]
                )
                for row in rows
            ]
    
    def get_alert_statistics(self, days: int = 30) -> List[AlertStatisticsResponse]:
        """Get alert statistics for the specified number of days."""
        with self.get_database_connection() as conn:
            start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime('%Y-%m-%d')
            
            cursor = conn.execute("""
                SELECT date_utc, alert_type, priority, count, 
                       delivery_success_rate, avg_response_time_ms
                FROM alert_statistics
                WHERE date_utc >= ?
                ORDER BY date_utc DESC, alert_type, priority
            """, (start_date,))
            
            rows = cursor.fetchall()
            
            return [
                AlertStatisticsResponse(
                    date_utc=row[0],
                    alert_type=row[1],
                    priority=row[2],
                    count=row[3],
                    delivery_success_rate=row[4],
                    avg_response_time_ms=row[5]
                )
                for row in rows
            ]
    
    async def send_test_alert(self, alert_request: ManualAlertRequest) -> Dict[str, Any]:
        """Send a test alert manually."""
        if not self.alert_manager:
            raise HTTPException(status_code=500, detail="Alert manager not available")
        
        try:
            # Create alert object
            alert = Alert(
                alert_type=AlertType(alert_request.alert_type),
                priority=AlertPriority(alert_request.priority),
                title=f"[TEST] {alert_request.title}" if alert_request.test_mode else alert_request.title,
                message=alert_request.message,
                details=alert_request.details,
                timestamp=datetime.now(timezone.utc),
                correlation_id=f"test-{datetime.now().timestamp()}" if alert_request.test_mode else None
            )
            
            # Send the alert
            start_time = datetime.now()
            success = await self.alert_manager.send_alert(alert)
            end_time = datetime.now()
            
            response_time_ms = int((end_time - start_time).total_seconds() * 1000)
            
            # Store in history
            delivery_status = "sent" if success else "failed"
            alert_id = self.store_alert_history(
                alert, 
                delivery_status=delivery_status,
                sent_via_email=self.alert_manager.email_service is not None,
                sent_via_sms=self.alert_manager.sms_service is not None
            )
            
            return {
                "success": success,
                "alert_id": alert_id,
                "response_time_ms": response_time_ms,
                "delivery_status": delivery_status,
                "timestamp": alert.timestamp.isoformat()
            }
            
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid alert type or priority: {e}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to send test alert: {e}")
    
    def get_alert_configuration(self) -> Dict[str, Any]:
        """Get current alert configuration."""
        return self.alert_config
    
    def update_alert_configuration(self, config_update: AlertConfigUpdateRequest) -> Dict[str, Any]:
        """Update alert configuration (in-memory only for safety)."""
        # For safety, we only update in-memory configuration
        # Persistent changes should be made to the config file manually
        if config_update.config_section not in self.alert_config:
            raise HTTPException(status_code=400, detail=f"Invalid configuration section: {config_update.config_section}")
        
        # Update in-memory configuration
        self.alert_config[config_update.config_section].update(config_update.config_data)
        
        # Reinitialize alert manager with new config
        try:
            self.alert_manager = AlertManager(self.alert_config.get('alerts', {}))
            return {"success": True, "message": "Configuration updated successfully (in-memory only)"}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to update configuration: {e}")

# Create FastAPI app for alert dashboard
alert_app = FastAPI(
    title="Alert Dashboard API",
    description="API for managing and monitoring the trading bot alert system",
    version="1.0.0"
)

# Add middleware
alert_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add rate limiting
alert_app.state.limiter = limiter
alert_app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
alert_app.add_middleware(SlowAPIMiddleware)

# Security
security = HTTPBearer()
API_KEY = "alert-dashboard-key-change-in-production"  # Should be from environment

async def verify_api_key(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify API key for protected endpoints."""
    if credentials.credentials != API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return True

# Initialize API service
alert_dashboard = AlertDashboardAPI()

# API Endpoints

@alert_app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "Alert Dashboard API", "version": "1.0.0"}

@alert_app.get("/api/alerts/history", response_model=List[AlertHistoryResponse])
@limiter.limit("30/minute")
async def get_alert_history(
    request: Request,
    limit: int = Query(100, ge=1, le=1000, description="Number of alerts to return"),
    offset: int = Query(0, ge=0, description="Number of alerts to skip"),
    alert_type: Optional[str] = Query(None, description="Filter by alert type"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    start_date: Optional[str] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format)"),
    authenticated: bool = Depends(verify_api_key)
):
    """Get alert history with filtering and pagination."""
    return alert_dashboard.get_alert_history(
        limit=limit,
        offset=offset,
        alert_type=alert_type,
        priority=priority,
        start_date=start_date,
        end_date=end_date
    )

@alert_app.get("/api/alerts/statistics", response_model=List[AlertStatisticsResponse])
@limiter.limit("20/minute")
async def get_alert_statistics(
    request: Request,
    days: int = Query(30, ge=1, le=365, description="Number of days to include"),
    authenticated: bool = Depends(verify_api_key)
):
    """Get alert statistics for the specified period."""
    return alert_dashboard.get_alert_statistics(days=days)

@alert_app.post("/api/alerts/test")
@limiter.limit("10/minute")
async def send_test_alert(
    request: Request,
    alert_request: ManualAlertRequest,
    authenticated: bool = Depends(verify_api_key)
):
    """Send a test alert manually."""
    return await alert_dashboard.send_test_alert(alert_request)

@alert_app.get("/api/alerts/config")
@limiter.limit("20/minute")
async def get_alert_config(
    request: Request,
    authenticated: bool = Depends(verify_api_key)
):
    """Get current alert configuration."""
    return alert_dashboard.get_alert_configuration()

@alert_app.put("/api/alerts/config")
@limiter.limit("5/minute")
async def update_alert_config(
    request: Request,
    config_update: AlertConfigUpdateRequest,
    authenticated: bool = Depends(verify_api_key)
):
    """Update alert configuration (in-memory only)."""
    return alert_dashboard.update_alert_configuration(config_update)

@alert_app.get("/api/alerts/summary")
@limiter.limit("30/minute")
async def get_alert_summary(
    request: Request,
    hours: int = Query(24, ge=1, le=168, description="Hours to include in summary"),
    authenticated: bool = Depends(verify_api_key)
):
    """Get alert summary for the specified period."""
    with alert_dashboard.get_database_connection() as conn:
        start_time = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()

        # Get alert counts by type and priority
        cursor = conn.execute("""
            SELECT alert_type, priority, COUNT(*) as count,
                   AVG(CASE WHEN delivery_status = 'sent' THEN 1.0 ELSE 0.0 END) as success_rate
            FROM alert_history
            WHERE timestamp_utc >= ?
            GROUP BY alert_type, priority
            ORDER BY alert_type, priority
        """, (start_time,))

        summary_data = []
        for row in cursor.fetchall():
            summary_data.append({
                "alert_type": row[0],
                "priority": row[1],
                "count": row[2],
                "success_rate": round(row[3], 3) if row[3] else 0.0
            })

        # Get total counts
        cursor = conn.execute("""
            SELECT COUNT(*) as total_alerts,
                   SUM(CASE WHEN delivery_status = 'sent' THEN 1 ELSE 0 END) as successful_alerts,
                   COUNT(DISTINCT alert_type) as unique_types
            FROM alert_history
            WHERE timestamp_utc >= ?
        """, (start_time,))

        totals = cursor.fetchone()

        return {
            "period_hours": hours,
            "start_time": start_time,
            "summary": summary_data,
            "totals": {
                "total_alerts": totals[0] if totals else 0,
                "successful_alerts": totals[1] if totals else 0,
                "unique_types": totals[2] if totals else 0,
                "overall_success_rate": round(totals[1] / totals[0], 3) if totals and totals[0] > 0 else 0.0
            }
        }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "alert_api:alert_app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    )
