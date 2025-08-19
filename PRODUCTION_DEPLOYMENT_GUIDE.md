# Production Deployment Guide

## Overview

This guide provides comprehensive instructions for deploying the Paper Trading System to production environments with enterprise-grade security, performance, and reliability.

## 🚀 **Quick Start**

### Prerequisites
- Linux server (Ubuntu 20.04+ recommended)
- Python 3.8+
- 4GB+ RAM
- 20GB+ disk space
- SSL certificate (for HTTPS)
- Domain name (for production access)

### 1. Environment Setup
```bash
# Clone repository
git clone https://github.com/your-org/paper-trading-system.git
cd paper-trading-system/trading-bot-v2

# Set environment variables
export ENVIRONMENT=production
export DASHBOARD_API_KEY="your-secure-32-char-api-key"
export JWT_SECRET="your-secure-32-char-jwt-secret"
export TWELVE_DATA_API_KEY="your-twelve-data-api-key"
export ALLOWED_ORIGINS="https://your-domain.com"
export TRUSTED_HOSTS="your-domain.com,localhost"
```

### 2. Automated Deployment
```bash
# Make deployment script executable
chmod +x scripts/deploy_production.sh

# Run deployment
./scripts/deploy_production.sh
```

### 3. Start Services
```bash
# Start trading bot
sudo systemctl start trading-bot

# Start dashboard
sudo systemctl start trading-dashboard

# Check status
sudo systemctl status trading-bot trading-dashboard
```

---

## 📋 **Detailed Deployment Steps**

### Step 1: Server Preparation

#### System Requirements
- **CPU**: 2+ cores
- **RAM**: 4GB minimum, 8GB recommended
- **Disk**: 20GB minimum, SSD recommended
- **Network**: Stable internet connection
- **OS**: Ubuntu 20.04 LTS or CentOS 8+

#### Install Dependencies
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install required packages
sudo apt install -y python3 python3-pip python3-venv nginx redis-server postgresql-client

# Install system monitoring tools
sudo apt install -y htop iotop nethogs
```

### Step 2: Security Configuration

#### Create Dedicated User
```bash
# Create trading bot user
sudo useradd -m -s /bin/bash tradingbot
sudo usermod -aG sudo tradingbot

# Switch to trading bot user
sudo su - tradingbot
```

#### Generate Secure Keys
```bash
# Generate API key (32+ characters)
openssl rand -hex 32

# Generate JWT secret (32+ characters)
openssl rand -hex 32

# Generate encryption key
openssl rand -hex 32
```

#### Set Environment Variables
```bash
# Create environment file
cat > ~/.env << 'EOF'
ENVIRONMENT=production
DASHBOARD_API_KEY=your-generated-api-key
JWT_SECRET=your-generated-jwt-secret
TWELVE_DATA_API_KEY=your-twelve-data-key
ALLOWED_ORIGINS=https://your-domain.com
TRUSTED_HOSTS=your-domain.com
ALERT_WEBHOOK_URL=https://your-webhook-url
ENCRYPTION_KEY=your-encryption-key
EOF

# Secure the file
chmod 600 ~/.env
```

### Step 3: Application Deployment

#### Clone and Setup
```bash
# Clone repository
git clone https://github.com/your-org/paper-trading-system.git
cd paper-trading-system/trading-bot-v2

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

#### Database Setup
```bash
# Create database directory
mkdir -p database logs backups

# Initialize database
python3 -c "
import sqlite3
from pathlib import Path

schema_path = Path('database/schema.sql')
db_path = Path('database/paper_trading.db')

with open(schema_path, 'r') as f:
    schema = f.read()

conn = sqlite3.connect(str(db_path))
conn.executescript(schema)
conn.close()
print('Database initialized')
"

# Set permissions
chmod 640 database/paper_trading.db
```

#### Configuration
```bash
# Copy production config template
cp config/production_config_template.yaml config/production_config.yaml

# Edit configuration (customize as needed)
nano config/production_config.yaml
```

### Step 4: SSL/TLS Setup

#### Option A: Let's Encrypt (Recommended)
```bash
# Install certbot
sudo apt install -y certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d your-domain.com

# Auto-renewal
sudo crontab -e
# Add: 0 12 * * * /usr/bin/certbot renew --quiet
```

#### Option B: Self-Signed (Development/Testing)
```bash
# Generate self-signed certificate
sudo mkdir -p /etc/trading-bot/ssl
sudo openssl req -x509 -newkey rsa:4096 -keyout /etc/trading-bot/ssl/key.pem \
    -out /etc/trading-bot/ssl/cert.pem -days 365 -nodes \
    -subj "/C=US/ST=State/L=City/O=Organization/CN=your-domain.com"

sudo chmod 600 /etc/trading-bot/ssl/key.pem
sudo chmod 644 /etc/trading-bot/ssl/cert.pem
```

### Step 5: Service Configuration

#### Systemd Services
```bash
# Trading bot service
sudo tee /etc/systemd/system/trading-bot.service > /dev/null << 'EOF'
[Unit]
Description=Paper Trading Bot
After=network.target
Wants=network.target

[Service]
Type=simple
User=tradingbot
Group=tradingbot
WorkingDirectory=/home/tradingbot/paper-trading-system/trading-bot-v2
Environment=ENVIRONMENT=production
EnvironmentFile=/home/tradingbot/.env
ExecStart=/home/tradingbot/paper-trading-system/trading-bot-v2/venv/bin/python paper_trading_bot_async.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

# Dashboard service
sudo tee /etc/systemd/system/trading-dashboard.service > /dev/null << 'EOF'
[Unit]
Description=Trading Dashboard API
After=network.target
Wants=network.target

[Service]
Type=simple
User=tradingbot
Group=tradingbot
WorkingDirectory=/home/tradingbot/paper-trading-system/trading-bot-v2
Environment=ENVIRONMENT=production
EnvironmentFile=/home/tradingbot/.env
ExecStart=/home/tradingbot/paper-trading-system/trading-bot-v2/venv/bin/gunicorn -w 4 -k uvicorn.workers.UvicornWorker dashboard.api:app --bind 0.0.0.0:8000
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

# Reload and enable services
sudo systemctl daemon-reload
sudo systemctl enable trading-bot trading-dashboard
```

#### Nginx Configuration
```bash
# Create nginx config
sudo tee /etc/nginx/sites-available/trading-dashboard > /dev/null << 'EOF'
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # Security headers
    add_header X-Frame-Options DENY;
    add_header X-Content-Type-Options nosniff;
    add_header X-XSS-Protection "1; mode=block";
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains";

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /ws {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
EOF

# Enable site
sudo ln -s /etc/nginx/sites-available/trading-dashboard /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### Step 6: Monitoring Setup

#### Log Rotation
```bash
# Configure log rotation
sudo tee /etc/logrotate.d/trading-bot > /dev/null << 'EOF'
/home/tradingbot/paper-trading-system/trading-bot-v2/logs/*.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    create 644 tradingbot tradingbot
    postrotate
        systemctl reload trading-bot trading-dashboard
    endscript
}
EOF
```

#### Health Monitoring
```bash
# Create health check script
cat > /home/tradingbot/health_check.sh << 'EOF'
#!/bin/bash
cd /home/tradingbot/paper-trading-system/trading-bot-v2
source venv/bin/activate
python scripts/health_check.py --format json
EOF

chmod +x /home/tradingbot/health_check.sh

# Add to crontab for regular checks
crontab -e
# Add: */5 * * * * /home/tradingbot/health_check.sh >> /var/log/trading-health.log 2>&1
```

---

## 🔧 **Configuration Reference**

### Environment Variables
| Variable | Required | Description | Example |
|----------|----------|-------------|---------|
| `ENVIRONMENT` | Yes | Deployment environment | `production` |
| `DASHBOARD_API_KEY` | Yes | API authentication key | `32-char-secure-key` |
| `JWT_SECRET` | Yes | JWT signing secret | `32-char-jwt-secret` |
| `TWELVE_DATA_API_KEY` | Yes | Market data API key | `your-api-key` |
| `ALLOWED_ORIGINS` | Yes | CORS allowed origins | `https://domain.com` |
| `TRUSTED_HOSTS` | Yes | Trusted host names | `domain.com,localhost` |
| `ALERT_WEBHOOK_URL` | No | Alert webhook URL | `https://hooks.slack.com/...` |
| `ENCRYPTION_KEY` | No | Secrets encryption key | `32-char-encryption-key` |

### Configuration Files
- `config/production_config.yaml` - Main production configuration
- `config/security_config.py` - Security settings
- `.env` - Environment variables
- `database/schema.sql` - Database schema

---

## 📊 **Monitoring & Maintenance**

### Service Management
```bash
# Check service status
sudo systemctl status trading-bot trading-dashboard

# View logs
journalctl -u trading-bot -f
journalctl -u trading-dashboard -f

# Restart services
sudo systemctl restart trading-bot trading-dashboard

# Stop services
sudo systemctl stop trading-bot trading-dashboard
```

### Health Checks
```bash
# Manual health check
cd /home/tradingbot/paper-trading-system/trading-bot-v2
source venv/bin/activate
python scripts/health_check.py

# API health check
curl -H "Authorization: Bearer your-api-key" https://your-domain.com/api/health
```

### Performance Monitoring
```bash
# System resources
htop
iotop
nethogs

# Database size
du -sh database/

# Log sizes
du -sh logs/

# Memory usage
ps aux | grep python
```

### Backup Procedures
```bash
# Database backup
cp database/paper_trading.db backups/paper_trading_$(date +%Y%m%d_%H%M%S).db

# Configuration backup
tar -czf backups/config_$(date +%Y%m%d_%H%M%S).tar.gz config/

# Automated backup script
cat > /home/tradingbot/backup.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/home/tradingbot/paper-trading-system/trading-bot-v2/backups"
DATE=$(date +%Y%m%d_%H%M%S)

# Database backup
cp database/paper_trading.db "$BACKUP_DIR/paper_trading_$DATE.db"

# Configuration backup
tar -czf "$BACKUP_DIR/config_$DATE.tar.gz" config/

# Clean old backups (keep 30 days)
find "$BACKUP_DIR" -name "*.db" -mtime +30 -delete
find "$BACKUP_DIR" -name "*.tar.gz" -mtime +30 -delete

echo "Backup completed: $DATE"
EOF

chmod +x /home/tradingbot/backup.sh

# Schedule daily backups
crontab -e
# Add: 0 2 * * * /home/tradingbot/backup.sh >> /var/log/backup.log 2>&1
```

---

## 🚨 **Troubleshooting**

### Common Issues

#### Service Won't Start
```bash
# Check logs
journalctl -u trading-bot --no-pager -l

# Check configuration
python -c "import yaml; print(yaml.safe_load(open('config/production_config.yaml')))"

# Check permissions
ls -la database/
ls -la logs/
```

#### Database Issues
```bash
# Check database integrity
sqlite3 database/paper_trading.db "PRAGMA integrity_check;"

# Check database size
du -sh database/paper_trading.db

# Vacuum database
sqlite3 database/paper_trading.db "VACUUM;"
```

#### Performance Issues
```bash
# Check system resources
free -h
df -h
top

# Check database connections
lsof -p $(pgrep -f paper_trading_bot_async.py)

# Check network connections
netstat -tulpn | grep python
```

#### SSL Certificate Issues
```bash
# Check certificate validity
openssl x509 -in /etc/letsencrypt/live/your-domain.com/fullchain.pem -text -noout

# Renew certificate
sudo certbot renew --dry-run

# Check nginx configuration
sudo nginx -t
```

### Emergency Procedures

#### System Recovery
```bash
# Stop all services
sudo systemctl stop trading-bot trading-dashboard nginx

# Restore from backup
cp backups/paper_trading_YYYYMMDD_HHMMSS.db database/paper_trading.db

# Start services
sudo systemctl start nginx trading-dashboard trading-bot
```

#### Security Incident Response
```bash
# Check audit logs
tail -f logs/security_audit.log

# Check system logs
journalctl --since "1 hour ago" | grep -i security

# Rotate API keys (update environment variables and restart)
sudo systemctl restart trading-bot trading-dashboard
```

---

## 📞 **Support & Maintenance**

### Regular Maintenance Tasks
- **Daily**: Check service status and logs
- **Weekly**: Review performance metrics and alerts
- **Monthly**: Update dependencies and security patches
- **Quarterly**: Full system backup and disaster recovery test

### Monitoring Checklist
- [ ] Services running and healthy
- [ ] Database size within limits
- [ ] Log rotation working
- [ ] SSL certificates valid
- [ ] Backup procedures working
- [ ] Security alerts reviewed
- [ ] Performance metrics normal

### Contact Information
- **System Administrator**: admin@your-org.com
- **Security Team**: security@your-org.com
- **Emergency Contact**: +1-XXX-XXX-XXXX

---

## 🔄 **Updates & Upgrades**

### Application Updates
```bash
# Backup current version
cp -r /home/tradingbot/paper-trading-system /home/tradingbot/paper-trading-system.backup

# Pull updates
cd /home/tradingbot/paper-trading-system
git pull origin main

# Update dependencies
cd trading-bot-v2
source venv/bin/activate
pip install -r requirements.txt

# Run tests
python -m pytest tests/

# Restart services
sudo systemctl restart trading-bot trading-dashboard
```

### System Updates
```bash
# Update system packages
sudo apt update && sudo apt upgrade -y

# Update Python packages
pip list --outdated
pip install --upgrade package-name

# Reboot if kernel updated
sudo reboot
```

This deployment guide ensures a secure, reliable, and maintainable production deployment of the Paper Trading System.

---

## 📚 **Additional Resources**

### Documentation Files
- `PRODUCTION_READINESS_ASSESSMENT.md` - Comprehensive system assessment
- `PRODUCTION_OPTIMIZATION_SUMMARY.md` - Summary of all optimizations
- `PAPER_TRADING_IMPROVEMENTS_VERIFICATION_REPORT.md` - Implementation verification
- `config/production_config_template.yaml` - Configuration template
- `scripts/deploy_production.sh` - Automated deployment script

### Key Implementation Files
- `config/security_config.py` - Security configuration management
- `config/environment_manager.py` - Environment-specific configuration
- `database/connection_pool.py` - Database connection pooling
- `monitoring/production_monitor.py` - Production monitoring system
- `security/audit_logger.py` - Security audit logging
- `dashboard/api.py` - Secured dashboard API
- `tests/integration/test_production_integration.py` - Integration tests

### Architecture Overview
The production system includes:
- **Security Layer**: Authentication, authorization, encryption, audit logging
- **Performance Layer**: Connection pooling, caching, async processing
- **Monitoring Layer**: Metrics collection, alerting, health checks
- **Configuration Layer**: Environment-specific settings, secrets management
- **Deployment Layer**: Automated deployment, service management, SSL/TLS

The system is designed for enterprise-grade reliability, security, and performance.
