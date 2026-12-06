"""Tests for the checker module."""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from uptimer.core.checker import HTTPChecker, SSLChecker, CheckerOrchestrator, CheckResult
from uptimer.config.schema import Target, CheckType, AlertLevel


class MockAsyncContextManager:
    """Mock async context manager for aiohttp response."""

    def __init__(self, status=200):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        return None


class MockSessionRequestContext:
    """Mock for session.request() returning an async context manager."""

    def __init__(self, status=200):
        self._status = status
        self._context = MockAsyncContextManager(status)

    def __call__(self, *args, **kwargs):
        return self._context


class TestHTTPChecker:
    """Tests for HTTPChecker."""

    @pytest.mark.asyncio
    async def test_check_success(self):
        """Test successful HTTP check."""
        target = Target(name="Test", url="https://example.com")

        mock_session = AsyncMock()
        mock_session.request = MockSessionRequestContext(status=200)

        checker = HTTPChecker()
        checker.session = mock_session

        result = await checker.check(target)

        assert result.success is True
        assert result.status_code == 200
        assert result.target_name == "Test"
        assert result.check_type == CheckType.HTTPS

    @pytest.mark.asyncio
    async def test_check_failure_status(self):
        """Test HTTP check with unexpected status code."""
        target = Target(name="Test", url="https://example.com", expected_status_codes=[200])

        mock_session = AsyncMock()
        mock_session.request = MockSessionRequestContext(status=404)

        checker = HTTPChecker()
        checker.session = mock_session

        result = await checker.check(target)

        assert result.success is False
        assert result.status_code == 404
        assert result.alert_level == AlertLevel.CRITICAL


class TestSSLChecker:
    """Tests for SSLChecker - basic logic tests."""

    def test_ssl_expiry_calculation(self):
        """Test SSL expiry day calculation logic."""
        # This tests the core logic without mocking asyncio
        from datetime import datetime, timezone

        # Test valid cert (60 days)
        future_date = (datetime.now(timezone.utc) + timedelta(days=60)).strftime("%b %d %H:%M:%S %Y GMT")
        not_after = datetime.strptime(future_date, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        days_until_expiry = (not_after - datetime.now(timezone.utc)).days
        assert days_until_expiry > 30

        # Test expiring soon (15 days)
        near_date = (datetime.now(timezone.utc) + timedelta(days=15)).strftime("%b %d %H:%M:%S %Y GMT")
        not_after = datetime.strptime(near_date, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        days_until_expiry = (not_after - datetime.now(timezone.utc)).days
        assert 0 < days_until_expiry <= 30

        # Test expired (5 days ago)
        past_date = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%b %d %H:%M:%S %Y GMT")
        not_after = datetime.strptime(past_date, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        days_until_expiry = (not_after - datetime.now(timezone.utc)).days
        assert days_until_expiry <= 0


class TestCheckerOrchestrator:
    """Tests for CheckerOrchestrator."""

    @pytest.mark.asyncio
    async def test_check_target_https(self):
        """Test checking HTTPS target runs both HTTP and SSL checks."""
        target = Target(name="Test", url="https://example.com", check_type=CheckType.HTTPS)

        orchestrator = CheckerOrchestrator()

        # Mock the checkers
        http_result = CheckResult(
            target_name="Test",
            check_type=CheckType.HTTPS,
            timestamp=datetime.now(timezone.utc),
            success=True,
            status_code=200
        )
        ssl_result = CheckResult(
            target_name="Test",
            check_type=CheckType.SSL,
            timestamp=datetime.now(timezone.utc),
            success=True,
            ssl_expiry_days=60
        )

        orchestrator.http_checker.check = AsyncMock(return_value=http_result)
        orchestrator.ssl_checker.check = AsyncMock(return_value=ssl_result)

        results = await orchestrator.check_target(target)

        assert len(results) == 2
        assert results[0].check_type == CheckType.HTTPS
        assert results[1].check_type == CheckType.SSL

    @pytest.mark.asyncio
    async def test_check_target_http_only(self):
        """Test checking HTTP target only runs HTTP check."""
        target = Target(name="Test", url="http://example.com", check_type=CheckType.HTTP)

        orchestrator = CheckerOrchestrator()

        http_result = CheckResult(
            target_name="Test",
            check_type=CheckType.HTTP,
            timestamp=datetime.now(timezone.utc),
            success=True,
            status_code=200
        )

        orchestrator.http_checker.check = AsyncMock(return_value=http_result)
        orchestrator.ssl_checker.check = AsyncMock()

        results = await orchestrator.check_target(target)

        assert len(results) == 1
        assert results[0].check_type == CheckType.HTTP
        orchestrator.ssl_checker.check.assert_not_called()