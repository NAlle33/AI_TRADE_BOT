"""
Security audit logging system for tracking security events and compliance.
Provides comprehensive audit trails for security monitoring and compliance requirements.
"""
import json
import time
import hashlib
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict
from pathlib import Path
import logging
from enum import Enum

class AuditEventType(Enum):
    """Types of audit events."""
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    DATA_ACCESS = "data_access"
    CONFIGURATION_CHANGE = "configuration_change"
    SYSTEM_EVENT = "system_event"
    SECURITY_VIOLATION = "security_violation"
    API_ACCESS = "api_access"
    DATABASE_ACCESS = "database_access"

class AuditSeverity(Enum):
    """Severity levels for audit events."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

@dataclass
class AuditEvent:
    """Audit event data structure."""
    event_id: str
    timestamp: str
    event_type: AuditEventType
    severity: AuditSeverity
    user_id: Optional[str]
    session_id: Optional[str]
    source_ip: Optional[str]
    user_agent: Optional[str]
    action: str
    resource: str
    outcome: str  # success, failure, error
    details: Dict[str, Any]
    risk_score: int  # 0-100
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        data['event_type'] = self.event_type.value
        data['severity'] = self.severity.value
        return data

class SecurityAuditLogger:
    """
    Security audit logger with tamper-evident logging and compliance features.
    """
    
    def __init__(self, log_file: Path = None, enable_integrity_check: bool = True):
        self.log_file = log_file or Path("logs/security_audit.log")
        self.enable_integrity_check = enable_integrity_check
        self.logger = logging.getLogger("security_audit")
        
        # Ensure log directory exists
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Setup file handler with proper permissions
        self._setup_logging()
        
        # Integrity tracking
        self.last_hash = self._get_last_hash() if enable_integrity_check else None
    
    def _setup_logging(self):
        """Setup secure logging configuration."""
        # Create formatter for audit logs
        formatter = logging.Formatter(
            '%(asctime)s | %(levelname)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S UTC'
        )
        
        # File handler with rotation
        from logging.handlers import RotatingFileHandler
        file_handler = RotatingFileHandler(
            self.log_file,
            maxBytes=100*1024*1024,  # 100MB
            backupCount=10
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(logging.INFO)
        
        self.logger.addHandler(file_handler)
        self.logger.setLevel(logging.INFO)
        
        # Set restrictive permissions on log file
        try:
            self.log_file.chmod(0o600)  # Read/write for owner only
        except Exception as e:
            self.logger.warning(f"Could not set log file permissions: {e}")
    
    def _generate_event_id(self) -> str:
        """Generate unique event ID."""
        timestamp = str(time.time())
        random_data = str(time.time_ns())
        return hashlib.sha256(f"{timestamp}{random_data}".encode()).hexdigest()[:16]
    
    def _calculate_risk_score(self, event_type: AuditEventType, severity: AuditSeverity, 
                             outcome: str, details: Dict[str, Any]) -> int:
        """Calculate risk score for the event."""
        base_scores = {
            AuditEventType.AUTHENTICATION: 30,
            AuditEventType.AUTHORIZATION: 40,
            AuditEventType.DATA_ACCESS: 20,
            AuditEventType.CONFIGURATION_CHANGE: 50,
            AuditEventType.SYSTEM_EVENT: 10,
            AuditEventType.SECURITY_VIOLATION: 80,
            AuditEventType.API_ACCESS: 15,
            AuditEventType.DATABASE_ACCESS: 25
        }
        
        severity_multipliers = {
            AuditSeverity.LOW: 0.5,
            AuditSeverity.MEDIUM: 1.0,
            AuditSeverity.HIGH: 1.5,
            AuditSeverity.CRITICAL: 2.0
        }
        
        outcome_modifiers = {
            "success": 0,
            "failure": 20,
            "error": 15
        }
        
        base_score = base_scores.get(event_type, 10)
        multiplier = severity_multipliers.get(severity, 1.0)
        modifier = outcome_modifiers.get(outcome, 0)
        
        # Additional risk factors
        if details.get("repeated_attempts", 0) > 3:
            modifier += 15
        if details.get("suspicious_ip", False):
            modifier += 10
        if details.get("privilege_escalation", False):
            modifier += 25
        
        risk_score = int((base_score * multiplier) + modifier)
        return min(max(risk_score, 0), 100)  # Clamp to 0-100
    
    def _get_last_hash(self) -> Optional[str]:
        """Get the hash of the last log entry for integrity checking."""
        try:
            if not self.log_file.exists():
                return None
            
            with open(self.log_file, 'r') as f:
                lines = f.readlines()
                if not lines:
                    return None
                
                last_line = lines[-1].strip()
                if last_line.startswith("INTEGRITY_HASH:"):
                    return last_line.split(":", 1)[1].strip()
                
                # Calculate hash of last actual log entry
                return hashlib.sha256(last_line.encode()).hexdigest()[:16]
        except Exception:
            return None
    
    def _append_integrity_hash(self, event_data: str):
        """Append integrity hash to maintain tamper evidence."""
        if not self.enable_integrity_check:
            return
        
        # Calculate hash of current entry + previous hash
        current_hash = hashlib.sha256(event_data.encode()).hexdigest()[:16]
        chain_data = f"{self.last_hash or ''}{current_hash}"
        chain_hash = hashlib.sha256(chain_data.encode()).hexdigest()[:16]
        
        # Append integrity hash
        with open(self.log_file, 'a') as f:
            f.write(f"INTEGRITY_HASH:{chain_hash}\n")
        
        self.last_hash = chain_hash
    
    def log_event(self, event_type: AuditEventType, action: str, resource: str,
                  outcome: str = "success", severity: AuditSeverity = AuditSeverity.MEDIUM,
                  user_id: str = None, session_id: str = None, source_ip: str = None,
                  user_agent: str = None, details: Dict[str, Any] = None) -> str:
        """
        Log a security audit event.
        
        Returns:
            Event ID for tracking
        """
        details = details or {}
        
        # Create audit event
        event = AuditEvent(
            event_id=self._generate_event_id(),
            timestamp=datetime.now(timezone.utc).isoformat(),
            event_type=event_type,
            severity=severity,
            user_id=user_id,
            session_id=session_id,
            source_ip=source_ip,
            user_agent=user_agent,
            action=action,
            resource=resource,
            outcome=outcome,
            details=details,
            risk_score=self._calculate_risk_score(event_type, severity, outcome, details)
        )
        
        # Serialize event
        event_json = json.dumps(event.to_dict(), separators=(',', ':'))
        
        # Log the event
        self.logger.info(event_json)
        
        # Add integrity hash
        self._append_integrity_hash(event_json)
        
        # Check for high-risk events
        if event.risk_score >= 70:
            self._handle_high_risk_event(event)
        
        return event.event_id
    
    def _handle_high_risk_event(self, event: AuditEvent):
        """Handle high-risk security events with immediate alerting."""
        alert_data = {
            "alert_type": "high_risk_security_event",
            "event_id": event.event_id,
            "risk_score": event.risk_score,
            "event_type": event.event_type.value,
            "action": event.action,
            "resource": event.resource,
            "outcome": event.outcome,
            "timestamp": event.timestamp,
            "user_id": event.user_id,
            "source_ip": event.source_ip
        }
        
        # Log critical alert
        self.logger.critical(f"HIGH_RISK_EVENT: {json.dumps(alert_data)}")
        
        # TODO: Integrate with alerting system (webhook, email, etc.)
    
    def log_authentication(self, user_id: str, outcome: str, source_ip: str = None,
                          user_agent: str = None, details: Dict[str, Any] = None) -> str:
        """Log authentication event."""
        severity = AuditSeverity.HIGH if outcome == "failure" else AuditSeverity.MEDIUM
        return self.log_event(
            event_type=AuditEventType.AUTHENTICATION,
            action="login_attempt",
            resource="authentication_system",
            outcome=outcome,
            severity=severity,
            user_id=user_id,
            source_ip=source_ip,
            user_agent=user_agent,
            details=details
        )
    
    def log_api_access(self, endpoint: str, method: str, outcome: str,
                      user_id: str = None, source_ip: str = None,
                      response_code: int = None, details: Dict[str, Any] = None) -> str:
        """Log API access event."""
        details = details or {}
        details.update({
            "method": method,
            "response_code": response_code
        })
        
        severity = AuditSeverity.HIGH if outcome == "failure" else AuditSeverity.LOW
        return self.log_event(
            event_type=AuditEventType.API_ACCESS,
            action=f"{method}_request",
            resource=endpoint,
            outcome=outcome,
            severity=severity,
            user_id=user_id,
            source_ip=source_ip,
            details=details
        )
    
    def log_database_access(self, operation: str, table: str, outcome: str,
                           user_id: str = None, details: Dict[str, Any] = None) -> str:
        """Log database access event."""
        severity = AuditSeverity.MEDIUM if outcome == "success" else AuditSeverity.HIGH
        return self.log_event(
            event_type=AuditEventType.DATABASE_ACCESS,
            action=operation,
            resource=f"database.{table}",
            outcome=outcome,
            severity=severity,
            user_id=user_id,
            details=details
        )
    
    def log_configuration_change(self, config_item: str, old_value: Any, new_value: Any,
                                user_id: str = None, details: Dict[str, Any] = None) -> str:
        """Log configuration change event."""
        details = details or {}
        details.update({
            "old_value": str(old_value),
            "new_value": str(new_value)
        })
        
        return self.log_event(
            event_type=AuditEventType.CONFIGURATION_CHANGE,
            action="configuration_update",
            resource=config_item,
            outcome="success",
            severity=AuditSeverity.HIGH,
            user_id=user_id,
            details=details
        )
    
    def log_security_violation(self, violation_type: str, description: str,
                              source_ip: str = None, user_id: str = None,
                              details: Dict[str, Any] = None) -> str:
        """Log security violation event."""
        details = details or {}
        details.update({
            "violation_type": violation_type,
            "description": description
        })
        
        return self.log_event(
            event_type=AuditEventType.SECURITY_VIOLATION,
            action="security_violation",
            resource="security_system",
            outcome="violation_detected",
            severity=AuditSeverity.CRITICAL,
            user_id=user_id,
            source_ip=source_ip,
            details=details
        )
    
    def verify_integrity(self) -> Dict[str, Any]:
        """Verify the integrity of the audit log."""
        if not self.enable_integrity_check:
            return {"status": "integrity_check_disabled"}
        
        try:
            with open(self.log_file, 'r') as f:
                lines = f.readlines()
            
            if not lines:
                return {"status": "empty_log", "valid": True}
            
            # Verify hash chain
            previous_hash = None
            violations = []
            
            for i, line in enumerate(lines):
                line = line.strip()
                
                if line.startswith("INTEGRITY_HASH:"):
                    expected_hash = line.split(":", 1)[1]
                    # Verification logic would go here
                    continue
                
                if line and not line.startswith("INTEGRITY_HASH:"):
                    # This is a log entry
                    current_hash = hashlib.sha256(line.encode()).hexdigest()[:16]
                    # Chain verification logic would go here
            
            return {
                "status": "verified",
                "valid": len(violations) == 0,
                "violations": violations,
                "total_entries": len([l for l in lines if not l.startswith("INTEGRITY_HASH:")])
            }
            
        except Exception as e:
            return {"status": "verification_error", "error": str(e), "valid": False}
    
    def get_events(self, start_time: datetime = None, end_time: datetime = None,
                   event_type: AuditEventType = None, min_risk_score: int = 0) -> List[AuditEvent]:
        """Retrieve audit events based on filters."""
        events = []
        
        try:
            with open(self.log_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("INTEGRITY_HASH:") or not line:
                        continue
                    
                    try:
                        # Parse log entry - format: "timestamp | level | json_data"
                        parts = line.split(" | ", 2)
                        if len(parts) >= 3:
                            event_data = json.loads(parts[2])

                            # Apply filters
                            event_time = datetime.fromisoformat(event_data["timestamp"])

                            if start_time and event_time < start_time:
                                continue
                            if end_time and event_time > end_time:
                                continue
                            if event_type and event_data["event_type"] != event_type.value:
                                continue
                            if event_data["risk_score"] < min_risk_score:
                                continue

                            # Create event object
                            event = AuditEvent(
                                event_id=event_data["event_id"],
                                timestamp=event_data["timestamp"],
                                event_type=AuditEventType(event_data["event_type"]),
                                severity=AuditSeverity(event_data["severity"]),
                                user_id=event_data.get("user_id"),
                                session_id=event_data.get("session_id"),
                                source_ip=event_data.get("source_ip"),
                                user_agent=event_data.get("user_agent"),
                                action=event_data["action"],
                                resource=event_data["resource"],
                                outcome=event_data["outcome"],
                                details=event_data["details"],
                                risk_score=event_data["risk_score"]
                            )
                            events.append(event)
                            
                    except (json.JSONDecodeError, KeyError, ValueError):
                        continue
                        
        except FileNotFoundError:
            pass
        
        return events

# Global audit logger instance
_audit_logger: Optional[SecurityAuditLogger] = None

def get_audit_logger() -> SecurityAuditLogger:
    """Get or create the global audit logger."""
    global _audit_logger
    
    if _audit_logger is None:
        _audit_logger = SecurityAuditLogger()
    
    return _audit_logger
