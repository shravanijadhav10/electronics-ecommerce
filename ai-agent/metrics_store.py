"""
Metrics Storage using SQLite for time-series data
"""
import sqlite3
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import threading


@dataclass
class ContainerMetric:
    """Container metrics data point"""
    container_name: str
    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    memory_usage_mb: float
    network_rx_bytes: int
    network_tx_bytes: int
    block_read_bytes: int
    block_write_bytes: int
    status: str
    health_status: Optional[str] = None


@dataclass
class LogEvent:
    """Log event record"""
    container_name: str
    timestamp: datetime
    level: str
    message: str
    pattern_matched: Optional[str] = None


@dataclass
class Alert:
    """Alert record"""
    id: Optional[int]
    container_name: str
    timestamp: datetime
    alert_type: str
    severity: str
    message: str
    resolved: bool = False
    resolved_at: Optional[datetime] = None


class MetricsStore:
    """SQLite-based metrics storage"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._local = threading.local()
        self._init_db()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection"""
        if not hasattr(self._local, 'conn'):
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._local.conn.row_factory = sqlite3.Row
        return self._local.conn
    
    def _init_db(self):
        """Initialize database schema"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # Container metrics table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS container_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                container_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                cpu_percent REAL,
                memory_percent REAL,
                memory_usage_mb REAL,
                network_rx_bytes INTEGER,
                network_tx_bytes INTEGER,
                block_read_bytes INTEGER,
                block_write_bytes INTEGER,
                status TEXT,
                health_status TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Log events table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS log_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                container_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                level TEXT,
                message TEXT,
                pattern_matched TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Alerts table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                container_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                alert_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT,
                resolved BOOLEAN DEFAULT FALSE,
                resolved_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Restart history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS restart_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                container_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                reason TEXT,
                success BOOLEAN,
                error_message TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Predictions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                container_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                prediction_type TEXT NOT NULL,
                confidence REAL,
                predicted_time DATETIME,
                details TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_metrics_container_time ON container_metrics(container_name, timestamp)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_container_time ON log_events(container_name, timestamp)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_alerts_container ON alerts(container_name, resolved)")
        
        conn.commit()
    
    def store_metric(self, metric: ContainerMetric):
        """Store a container metric"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO container_metrics 
            (container_name, timestamp, cpu_percent, memory_percent, memory_usage_mb,
             network_rx_bytes, network_tx_bytes, block_read_bytes, block_write_bytes,
             status, health_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            metric.container_name, metric.timestamp, metric.cpu_percent,
            metric.memory_percent, metric.memory_usage_mb, metric.network_rx_bytes,
            metric.network_tx_bytes, metric.block_read_bytes, metric.block_write_bytes,
            metric.status, metric.health_status
        ))
        conn.commit()
    
    def store_log_event(self, event: LogEvent):
        """Store a log event"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO log_events (container_name, timestamp, level, message, pattern_matched)
            VALUES (?, ?, ?, ?, ?)
        """, (event.container_name, event.timestamp, event.level, event.message, event.pattern_matched))
        conn.commit()
    
    def create_alert(self, alert: Alert) -> int:
        """Create an alert and return its ID"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO alerts (container_name, timestamp, alert_type, severity, message)
            VALUES (?, ?, ?, ?, ?)
        """, (alert.container_name, alert.timestamp, alert.alert_type, alert.severity, alert.message))
        conn.commit()
        return cursor.lastrowid
    
    def resolve_alert(self, alert_id: int):
        """Mark an alert as resolved"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE alerts SET resolved = TRUE, resolved_at = ? WHERE id = ?
        """, (datetime.utcnow(), alert_id))
        conn.commit()
    
    def get_active_alerts(self, container_name: Optional[str] = None) -> List[Alert]:
        """Get active (unresolved) alerts"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        if container_name:
            cursor.execute("""
                SELECT * FROM alerts WHERE resolved = FALSE AND container_name = ?
                ORDER BY timestamp DESC
            """, (container_name,))
        else:
            cursor.execute("""
                SELECT * FROM alerts WHERE resolved = FALSE ORDER BY timestamp DESC
            """)
        
        return [Alert(
            id=row['id'],
            container_name=row['container_name'],
            timestamp=datetime.fromisoformat(row['timestamp']),
            alert_type=row['alert_type'],
            severity=row['severity'],
            message=row['message'],
            resolved=row['resolved'],
            resolved_at=datetime.fromisoformat(row['resolved_at']) if row['resolved_at'] else None
        ) for row in cursor.fetchall()]
    
    def get_metrics_history(
        self, 
        container_name: str, 
        hours: int = 1
    ) -> List[ContainerMetric]:
        """Get metrics history for a container"""
        conn = self._get_connection()
        cursor = conn.cursor()
        since = datetime.utcnow() - timedelta(hours=hours)
        
        cursor.execute("""
            SELECT * FROM container_metrics 
            WHERE container_name = ? AND timestamp > ?
            ORDER BY timestamp ASC
        """, (container_name, since))
        
        return [ContainerMetric(
            container_name=row['container_name'],
            timestamp=datetime.fromisoformat(row['timestamp']),
            cpu_percent=row['cpu_percent'],
            memory_percent=row['memory_percent'],
            memory_usage_mb=row['memory_usage_mb'],
            network_rx_bytes=row['network_rx_bytes'],
            network_tx_bytes=row['network_tx_bytes'],
            block_read_bytes=row['block_read_bytes'],
            block_write_bytes=row['block_write_bytes'],
            status=row['status'],
            health_status=row['health_status']
        ) for row in cursor.fetchall()]
    
    def record_restart(self, container_name: str, reason: str, success: bool, error_message: Optional[str] = None):
        """Record a restart attempt"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO restart_history (container_name, timestamp, reason, success, error_message)
            VALUES (?, ?, ?, ?, ?)
        """, (container_name, datetime.utcnow(), reason, success, error_message))
        conn.commit()
    
    def get_restart_count(self, container_name: str, minutes: int = 60) -> int:
        """Get restart count within time window"""
        conn = self._get_connection()
        cursor = conn.cursor()
        since = datetime.utcnow() - timedelta(minutes=minutes)
        
        cursor.execute("""
            SELECT COUNT(*) as count FROM restart_history
            WHERE container_name = ? AND timestamp > ?
        """, (container_name, since))
        
        return cursor.fetchone()['count']
    
    def store_prediction(self, container_name: str, prediction_type: str, 
                         confidence: float, predicted_time: Optional[datetime], 
                         details: Dict[str, Any]):
        """Store a failure prediction"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO predictions (container_name, timestamp, prediction_type, 
                                    confidence, predicted_time, details)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (container_name, datetime.utcnow(), prediction_type, confidence, 
              predicted_time, json.dumps(details)))
        conn.commit()
    
    def cleanup_old_data(self, retention_days: int = 7):
        """Clean up old data"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cutoff = datetime.utcnow() - timedelta(days=retention_days)
        
        cursor.execute("DELETE FROM container_metrics WHERE timestamp < ?", (cutoff,))
        cursor.execute("DELETE FROM log_events WHERE timestamp < ?", (cutoff,))
        cursor.execute("DELETE FROM restart_history WHERE timestamp < ?", (cutoff,))
        cursor.execute("DELETE FROM predictions WHERE timestamp < ?", (cutoff,))
        
        conn.commit()
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get overall statistics"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        stats = {}
        
        # Count records
        cursor.execute("SELECT COUNT(*) as count FROM container_metrics")
        stats['total_metrics'] = cursor.fetchone()['count']
        
        cursor.execute("SELECT COUNT(*) as count FROM log_events")
        stats['total_log_events'] = cursor.fetchone()['count']
        
        cursor.execute("SELECT COUNT(*) as count FROM alerts WHERE resolved = FALSE")
        stats['active_alerts'] = cursor.fetchone()['count']
        
        cursor.execute("SELECT COUNT(*) as count FROM restart_history WHERE timestamp > ?",
                      (datetime.utcnow() - timedelta(hours=24),))
        stats['restarts_24h'] = cursor.fetchone()['count']
        
        return stats
