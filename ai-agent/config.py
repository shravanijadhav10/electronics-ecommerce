"""
AI Container Monitoring Agent Configuration
"""
import os
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class ContainerConfig:
    """Configuration for a monitored container"""
    name: str
    health_endpoint: Optional[str] = None
    critical: bool = True
    max_restart_attempts: int = 3
    restart_cooldown_seconds: int = 60
    memory_threshold_percent: float = 90.0
    cpu_threshold_percent: float = 85.0


@dataclass
class AlertConfig:
    """Alert configuration"""
    slack_webhook_url: Optional[str] = field(default_factory=lambda: os.getenv("SLACK_WEBHOOK_URL"))
    slack_channel: str = "#alerts"
    email_smtp_host: str = field(default_factory=lambda: os.getenv("SMTP_HOST", "smtp.gmail.com"))
    email_smtp_port: int = 587
    email_username: Optional[str] = field(default_factory=lambda: os.getenv("SMTP_USERNAME"))
    email_password: Optional[str] = field(default_factory=lambda: os.getenv("SMTP_PASSWORD"))
    email_from: str = field(default_factory=lambda: os.getenv("ALERT_EMAIL_FROM", "alerts@ecommerce.local"))
    email_recipients: List[str] = field(default_factory=lambda: os.getenv("ALERT_EMAIL_RECIPIENTS", "").split(","))
    enabled: bool = True


@dataclass
class AgentConfig:
    """Main agent configuration"""
    # Docker settings
    docker_socket: str = "unix://var/run/docker.sock"
    
    # Monitoring intervals (seconds)
    health_check_interval: int = 30
    metrics_collection_interval: int = 15
    log_analysis_interval: int = 60
    prediction_interval: int = 300
    
    # Database for metrics storage
    metrics_db_path: str = "/data/metrics.db"
    
    # Log analysis settings
    log_lines_to_analyze: int = 100
    error_patterns: List[str] = field(default_factory=lambda: [
        r"error",
        r"exception",
        r"failed",
        r"timeout",
        r"connection refused",
        r"out of memory",
        r"killed",
        r"segfault",
        r"panic",
        r"fatal",
    ])
    
    # Predictive failure settings
    prediction_window_minutes: int = 30
    anomaly_threshold: float = 2.5  # Standard deviations
    trend_samples: int = 20
    
    # Container configurations
    containers: List[ContainerConfig] = field(default_factory=lambda: [
        ContainerConfig(
            name="ecommerce-backend",
            health_endpoint="http://backend:8000/health",
            critical=True,
        ),
        ContainerConfig(
            name="ecommerce-frontend",
            health_endpoint="http://frontend:80/",
            critical=True,
        ),
        ContainerConfig(
            name="ecommerce-mysql",
            critical=True,
            max_restart_attempts=2,
        ),
        ContainerConfig(
            name="ecommerce-redis",
            critical=False,
            max_restart_attempts=5,
        ),
    ])
    
    # Alerts
    alerts: AlertConfig = field(default_factory=AlertConfig)


def load_config() -> AgentConfig:
    """Load configuration from environment variables"""
    config = AgentConfig()
    
    # Override from environment
    if os.getenv("HEALTH_CHECK_INTERVAL"):
        config.health_check_interval = int(os.getenv("HEALTH_CHECK_INTERVAL"))
    
    if os.getenv("METRICS_COLLECTION_INTERVAL"):
        config.metrics_collection_interval = int(os.getenv("METRICS_COLLECTION_INTERVAL"))
    
    if os.getenv("LOG_ANALYSIS_INTERVAL"):
        config.log_analysis_interval = int(os.getenv("LOG_ANALYSIS_INTERVAL"))
    
    return config
