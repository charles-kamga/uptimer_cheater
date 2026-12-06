"""Tests for --schedule filter flag in run_once command."""

import asyncio
import tempfile
import yaml
from pathlib import Path
from unittest.mock import patch, AsyncMock, MagicMock

import pytest

from uptimer.cli.main import run_once
from uptimer.config.loader import load_config
from uptimer.config.schema import Config, Target, CheckType, StorageConfig


class TestScheduleFilter:
    """Tests for schedule filtering in run_once."""

    def setup_method(self):
        """Create a temp config file for each test."""
        self.temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False)
        self.temp_path = self.temp_file.name
        self.temp_file.close()

    def teardown_method(self):
        """Clean up temp file."""
        Path(self.temp_path).unlink(missing_ok=True)

    def write_config(self, data):
        """Helper to write config data."""
        with open(self.temp_path, "w") as f:
            yaml.dump(data, f)

    @pytest.mark.asyncio
    async def test_run_once_without_schedule_filter(self):
        """Test run_once without schedule filter runs all targets."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "every 2 days"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 5 days"},
                {"name": "Site 3", "url": "https://site3.com"},  # No schedule = continuous
            ]
        })

        # Mock UpTimerApp
        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS),
                MagicMock(target_name="Site 2", success=True, check_type=CheckType.HTTPS),
                MagicMock(target_name="Site 3", success=True, check_type=CheckType.HTTPS),
            ]

            result = await run_once(self.temp_path, schedule_filter=None)

            assert result == 0
            # Verify app was called with all 3 targets
            config_arg = mock_app_class.call_args[0][0]
            assert len(config_arg.targets) == 3

    @pytest.mark.asyncio
    async def test_run_once_with_schedule_filter_matching(self):
        """Test run_once with schedule filter matching some targets."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "every 2 days"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 5 days"},
                {"name": "Site 3", "url": "https://site3.com"},  # No schedule
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS),
            ]

            result = await run_once(self.temp_path, schedule_filter="every 2 days")

            assert result == 0
            # Verify app was called with only 1 target
            config_arg = mock_app_class.call_args[0][0]
            assert len(config_arg.targets) == 1
            assert config_arg.targets[0].name == "Site 1"

    @pytest.mark.asyncio
    async def test_run_once_with_schedule_filter_case_insensitive(self):
        """Test schedule filter is case insensitive."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "Every 2 Days"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 5 days"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS),
            ]

            result = await run_once(self.temp_path, schedule_filter="EVERY 2 DAYS")

            assert result == 0
            config_arg = mock_app_class.call_args[0][0]
            assert len(config_arg.targets) == 1
            assert config_arg.targets[0].name == "Site 1"

    @pytest.mark.asyncio
    async def test_run_once_with_schedule_filter_partial_match(self):
        """Test schedule filter matches partial strings."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "every 2 days"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 5 days"},
                {"name": "Site 3", "url": "https://site3.com", "schedule": "0 */6 * * *"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS),
                MagicMock(target_name="Site 2", success=True, check_type=CheckType.HTTPS),
            ]

            result = await run_once(self.temp_path, schedule_filter="every")

            assert result == 0
            config_arg = mock_app_class.call_args[0][0]
            assert len(config_arg.targets) == 2
            names = {t.name for t in config_arg.targets}
            assert names == {"Site 1", "Site 2"}

    @pytest.mark.asyncio
    async def test_run_once_with_schedule_filter_no_match(self):
        """Test run_once with schedule filter matching no targets."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "every 2 days"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 5 days"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = []

            result = await run_once(self.temp_path, schedule_filter="hourly")

            assert result == 0
            # App should not be called when no targets match
            mock_app_class.assert_not_called()

    @pytest.mark.asyncio
    async def test_run_once_with_schedule_filter_matches_cron_expression(self):
        """Test schedule filter matches cron expressions."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "0 */6 * * *"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 2 days"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS),
            ]

            result = await run_once(self.temp_path, schedule_filter="*/6")

            assert result == 0
            config_arg = mock_app_class.call_args[0][0]
            assert len(config_arg.targets) == 1
            assert config_arg.targets[0].name == "Site 1"

    @pytest.mark.asyncio
    async def test_run_once_targets_without_schedule_excluded(self):
        """Test that targets without schedule are excluded when filter is applied."""
        self.write_config({
            "targets": [
                {"name": "Continuous", "url": "https://continuous.com"},  # No schedule
                {"name": "Scheduled", "url": "https://scheduled.com", "schedule": "every 2 days"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Scheduled", success=True, check_type=CheckType.HTTPS),
            ]

            result = await run_once(self.temp_path, schedule_filter="every 2 days")

            assert result == 0
            config_arg = mock_app_class.call_args[0][0]
            assert len(config_arg.targets) == 1
            assert config_arg.targets[0].name == "Scheduled"

    @pytest.mark.asyncio
    async def test_run_once_filter_empty_string(self):
        """Test run_once with empty string filter."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "every 2 days"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS),
            ]

            # Empty string should match nothing (no targets have empty schedule)
            result = await run_once(self.temp_path, schedule_filter="")

            assert result == 0
            mock_app_class.assert_not_called()

    @pytest.mark.asyncio
    async def test_run_once_preserves_other_config(self):
        """Test that schedule filter doesn't affect other config settings."""
        self.write_config({
            "telegram": {"bot_token": "token", "chat_id": "chat"},
            "storage": {"path": "custom.db", "retention_days": 7},
            "check_interval_seconds": 120,
            "max_concurrent_checks": 5,
            "log_level": "DEBUG",
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "every 2 days"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 5 days"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS),
            ]

            result = await run_once(self.temp_path, schedule_filter="every 2 days")

            assert result == 0
            config_arg = mock_app_class.call_args[0][0]
            assert config_arg.telegram.bot_token == "token"
            assert config_arg.storage.path == "custom.db"
            assert config_arg.check_interval_seconds == 120
            assert config_arg.max_concurrent_checks == 5
            assert config_arg.log_level == "DEBUG"
            assert len(config_arg.targets) == 1


class TestScheduleFilterCLI:
    """Integration tests for --schedule flag via CLI."""

    def setup_method(self):
        """Create a temp config file for each test."""
        self.temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False)
        self.temp_path = self.temp_file.name
        self.temp_file.close()

    def teardown_method(self):
        """Clean up temp file."""
        Path(self.temp_path).unlink(missing_ok=True)

    def test_once_command_with_schedule_flag(self):
        """Test 'once' command with --schedule flag."""
        from uptimer.cli.main import main

        # Create config with targets
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com", "schedule": "every 2 days"},
                {"name": "Site 2", "url": "https://site2.com", "schedule": "every 5 days"},
            ]
        })

        with patch("uptimer.cli.main.UpTimerApp") as mock_app_class:
            mock_app = AsyncMock()
            mock_app.__aenter__.return_value = mock_app
            mock_app.run_once.return_value = [
                MagicMock(target_name="Site 1", success=True, check_type=CheckType.HTTPS,
                          status_code=200, response_time_ms=100, ssl_expiry_days=30, error=None),
            ]

            with patch("sys.argv", ["uptimer", "-c", self.temp_path, "once", "--schedule", "every 2 days"]):
                result = main()

            assert result == 0
            config_arg = mock_app_class.call_args[0][0]
            assert len(config_arg.targets) == 1
            assert config_arg.targets[0].name == "Site 1"

    def write_config(self, data):
        """Helper to write config data."""
        with open(self.temp_path, "w") as f:
            yaml.dump(data, f)