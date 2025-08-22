#!/bin/bash
#
# Process Management Script for Paper Trading Bot.
#
# This script provides:
# - Daemonization with proper process management
# - Automatic restart on failure
# - Log rotation and cleanup
# - Environment variable management
# - Health monitoring integration
# - Graceful shutdown handling
#
# Usage:
#     ./scripts/run_paper_bot.sh [start|stop|restart|status|health]
#

set -euo pipefail

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
BOT_SCRIPT="$PROJECT_ROOT/paper_trading_bot_async.py"
PID_FILE="$PROJECT_ROOT/logs/paper_bot.pid"
LOG_DIR="$PROJECT_ROOT/logs"
LOG_FILE="$LOG_DIR/paper_bot.log"
ERROR_LOG="$LOG_DIR/paper_bot_error.log"
CONFIG_FILE="$PROJECT_ROOT/config/paper_trading_config.yaml"

# Process management settings
MAX_RESTARTS=5
RESTART_DELAY=10
HEALTH_CHECK_INTERVAL=60
MAX_LOG_SIZE="100M"
MAX_LOG_FILES=10

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1" | tee -a "$LOG_FILE"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1" | tee -a "$LOG_FILE"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1" | tee -a "$ERROR_LOG"
}

log_debug() {
    echo -e "${BLUE}[DEBUG]${NC} $1" | tee -a "$LOG_FILE"
}

# Setup logging directory
setup_logging() {
    mkdir -p "$LOG_DIR"
    
    # Setup log rotation
    if command -v logrotate >/dev/null 2>&1; then
        cat > "$LOG_DIR/logrotate.conf" << EOF
$LOG_FILE $ERROR_LOG {
    size $MAX_LOG_SIZE
    rotate $MAX_LOG_FILES
    compress
    delaycompress
    missingok
    notifempty
    create 644 $(whoami) $(whoami)
}
EOF
    fi
}

# Environment setup
setup_environment() {
    log_info "Setting up environment..."

    # Set Python path
    export PYTHONPATH="$PROJECT_ROOT:${PYTHONPATH:-}"

    # Load environment variables from .env if it exists
    if [[ -f "$PROJECT_ROOT/.env" ]]; then
        log_info "Loading environment from .env file"
        set -a
        source "$PROJECT_ROOT/.env"
        set +a
    else
        log_warn "No .env file found at $PROJECT_ROOT/.env"
    fi

    # Validate environment using Python utility
    log_info "Validating environment configuration..."
    if python3 -c "
from utils.environment_loader import validate_trading_environment
result = validate_trading_environment()
if not result.is_valid:
    print(f'Missing required variables: {result.missing_required}')
    exit(1)
if result.warnings:
    print(f'Warnings: {result.warnings}')
print('Environment validation passed')
" 2>/dev/null; then
        log_info "Environment validation passed"
    else
        log_warn "Environment validation failed or utility unavailable, proceeding with basic checks"

        # Fallback to basic validation
        if [[ -z "${TWELVE_DATA_API_KEY:-}" ]]; then
            log_warn "TWELVE_DATA_API_KEY not set - bot will run in replay mode"
        fi
    fi

    # Set default values
    export TWELVE_DATA_WS_URL="${TWELVE_DATA_WS_URL:-wss://ws.twelvedata.com/v1/quotes/price}"
    export TWELVE_DATA_BACKFILL_MINUTES="${TWELVE_DATA_BACKFILL_MINUTES:-120}"
    export ENVIRONMENT="${ENVIRONMENT:-development}"
}

# Check if bot is running
is_running() {
    if [[ -f "$PID_FILE" ]]; then
        local pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            return 0
        else
            log_warn "Stale PID file found, removing..."
            rm -f "$PID_FILE"
            return 1
        fi
    fi
    return 1
}

# Get bot status
get_status() {
    if is_running; then
        local pid=$(cat "$PID_FILE")
        local uptime=$(ps -o etime= -p "$pid" | tr -d ' ')
        echo -e "${GREEN}Running${NC} (PID: $pid, Uptime: $uptime)"
        return 0
    else
        echo -e "${RED}Stopped${NC}"
        return 1
    fi
}

# Start the bot
start_bot() {
    if is_running; then
        log_warn "Bot is already running (PID: $(cat "$PID_FILE"))"
        return 1
    fi
    
    log_info "Starting Paper Trading Bot..."
    setup_environment
    
    # Start bot in background with nohup
    nohup python3 "$BOT_SCRIPT" --live \
        > "$LOG_FILE" 2> "$ERROR_LOG" &
    
    local pid=$!
    echo "$pid" > "$PID_FILE"
    
    # Wait a moment to check if it started successfully
    sleep 2
    if kill -0 "$pid" 2>/dev/null; then
        log_info "Bot started successfully (PID: $pid)"
        return 0
    else
        log_error "Bot failed to start"
        rm -f "$PID_FILE"
        return 1
    fi
}

# Stop the bot
stop_bot() {
    if ! is_running; then
        log_warn "Bot is not running"
        return 1
    fi
    
    local pid=$(cat "$PID_FILE")
    log_info "Stopping Paper Trading Bot (PID: $pid)..."
    
    # Send SIGTERM for graceful shutdown
    kill -TERM "$pid"
    
    # Wait for graceful shutdown
    local count=0
    while kill -0 "$pid" 2>/dev/null && [[ $count -lt 30 ]]; do
        sleep 1
        ((count++))
    done
    
    # Force kill if still running
    if kill -0 "$pid" 2>/dev/null; then
        log_warn "Graceful shutdown failed, force killing..."
        kill -KILL "$pid"
        sleep 1
    fi
    
    rm -f "$PID_FILE"
    log_info "Bot stopped"
}

# Restart the bot
restart_bot() {
    log_info "Restarting Paper Trading Bot..."
    stop_bot
    sleep 2
    start_bot
}

# Run health check
run_health_check() {
    log_info "Running health check..."
    python3 "$PROJECT_ROOT/scripts/health_check.py" --format summary
}

# Monitor bot with automatic restart
monitor_bot() {
    local restart_count=0
    
    log_info "Starting bot monitoring (max restarts: $MAX_RESTARTS)"
    
    while [[ $restart_count -lt $MAX_RESTARTS ]]; do
        if ! is_running; then
            log_warn "Bot is not running, attempting restart ($((restart_count + 1))/$MAX_RESTARTS)"
            
            if start_bot; then
                log_info "Bot restarted successfully"
                restart_count=0  # Reset counter on successful restart
            else
                log_error "Failed to restart bot"
                ((restart_count++))
                
                if [[ $restart_count -ge $MAX_RESTARTS ]]; then
                    log_error "Maximum restart attempts reached, giving up"
                    exit 1
                fi
                
                log_info "Waiting $RESTART_DELAY seconds before next attempt..."
                sleep $RESTART_DELAY
            fi
        else
            # Bot is running, perform health check
            if ! run_health_check >/dev/null 2>&1; then
                log_warn "Health check failed, but bot is still running"
            fi
        fi
        
        sleep $HEALTH_CHECK_INTERVAL
    done
}

# Rotate logs manually
rotate_logs() {
    log_info "Rotating logs..."
    
    if [[ -f "$LOG_FILE" ]]; then
        mv "$LOG_FILE" "$LOG_FILE.$(date +%Y%m%d_%H%M%S)"
        touch "$LOG_FILE"
    fi
    
    if [[ -f "$ERROR_LOG" ]]; then
        mv "$ERROR_LOG" "$ERROR_LOG.$(date +%Y%m%d_%H%M%S)"
        touch "$ERROR_LOG"
    fi
    
    # Compress old logs
    find "$LOG_DIR" -name "*.log.*" -type f ! -name "*.gz" -exec gzip {} \;
    
    # Remove old compressed logs
    find "$LOG_DIR" -name "*.log.*.gz" -type f -mtime +30 -delete
    
    log_info "Log rotation complete"
}

# Main command handler
main() {
    setup_logging
    
    case "${1:-}" in
        start)
            start_bot
            ;;
        stop)
            stop_bot
            ;;
        restart)
            restart_bot
            ;;
        status)
            get_status
            ;;
        health)
            run_health_check
            ;;
        monitor)
            monitor_bot
            ;;
        rotate-logs)
            rotate_logs
            ;;
        *)
            echo "Usage: $0 {start|stop|restart|status|health|monitor|rotate-logs}"
            echo ""
            echo "Commands:"
            echo "  start       Start the paper trading bot"
            echo "  stop        Stop the paper trading bot"
            echo "  restart     Restart the paper trading bot"
            echo "  status      Show bot status"
            echo "  health      Run health check"
            echo "  monitor     Start monitoring with auto-restart"
            echo "  rotate-logs Manually rotate log files"
            exit 1
            ;;
    esac
}

# Handle signals for graceful shutdown
trap 'log_info "Received signal, shutting down..."; stop_bot; exit 0' SIGTERM SIGINT

# Run main function
main "$@"
