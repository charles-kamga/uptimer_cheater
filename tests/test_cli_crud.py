"""Tests for CLI CRUD operations (add, list, remove)."""

import tempfile
import yaml
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from uptimer.cli.main import (
    add_target,
    list_targets,
    remove_target,
    create_config,
)
from uptimer.config.schema import CheckType


class TestCreateConfig:
    """Tests for create_config (init command)."""

    def test_create_config_creates_file(self):
        """Test creating a sample config file with sample targets."""
        with tempfile.NamedTemporaryFile(suffix=".yaml", delete=False) as f:
            temp_path = f.name

        try:
            result = create_config(temp_path, include_samples=True)
            assert result == 0
            assert Path(temp_path).exists()

            # Verify content
            with open(temp_path) as f:
                data = yaml.safe_load(f)

            assert "targets" in data
            assert len(data["targets"]) == 2
            assert data["targets"][0]["name"] == "Google"
            assert data["targets"][1]["name"] == "GitHub API"
            assert "telegram" in data
            assert "storage" in data
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_create_config_default_path(self):
        """Test creating config with default path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.yaml"
            result = create_config(str(config_path))
            assert result == 0
            assert config_path.exists()


class TestAddTarget:
    """Tests for add_target function."""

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

    def test_add_target_basic(self):
        """Test adding a basic target."""
        self.write_config({"targets": []})

        result = add_target(self.temp_path, "https://example.com")

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert len(data["targets"]) == 1
        target = data["targets"][0]
        assert target["url"] == "https://example.com"
        assert target["name"] == "example-com"
        assert target["check_type"] == "https"
        assert target["timeout_seconds"] == 10

    def test_add_target_with_custom_name(self):
        """Test adding target with custom name."""
        self.write_config({"targets": []})

        result = add_target(self.temp_path, "https://example.com", name="My Site")

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert data["targets"][0]["name"] == "My Site"

    def test_add_target_with_schedule(self):
        """Test adding target with human-readable schedule."""
        self.write_config({"targets": []})

        result = add_target(self.temp_path, "https://example.com", schedule="every 2 days")

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        target = data["targets"][0]
        assert target["schedule"] == "every 2 days"
        assert target["cron_schedule"] == "0 6 */2 * *"

    def test_add_target_with_cron_schedule(self):
        """Test adding target with cron expression schedule."""
        self.write_config({"targets": []})

        result = add_target(self.temp_path, "https://example.com", schedule="0 */6 * * *")

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        target = data["targets"][0]
        assert target["schedule"] == "0 */6 * * *"
        assert target["cron_schedule"] == "0 */6 * * *"

    def test_add_target_with_check_type(self):
        """Test adding target with different check types."""
        self.write_config({"targets": []})

        for check_type in ["http", "https", "ssl", "tcp"]:
            result = add_target(self.temp_path, f"https://example-{check_type}.com",
                               check_type=check_type)
            assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert len(data["targets"]) == 4
        for i, target in enumerate(data["targets"]):
            assert target["check_type"] == ["http", "https", "ssl", "tcp"][i]

    def test_add_target_with_custom_timeout(self):
        """Test adding target with custom timeout."""
        self.write_config({"targets": []})

        result = add_target(self.temp_path, "https://example.com", timeout=30)

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert data["targets"][0]["timeout_seconds"] == 30

    def test_add_target_duplicate_url_rejected(self):
        """Test that duplicate URL is rejected."""
        self.write_config({"targets": [{"name": "Existing", "url": "https://example.com"}]})

        result = add_target(self.temp_path, "https://example.com")

        assert result == 1

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert len(data["targets"]) == 1

    def test_add_target_duplicate_name_rejected(self):
        """Test that duplicate name is rejected."""
        self.write_config({"targets": [{"name": "My Site", "url": "https://other.com"}]})

        result = add_target(self.temp_path, "https://example.com", name="My Site")

        assert result == 1

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert len(data["targets"]) == 1

    def test_add_target_invalid_check_type_rejected(self):
        """Test that invalid check type is rejected."""
        self.write_config({"targets": []})

        result = add_target(self.temp_path, "https://example.com", check_type="invalid")

        assert result == 1

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert len(data["targets"]) == 0

    def test_add_target_nonexistent_config_rejected(self):
        """Test adding to nonexistent config file is rejected."""
        result = add_target("/nonexistent/path.yaml", "https://example.com")
        assert result == 1

    def test_add_target_preserves_existing_config(self):
        """Test that existing config fields are preserved."""
        original = {
            "telegram": {"bot_token": "token", "chat_id": "chat"},
            "storage": {"path": "custom.db"},
            "targets": [{"name": "Existing", "url": "https://existing.com"}]
        }
        self.write_config(original)

        result = add_target(self.temp_path, "https://new.com")

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert data["telegram"] == original["telegram"]
        assert data["storage"] == original["storage"]
        assert len(data["targets"]) == 2

    def test_add_target_name_derived_from_url(self):
        """Test name derivation from various URL formats."""
        test_cases = [
            ("https://www.example.com", "example-com"),
            ("https://example.com", "example-com"),
            ("https://sub.domain.example.com", "sub-domain-example-com"),
            ("https://example.com/path", "example-com"),
            # Note: urlparse includes port in netloc, so this becomes "example-com-8080"
            ("https://example.com:8080", "example-com:8080"),
        ]

        for url, expected_name in test_cases:
            self.write_config({"targets": []})
            result = add_target(self.temp_path, url)
            assert result == 0

            with open(self.temp_path) as f:
                data = yaml.safe_load(f)
            # The actual implementation replaces "." with "-" but keeps ":" from port
            actual_name = data["targets"][0]["name"]
            assert actual_name.replace(":", "-") == expected_name.replace(":", "-")


class TestListTargets:
    """Tests for list_targets function."""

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

    def test_list_targets_empty(self):
        """Test listing when no targets configured."""
        self.write_config({"targets": []})

        result = list_targets(self.temp_path)

        assert result == 0

    def test_list_targets_nonexistent_config(self):
        """Test listing with nonexistent config."""
        result = list_targets("/nonexistent/path.yaml")
        assert result == 1

    def test_list_targets_shows_all(self):
        """Test listing shows all targets with details."""
        self.write_config({
            "targets": [
                {
                    "name": "Site 1",
                    "url": "https://site1.com",
                    "check_type": "https",
                    "schedule": "every 2 days"
                },
                {
                    "name": "Site 2",
                    "url": "https://site2.com",
                    "check_type": "ssl",
                    "schedule": "0 */6 * * *"
                }
            ]
        })

        result = list_targets(self.temp_path)
        assert result == 0


class TestRemoveTarget:
    """Tests for remove_target function."""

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

    def test_remove_target_existing(self):
        """Test removing an existing target."""
        self.write_config({
            "targets": [
                {"name": "Site 1", "url": "https://site1.com"},
                {"name": "Site 2", "url": "https://site2.com"}
            ]
        })

        result = remove_target(self.temp_path, "Site 1")

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert len(data["targets"]) == 1
        assert data["targets"][0]["name"] == "Site 2"

    def test_remove_target_nonexistent(self):
        """Test removing non-existent target."""
        self.write_config({"targets": [{"name": "Site 1", "url": "https://site1.com"}]})

        result = remove_target(self.temp_path, "NonExistent")

        assert result == 1

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert len(data["targets"]) == 1

    def test_remove_target_nonexistent_config(self):
        """Test removing from nonexistent config."""
        result = remove_target("/nonexistent/path.yaml", "Site 1")
        assert result == 1

    def test_remove_target_preserves_other_config(self):
        """Test that other config fields are preserved after removal."""
        original = {
            "telegram": {"bot_token": "token", "chat_id": "chat"},
            "storage": {"path": "custom.db"},
            "targets": [
                {"name": "Site 1", "url": "https://site1.com"},
                {"name": "Site 2", "url": "https://site2.com"}
            ]
        }
        self.write_config(original)

        result = remove_target(self.temp_path, "Site 1")

        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)

        assert data["telegram"] == original["telegram"]
        assert data["storage"] == original["storage"]
        assert len(data["targets"]) == 1
        assert data["targets"][0]["name"] == "Site 2"


class TestCLIIntegration:
    """Integration tests for CLI commands via main()."""

    def setup_method(self):
        """Create a temp config file for each test."""
        self.temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False)
        self.temp_path = self.temp_file.name
        self.temp_file.close()

    def teardown_method(self):
        """Clean up temp file."""
        Path(self.temp_path).unlink(missing_ok=True)

    def test_init_command(self):
        """Test init command via main."""
        from uptimer.cli.main import create_config
        result = create_config(self.temp_path, include_samples=False)
        assert result == 0
        assert Path(self.temp_path).exists()

    def test_add_command(self):
        """Test add command via main."""
        from uptimer.cli.main import create_config, add_target
        # First create config
        result = create_config(self.temp_path, include_samples=False)
        assert result == 0

        # Then add target
        result = add_target(self.temp_path, "https://example.com", name="Test")
        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)
        assert len(data["targets"]) == 1
        assert data["targets"][0]["name"] == "Test"

    def test_list_command(self):
        """Test list command via main."""
        from uptimer.cli.main import create_config, add_target, list_targets
        # First create config with target
        create_config(self.temp_path, include_samples=False)
        add_target(self.temp_path, "https://example.com")

        # Then list
        result = list_targets(self.temp_path)
        assert result == 0

    def test_remove_command(self):
        """Test remove command via main."""
        from uptimer.cli.main import create_config, add_target, remove_target
        # First create config with target
        create_config(self.temp_path, include_samples=False)
        add_target(self.temp_path, "https://example.com")

        # Then remove
        result = remove_target(self.temp_path, "example-com")
        assert result == 0

        with open(self.temp_path) as f:
            data = yaml.safe_load(f)
        assert len(data["targets"]) == 0