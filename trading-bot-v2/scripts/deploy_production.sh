#!/bin/bash
# Production Deployment Script for Paper Trading System
# This script handles secure deployment with proper configuration and monitoring

set -euo pipefail  # Exit on error, undefined vars, pipe failures

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
ENVIRONMENT="${ENVIRONMENT:-production}"
LOG_FILE="/var/log/trading-bot/deployment.log"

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
    echo -e "${RED}[ERROR]${NC} $1" | tee -a "$LOG_FILE"
}

log_debug() {
    if [[ "${DEBUG:-false}" == "true" ]]; then
        echo -e "${BLUE}[DEBUG]${NC} $1" | tee -a "$LOG_FILE"
    fi
}

# Error handling
cleanup() {
    local exit_code=$?
    if [[ $exit_code -ne 0 ]]; then
        log_error "Deployment failed with exit code $exit_code"
        log_info "Check logs at $LOG_FILE for details"
    fi
    exit $exit_code
}

trap cleanup EXIT

# Validation functions
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    # Check if running as appropriate user
    if [[ $EUID -eq 0 ]]; then
        log_error "Do not run this script as root for security reasons"
        exit 1
    fi
    
    # Check required commands
    local required_commands=("python3" "pip" "systemctl" "nginx" "openssl")
    for cmd in "${required_commands[@]}"; do
        if ! command -v "$cmd" &> /dev/null; then
            log_error "Required command not found: $cmd"
            exit 1
        fi
    done
    
    # Check Python version
    local python_version=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
    if [[ $(echo "$python_version < 3.8" | bc -l) -eq 1 ]]; then
        log_error "Python 3.8+ required, found $python_version"
        exit 1
    fi
    
    log_info "Prerequisites check passed"
}

validate_environment() {
    log_info "Validating environment configuration..."
    
    # Required environment variables for production
    local required_vars=(
        "DASHBOARD_API_KEY"
        "JWT_SECRET"
        "TWELVE_DATA_API_KEY"
        "ALLOWED_ORIGINS"
        "TRUSTED_HOSTS"
    )
    
    local missing_vars=()
    for var in "${required_vars[@]}"; do
        if [[ -z "${!var:-}" ]]; then
            missing_vars+=("$var")
        fi
    done
    
    if [[ ${#missing_vars[@]} -gt 0 ]]; then
        log_error "Missing required environment variables:"
        printf '%s\n' "${missing_vars[@]}"
        log_error "Set these variables before deployment"
        exit 1
    fi
    
    # Validate API key strength
    if [[ ${#DASHBOARD_API_KEY} -lt 32 ]]; then
        log_error "DASHBOARD_API_KEY must be at least 32 characters long"
        exit 1
    fi
    
    if [[ ${#JWT_SECRET} -lt 32 ]]; then
        log_error "JWT_SECRET must be at least 32 characters long"
        exit 1
    fi
    
    log_info "Environment validation passed"
}

setup_directories() {
    log_info "Setting up directory structure..."
    
    # Create required directories
    local directories=(
        "/var/log/trading-bot"
        "/var/lib/trading-bot"
        "/etc/trading-bot"
        "$PROJECT_ROOT/logs"
        "$PROJECT_ROOT/backups"
        "$PROJECT_ROOT/database"
    )
    
    for dir in "${directories[@]}"; do
        if [[ ! -d "$dir" ]]; then
            sudo mkdir -p "$dir"
            sudo chown "$USER:$USER" "$dir"
            sudo chmod 755 "$dir"
            log_debug "Created directory: $dir"
        fi
    done
    
    log_info "Directory setup completed"
}

install_dependencies() {
    log_info "Installing Python dependencies..."
    
    # Create virtual environment if it doesn't exist
    if [[ ! -d "$PROJECT_ROOT/venv" ]]; then
        python3 -m venv "$PROJECT_ROOT/venv"
        log_info "Created virtual environment"
    fi
    
    # Activate virtual environment
    source "$PROJECT_ROOT/venv/bin/activate"
    
    # Upgrade pip
    pip install --upgrade pip
    
    # Install dependencies
    pip install -r "$PROJECT_ROOT/requirements.txt"
    
    # Install additional production dependencies
    pip install gunicorn supervisor redis
    
    log_info "Dependencies installed successfully"
}

setup_ssl_certificates() {
    log_info "Setting up SSL certificates..."
    
    local ssl_dir="/etc/trading-bot/ssl"
    sudo mkdir -p "$ssl_dir"
    
    # Check if certificates already exist
    if [[ -f "$ssl_dir/cert.pem" && -f "$ssl_dir/key.pem" ]]; then
        log_info "SSL certificates already exist"
        return
    fi
    
    # Generate self-signed certificate for development/testing
    # In production, replace with proper certificates from CA
    sudo openssl req -x509 -newkey rsa:4096 -keyout "$ssl_dir/key.pem" \
        -out "$ssl_dir/cert.pem" -days 365 -nodes \
        -subj "/C=US/ST=State/L=City/O=Organization/CN=localhost"
    
    sudo chmod 600 "$ssl_dir/key.pem"
    sudo chmod 644 "$ssl_dir/cert.pem"
    
    log_warn "Using self-signed certificate. Replace with proper CA certificate in production."
}

configure_database() {
    log_info "Configuring database..."
    
    # Initialize database schema
    cd "$PROJECT_ROOT"
    source venv/bin/activate
    
    python3 -c "
import sqlite3
from pathlib import Path

schema_path = Path('database/schema.sql')
db_path = Path('database/paper_trading.db')

if schema_path.exists():
    with open(schema_path, 'r') as f:
        schema = f.read()
    
    conn = sqlite3.connect(str(db_path))
    conn.executescript(schema)
    conn.close()
    print('Database schema initialized')
else:
    print('Schema file not found')
"
    
    # Set proper permissions
    chmod 640 "$PROJECT_ROOT/database/paper_trading.db"
    
    log_info "Database configuration completed"
}

setup_systemd_service() {
    log_info "Setting up systemd service..."
    
    # Create systemd service file
    sudo tee /etc/systemd/system/trading-bot.service > /dev/null <<EOF
[Unit]
Description=Paper Trading Bot
After=network.target
Wants=network.target

[Service]
Type=simple
User=$USER
Group=$USER
WorkingDirectory=$PROJECT_ROOT
Environment=ENVIRONMENT=production
Environment=PYTHONPATH=$PROJECT_ROOT
ExecStart=$PROJECT_ROOT/venv/bin/python paper_trading_bot_async.py
ExecReload=/bin/kill -HUP \$MAINPID
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal
SyslogIdentifier=trading-bot

# Security settings
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$PROJECT_ROOT/logs $PROJECT_ROOT/database $PROJECT_ROOT/backups

[Install]
WantedBy=multi-user.target
EOF
    
    # Create dashboard service
    sudo tee /etc/systemd/system/trading-dashboard.service > /dev/null <<EOF
[Unit]
Description=Trading Dashboard API
After=network.target
Wants=network.target

[Service]
Type=simple
User=$USER
Group=$USER
WorkingDirectory=$PROJECT_ROOT
Environment=ENVIRONMENT=production
Environment=PYTHONPATH=$PROJECT_ROOT
ExecStart=$PROJECT_ROOT/venv/bin/gunicorn -w 4 -k uvicorn.workers.UvicornWorker dashboard.api:app --bind 0.0.0.0:8000
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal
SyslogIdentifier=trading-dashboard

[Install]
WantedBy=multi-user.target
EOF
    
    # Reload systemd and enable services
    sudo systemctl daemon-reload
    sudo systemctl enable trading-bot.service
    sudo systemctl enable trading-dashboard.service
    
    log_info "Systemd services configured"
}

setup_monitoring() {
    log_info "Setting up monitoring and logging..."
    
    # Configure log rotation
    sudo tee /etc/logrotate.d/trading-bot > /dev/null <<EOF
$PROJECT_ROOT/logs/*.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    create 644 $USER $USER
    postrotate
        systemctl reload trading-bot trading-dashboard
    endscript
}
EOF
    
    log_info "Monitoring setup completed"
}

run_security_checks() {
    log_info "Running security checks..."
    
    # Check file permissions
    find "$PROJECT_ROOT" -name "*.py" -exec chmod 644 {} \;
    find "$PROJECT_ROOT" -name "*.sh" -exec chmod 755 {} \;
    
    # Secure configuration files
    if [[ -f "$PROJECT_ROOT/config/production_config.yaml" ]]; then
        chmod 600 "$PROJECT_ROOT/config/production_config.yaml"
    fi
    
    # Check for sensitive data in logs
    if grep -r "password\|secret\|key" "$PROJECT_ROOT/logs/" 2>/dev/null; then
        log_warn "Potential sensitive data found in logs"
    fi
    
    log_info "Security checks completed"
}

deploy() {
    log_info "Starting production deployment..."
    
    check_prerequisites
    validate_environment
    setup_directories
    install_dependencies
    setup_ssl_certificates
    configure_database
    setup_systemd_service
    setup_monitoring
    run_security_checks
    
    log_info "Deployment completed successfully!"
    log_info "To start the services:"
    log_info "  sudo systemctl start trading-bot"
    log_info "  sudo systemctl start trading-dashboard"
    log_info ""
    log_info "To check status:"
    log_info "  sudo systemctl status trading-bot"
    log_info "  sudo systemctl status trading-dashboard"
    log_info ""
    log_info "To view logs:"
    log_info "  journalctl -u trading-bot -f"
    log_info "  journalctl -u trading-dashboard -f"
}

# Main execution
main() {
    if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
        echo "Usage: $0 [--help]"
        echo "Deploy the Paper Trading System to production"
        echo ""
        echo "Environment variables required:"
        echo "  DASHBOARD_API_KEY    - API key for dashboard access"
        echo "  JWT_SECRET          - Secret for JWT token signing"
        echo "  TWELVE_DATA_API_KEY - API key for market data"
        echo "  ALLOWED_ORIGINS     - Comma-separated list of allowed origins"
        echo "  TRUSTED_HOSTS       - Comma-separated list of trusted hosts"
        exit 0
    fi
    
    deploy
}

main "$@"
