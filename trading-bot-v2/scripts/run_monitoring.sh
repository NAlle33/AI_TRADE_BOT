#!/bin/bash

# Automated System Monitoring Script for Paper Trading Bot
# This script runs the system monitor periodically and logs results

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
LOG_DIR="$PROJECT_DIR/logs"
MONITOR_LOG="$LOG_DIR/monitoring.log"
PID_FILE="$LOG_DIR/monitoring.pid"

# Ensure log directory exists
mkdir -p "$LOG_DIR"

# Function to log with timestamp
log_message() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$MONITOR_LOG"
}

# Function to check if monitoring is already running
is_monitoring_running() {
    if [ -f "$PID_FILE" ]; then
        local pid=$(cat "$PID_FILE")
        if ps -p "$pid" > /dev/null 2>&1; then
            return 0  # Running
        else
            rm -f "$PID_FILE"  # Clean up stale PID file
            return 1  # Not running
        fi
    fi
    return 1  # Not running
}

# Function to start monitoring
start_monitoring() {
    if is_monitoring_running; then
        log_message "Monitoring is already running (PID: $(cat "$PID_FILE"))"
        exit 1
    fi
    
    log_message "Starting automated system monitoring..."
    
    # Store PID
    echo $$ > "$PID_FILE"
    
    # Trap signals for clean shutdown
    trap 'log_message "Monitoring stopped"; rm -f "$PID_FILE"; exit 0' SIGTERM SIGINT
    
    # Main monitoring loop
    while true; do
        log_message "Running system health check..."
        
        # Run system monitor and capture output
        cd "$PROJECT_DIR"
        if "$PROJECT_DIR/venv/bin/python" scripts/system_monitor.py --once --log-level INFO >> "$MONITOR_LOG" 2>&1; then
            log_message "Health check completed successfully"
        else
            log_message "Health check failed with error code $?"
        fi
        
        # Wait 5 minutes (300 seconds) before next check
        sleep 300
    done
}

# Function to stop monitoring
stop_monitoring() {
    if ! is_monitoring_running; then
        log_message "Monitoring is not running"
        exit 1
    fi
    
    local pid=$(cat "$PID_FILE")
    log_message "Stopping monitoring (PID: $pid)..."
    
    kill "$pid"
    rm -f "$PID_FILE"
    log_message "Monitoring stopped"
}

# Function to show monitoring status
status_monitoring() {
    if is_monitoring_running; then
        local pid=$(cat "$PID_FILE")
        log_message "Monitoring is running (PID: $pid)"
        
        # Show recent log entries
        echo "Recent monitoring activity:"
        tail -n 10 "$MONITOR_LOG"
    else
        log_message "Monitoring is not running"
    fi
}

# Main script logic
case "${1:-start}" in
    start)
        start_monitoring
        ;;
    stop)
        stop_monitoring
        ;;
    restart)
        stop_monitoring
        sleep 2
        start_monitoring
        ;;
    status)
        status_monitoring
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status}"
        echo "  start   - Start automated monitoring (default)"
        echo "  stop    - Stop automated monitoring"
        echo "  restart - Restart automated monitoring"
        echo "  status  - Show monitoring status"
        exit 1
        ;;
esac
