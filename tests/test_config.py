"""Tests for configuration loading."""

import tempfile
import yaml
from pathlib import Path

from uptimer.config.loader import load_config, parse_config
from uptimer.config.schema import Config, Target, CheckType, TelegramConfig, StorageConfig


def test_parse_config_minimal():
    """Test parsing minimal config."""
    data = {
        "targets": [
            {"name": "Test", "url": "https://example.com"}
        ]
    }
    config = parse_config(data)
    assert len(config.targets) == 1
    assert config.targets[0].name == "Test"
    assert config.targets[0].url == "https://example.com"
    assert config.targets[0].check_type == CheckType.HTTPS


def test_parse_config_full():
    """Test parsing full config."""
    data = {
        "targets": [
            {
                "name": "Google",
                "url": "https://www.google.com",
                "check_type": "https",
                "interval_seconds": 60,
                "timeout_seconds": 10,
                "expected_status_codes": [200],
                "ssl_check_days_before_expiry": 30,
                "latency_threshold_ms": 2000,
            }
        ],
        "telegram": {
            "bot_token": "test_token",
            "chat_id": "test_chat",
        },
        "storage": {
            "type": "sqlite",
            "path": "data/test.db",
            "retention_days": 7,
        },
        "check_interval_seconds": 60,
        "max_concurrent_checks": 5,
        "log_level": "DEBUG",
    }
    config = parse_config(data)
    assert len(config.targets) == 1
    assert config.targets[0].name == "Google"
    assert config.telegram is not None
    assert config.telegram.bot_token == "test_token"
    assert config.storage.path == "data/test.db"
    assert config.check_interval_seconds == 60
    assert config.max_concurrent_checks == 5
    assert config.log_level == "DEBUG"


def test_load_config_from_yaml():
    """Test loading config from YAML file."""
    data = {
        "targets": [
            {"name": "Test", "url": "https://example.com"}
        ]
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        yaml.dump(data, f)
        temp_path = f.name

    try:
        config = load_config(temp_path)
        assert len(config.targets) == 1
        assert config.targets[0].name == "Test"
    finally:
        Path(temp_path).unlink()


def test_load_config_from_json():
    """Test loading config from JSON file."""
    import json
    data = {
        "targets": [
            {"name": "Test", "url": "https://example.com"}
        ]
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(data, f)
        temp_path = f.name

    try:
        config = load_config(temp_path)
        assert len(config.targets) == 1
        assert config.targets[0].name == "Test"
    finally:
        Path(temp_path).unlink()