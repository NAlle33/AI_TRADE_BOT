-- Paper Trading Database Schema (Normalized, SQLite-compatible)
-- UTC-only timestamps
-- Idempotency and uniqueness constraints included

PRAGMA foreign_keys = ON;

-- Bars (finalized)
CREATE TABLE IF NOT EXISTS bars (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol TEXT NOT NULL,
  timeframe TEXT NOT NULL,
  open REAL NOT NULL,
  high REAL NOT NULL,
  low REAL NOT NULL,
  close REAL NOT NULL,
  volume REAL,
  end_time_utc TEXT NOT NULL -- ISO 8601 UTC
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_bars_unique ON bars(symbol, timeframe, end_time_utc);

-- Signals generated off finalized bars
CREATE TABLE IF NOT EXISTS signals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bar_id INTEGER NOT NULL,
  signal_type TEXT NOT NULL,
  confidence REAL,
  model_output_json TEXT,
  created_at_utc TEXT NOT NULL,
  FOREIGN KEY(bar_id) REFERENCES bars(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_signals_bar_id ON signals(bar_id);

-- Orders (simulated)
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  signal_id INTEGER NOT NULL,
  symbol TEXT NOT NULL,
  side TEXT NOT NULL, -- BUY/SELL
  qty REAL NOT NULL,
  price REAL,
  status TEXT NOT NULL, -- PENDING/FILLED/CANCELLED
  created_at_utc TEXT NOT NULL,
  FOREIGN KEY(signal_id) REFERENCES signals(id) ON DELETE CASCADE
);

-- Fills (simulated execution results)
CREATE TABLE IF NOT EXISTS fills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL,
  qty REAL NOT NULL,
  price REAL NOT NULL,
  fee REAL DEFAULT 0,
  created_at_utc TEXT NOT NULL,
  FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_fills_order_id ON fills(order_id);

-- Positions (snapshot of current per-symbol position)
CREATE TABLE IF NOT EXISTS positions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol TEXT NOT NULL,
  qty REAL NOT NULL,
  avg_price REAL NOT NULL,
  realized_pnl REAL DEFAULT 0,
  status TEXT NOT NULL, -- OPEN/CLOSED
  updated_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_positions_symbol ON positions(symbol);

-- Portfolio snapshots (per bar)
CREATE TABLE IF NOT EXISTS portfolio_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bar_id INTEGER NOT NULL,
  total_value REAL NOT NULL,
  cash REAL NOT NULL,
  unrealized_pnl REAL NOT NULL,
  exposure REAL,
  created_at_utc TEXT NOT NULL,
  FOREIGN KEY(bar_id) REFERENCES bars(id) ON DELETE CASCADE
);

-- Performance metrics (derived)
CREATE TABLE IF NOT EXISTS performance_metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bar_id INTEGER NOT NULL,
  sharpe REAL,
  sortino REAL,
  max_drawdown REAL,
  win_rate REAL,
  created_at_utc TEXT NOT NULL,
  FOREIGN KEY(bar_id) REFERENCES bars(id) ON DELETE CASCADE
);

-- Executions idempotency guard
CREATE TABLE IF NOT EXISTS executions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol TEXT NOT NULL,
  timeframe TEXT NOT NULL,
  bar_end_time_utc TEXT NOT NULL,
  signal_id INTEGER,
  UNIQUE(symbol, timeframe, bar_end_time_utc)
);

-- Alert history for dashboard and analytics
CREATE TABLE IF NOT EXISTS alert_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  alert_type TEXT NOT NULL, -- signal, performance, error, system
  priority TEXT NOT NULL,   -- low, medium, high, critical
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  details_json TEXT,        -- JSON serialized details
  correlation_id TEXT,
  timestamp_utc TEXT NOT NULL,
  sent_via_email BOOLEAN DEFAULT 0,
  sent_via_sms BOOLEAN DEFAULT 0,
  delivery_status TEXT DEFAULT 'pending', -- pending, sent, failed, partial
  created_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alert_history_type ON alert_history(alert_type);
CREATE INDEX IF NOT EXISTS idx_alert_history_priority ON alert_history(priority);
CREATE INDEX IF NOT EXISTS idx_alert_history_timestamp ON alert_history(timestamp_utc);
CREATE INDEX IF NOT EXISTS idx_alert_history_correlation ON alert_history(correlation_id);

-- Alert statistics for analytics
CREATE TABLE IF NOT EXISTS alert_statistics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date_utc TEXT NOT NULL,   -- YYYY-MM-DD format
  alert_type TEXT NOT NULL,
  priority TEXT NOT NULL,
  count INTEGER DEFAULT 0,
  delivery_success_rate REAL DEFAULT 0.0,
  avg_response_time_ms INTEGER DEFAULT 0,
  created_at_utc TEXT NOT NULL,
  UNIQUE(date_utc, alert_type, priority)
);
CREATE INDEX IF NOT EXISTS idx_alert_stats_date ON alert_statistics(date_utc);
CREATE INDEX IF NOT EXISTS idx_alert_stats_type ON alert_statistics(alert_type);

