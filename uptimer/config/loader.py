"""Configuration loader for UpTimer."""

import json
import os
import yaml
from pathlib import Path
from typing import Optional

from .schema import Config, Target, CheckType, TelegramConfig, StorageConfig


def get_env(key: str, default: Optional[str] = None) -> Optional[str]:
    """Get environment variable, supporting Render's secret files."""
    # Render mounts secrets as files at /etc/secrets/<KEY>
    secret_path = f"/etc/secrets/{key}"
    if os.path.exists(secret_path):
        with open(secret_path, "r") as f:
            return f.read().strip()
    return os.environ.get(key, default)


def load_config(config_path: str) -> Config:
    """Load configuration from YAML or JSON file."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(path, "r") as f:
        if path.suffix in (".yaml", ".yml"):
            data = yaml.safe_load(f)
        elif path.suffix == ".json":
            data = json.load(f)
        else:
            raise ValueError(f"Unsupported config format: {path.suffix}")

    return parse_config(data)


def parse_config(data: dict) -> Config:
    """Parse configuration from dictionary."""
    targets = []
    for t in data.get("targets", []):
        targets.append(Target(
            name=t["name"],
            url=t["url"],
            check_type=CheckType(t.get("check_type", "https")),
            interval_seconds=t.get("interval_seconds", 60),
            timeout_seconds=t.get("timeout_seconds", 10),
            expected_status_codes=t.get("expected_status_codes", [200, 201, 202, 204, 301, 302, 304, 307, 308]),
            ssl_check_days_before_expiry=t.get("ssl_check_days_before_expiry", 30),
            latency_threshold_ms=t.get("latency_threshold_ms", 5000),
            headers=t.get("headers", {}),
            follow_redirects=t.get("follow_redirects", True),
            verify_ssl=t.get("verify_ssl", True),
            schedule=t.get("schedule"),
        ))

    telegram = None
    # Check env vars first (for Render secrets), then config file
    bot_token = get_env("TELEGRAM_BOT_TOKEN") or (data.get("telegram", {}).get("bot_token"))
    chat_id = get_env("TELEGRAM_CHAT_ID") or (data.get("telegram", {}).get("chat_id"))

    if bot_token and chat_id:
        tg = data.get("telegram", {})
        telegram = TelegramConfig(
            bot_token=bot_token,
            chat_id=chat_id,
            parse_mode=tg.get("parse_mode", "HTML"),
            disable_web_page_preview=tg.get("disable_web_page_preview", True),
        )
    elif "telegram" in data:
        tg = data["telegram"]
        # Fallback to config file only if env vars not set
        if tg.get("bot_token") and tg.get("chat_id"):
            telegram = TelegramConfig(
                bot_token=tg["bot_token"],
                chat_id=tg["chat_id"],
                parse_mode=tg.get("parse_mode", "HTML"),
                disable_web_page_preview=tg.get("disable_web_page_preview", True),
            )

    storage_data = data.get("storage", {})
    storage = StorageConfig(
        type=storage_data.get("type", "sqlite"),
        path=storage_data.get("path", "data/uptimer.db"),
        retention_days=storage_data.get("retention_days", 30),
    )

    return Config(
        targets=targets,
        telegram=telegram,
        storage=storage,
        check_interval_seconds=data.get("check_interval_seconds", 60),
        max_concurrent_checks=data.get("max_concurrent_checks", 10),
        log_level=data.get("log_level", "INFO"),
    )


def create_sample_config(output_path: str, include_sample_targets: bool = False) -> None:
    """Create a sample configuration file."""
    sample = {
        "targets": [],
        "telegram": {
            "bot_token": "YOUR_BOT_TOKEN_HERE",
            "chat_id": "YOUR_CHAT_ID_HERE",
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        "storage": {
            "type": "sqlite",
            "path": "data/uptimer.db",
            "retention_days": 30,
        },
        "check_interval_seconds": 60,
        "max_concurrent_checks": 10,
        "log_level": "INFO",
    }

    if include_sample_targets:
        sample["targets"] = [
            {
                "name": "Google",
                "url": "https://www.google.com",
                "check_type": "https",
                "interval_seconds": 60,
                "timeout_seconds": 10,
                "expected_status_codes": [200],
                "ssl_check_days_before_expiry": 30,
                "latency_threshold_ms": 2000,
            },
            {
                "name": "GitHub API",
                "url": "https://api.github.com",
                "check_type": "https",
                "interval_seconds": 120,
                "timeout_seconds": 15,
                "expected_status_codes": [200],
                "ssl_check_days_before_expiry": 30,
                "latency_threshold_ms": 3000,
            },
        ]

    path = Path(output_path)
    with open(path, "w") as f:
        if path.suffix in (".yaml", ".yml"):
            yaml.dump(sample, f, default_flow_style=False, sort_keys=False)
        else:
            json.dump(sample, f, indent=2)