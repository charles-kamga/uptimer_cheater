"""Configuration schema for UpTimer."""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


class CheckType(str, Enum):
    """Types of checks to perform."""
    HTTP = "http"
    HTTPS = "https"
    SSL = "ssl"
    TCP = "tcp"


class AlertLevel(str, Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class Target:
    """A monitoring target configuration."""
    name: str
    url: str
    check_type: CheckType = CheckType.HTTPS
    interval_seconds: int = 60
    timeout_seconds: int = 10
    expected_status_codes: list[int] = field(default_factory=lambda: [200, 201, 202, 204, 301, 302, 304, 307, 308])
    ssl_check_days_before_expiry: int = 30
    latency_threshold_ms: int = 5000
    headers: dict[str, str] = field(default_factory=dict)
    follow_redirects: bool = True
    verify_ssl: bool = True
    # Schedule for cron-based wakeups (e.g., "every 2 days", "every 5 days", "0 */6 * * *")
    schedule: Optional[str] = None


@dataclass
class TelegramConfig:
    """Telegram bot configuration."""
    bot_token: str
    chat_id: str
    parse_mode: str = "HTML"
    disable_web_page_preview: bool = True


@dataclass
class StorageConfig:
    """Storage configuration."""
    type: str = "sqlite"
    path: str = "data/uptimer.db"
    retention_days: int = 30


@dataclass
class Config:
    """Main configuration."""
    targets: list[Target] = field(default_factory=list)
    telegram: Optional[TelegramConfig] = None
    storage: StorageConfig = field(default_factory=StorageConfig)
    check_interval_seconds: int = 60
    max_concurrent_checks: int = 10
    log_level: str = "INFO"