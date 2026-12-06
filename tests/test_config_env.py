"""Tests for environment variable loading in configuration."""

import os
import tempfile
import yaml
from pathlib import Path
from unittest.mock import patch, mock_open

import pytest

from uptimer.config.loader import load_config, parse_config, get_env


class TestGetEnv:
    """Tests for get_env function."""

    def test_get_env_from_environment(self):
        """Test getting env var from os.environ."""
        with patch.dict(os.environ, {"TEST_KEY": "test_value"}):
            assert get_env("TEST_KEY") == "test_value"

    def test_get_env_default_when_not_set(self):
        """Test default value when env var not set."""
        with patch.dict(os.environ, {}, clear=True):
            assert get_env("NONEXISTENT_KEY", "default_value") == "default_value"

    def test_get_env_from_secret_file(self):
        """Test getting env var from Render secret file."""
        with patch("os.path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data="secret_value")):
                with patch.dict(os.environ, {}, clear=True):
                    assert get_env("SECRET_KEY") == "secret_value"

    def test_get_env_secret_file_priority_over_environ(self):
        """Test secret file takes priority over environment variable."""
        with patch("os.path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data="secret_value")):
                with patch.dict(os.environ, {"SECRET_KEY": "env_value"}):
                    assert get_env("SECRET_KEY") == "secret_value"

    def test_get_env_secret_file_strips_whitespace(self):
        """Test secret file value is stripped of whitespace."""
        with patch("os.path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data="  secret_value  \n")):
                with patch.dict(os.environ, {}, clear=True):
                    assert get_env("SECRET_KEY") == "secret_value"


class TestParseConfigWithEnvVars:
    """Tests for parse_config with environment variable loading."""

    def test_parse_config_telegram_from_env_vars(self):
        """Test telegram config loaded from environment variables."""
        data = {"targets": [{"name": "Test", "url": "https://example.com"}]}

        with patch.dict(os.environ, {
            "TELEGRAM_BOT_TOKEN": "env_bot_token",
            "TELEGRAM_CHAT_ID": "env_chat_id"
        }):
            config = parse_config(data)

            assert config.telegram is not None
            assert config.telegram.bot_token == "env_bot_token"
            assert config.telegram.chat_id == "env_chat_id"
            assert config.telegram.parse_mode == "HTML"
            assert config.telegram.disable_web_page_preview is True

    def test_parse_config_telegram_env_vars_override_config(self):
        """Test env vars take precedence over config file values."""
        data = {
            "targets": [{"name": "Test", "url": "https://example.com"}],
            "telegram": {
                "bot_token": "config_token",
                "chat_id": "config_chat",
                "parse_mode": "Markdown"
            }
        }

        with patch.dict(os.environ, {
            "TELEGRAM_BOT_TOKEN": "env_bot_token",
            "TELEGRAM_CHAT_ID": "env_chat_id"
        }):
            config = parse_config(data)

            assert config.telegram is not None
            assert config.telegram.bot_token == "env_bot_token"
            assert config.telegram.chat_id == "env_chat_id"
            # parse_mode from config should still be used
            assert config.telegram.parse_mode == "Markdown"

    def test_parse_config_telegram_from_config_when_no_env(self):
        """Test telegram config loaded from config file when no env vars."""
        data = {
            "targets": [{"name": "Test", "url": "https://example.com"}],
            "telegram": {
                "bot_token": "config_token",
                "chat_id": "config_chat",
                "parse_mode": "Markdown",
                "disable_web_page_preview": False
            }
        }

        with patch.dict(os.environ, {}, clear=True):
            config = parse_config(data)

            assert config.telegram is not None
            assert config.telegram.bot_token == "config_token"
            assert config.telegram.chat_id == "config_chat"
            assert config.telegram.parse_mode == "Markdown"
            assert config.telegram.disable_web_page_preview is False

    def test_parse_config_no_telegram_when_missing_both(self):
        """Test telegram is None when neither env vars nor config has both values."""
        data = {
            "targets": [{"name": "Test", "url": "https://example.com"}],
            "telegram": {
                "bot_token": "only_token"
                # missing chat_id
            }
        }

        with patch.dict(os.environ, {}, clear=True):
            config = parse_config(data)

            assert config.telegram is None

    def test_parse_config_telegram_partial_env_vars(self):
        """Test telegram is None when only one env var is set."""
        data = {"targets": [{"name": "Test", "url": "https://example.com"}]}

        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "only_token"}):
            config = parse_config(data)

            assert config.telegram is None

    def test_load_config_from_yaml_with_env_vars(self):
        """Test loading config from YAML file with env var overrides."""
        data = {
            "targets": [{"name": "Test", "url": "https://example.com"}],
            "telegram": {
                "bot_token": "config_token",
                "chat_id": "config_chat"
            }
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(data, f)
            temp_path = f.name

        try:
            with patch.dict(os.environ, {
                "TELEGRAM_BOT_TOKEN": "env_token",
                "TELEGRAM_CHAT_ID": "env_chat"
            }):
                config = load_config(temp_path)

                assert config.telegram is not None
                assert config.telegram.bot_token == "env_token"
                assert config.telegram.chat_id == "env_chat"
        finally:
            Path(temp_path).unlink()

    def test_load_config_from_json_with_env_vars(self):
        """Test loading config from JSON file with env var overrides."""
        import json
        data = {
            "targets": [{"name": "Test", "url": "https://example.com"}],
            "telegram": {
                "bot_token": "config_token",
                "chat_id": "config_chat"
            }
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            with patch.dict(os.environ, {
                "TELEGRAM_BOT_TOKEN": "env_token",
                "TELEGRAM_CHAT_ID": "env_chat"
            }):
                config = load_config(temp_path)

                assert config.telegram is not None
                assert config.telegram.bot_token == "env_token"
                assert config.telegram.chat_id == "env_chat"
        finally:
            Path(temp_path).unlink()