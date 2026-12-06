"""Core checking logic for UpTimer."""

import asyncio
import ssl
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

import aiohttp
import certifi

from ..config.schema import Target, CheckType, AlertLevel


@dataclass
class CheckResult:
    """Result of a single check."""
    target_name: str
    check_type: CheckType
    timestamp: datetime
    success: bool
    status_code: Optional[int] = None
    response_time_ms: Optional[float] = None
    ssl_expiry_days: Optional[int] = None
    error: Optional[str] = None
    alert_level: AlertLevel = AlertLevel.INFO


class HTTPChecker:
    """HTTP/HTTPS checker with latency measurement."""

    def __init__(self, max_concurrent: int = 10):
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        connector = aiohttp.TCPConnector(limit=self.semaphore._value)
        timeout = aiohttp.ClientTimeout(total=30)
        self.session = aiohttp.ClientSession(connector=connector, timeout=timeout)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def check(self, target: Target) -> CheckResult:
        """Perform HTTP/HTTPS check."""
        async with self.semaphore:
            start_time = time.perf_counter()
            try:
                headers = dict(target.headers)
                headers.setdefault("User-Agent", "UpTimer/1.0")

                async with self.session.request(
                    method="GET",
                    url=target.url,
                    headers=headers,
                    allow_redirects=target.follow_redirects,
                    ssl=target.verify_ssl,
                ) as response:
                    response_time_ms = (time.perf_counter() - start_time) * 1000
                    status_code = response.status

                    success = status_code in target.expected_status_codes
                    alert_level = AlertLevel.INFO
                    error = None

                    if not success:
                        alert_level = AlertLevel.CRITICAL
                        error = f"Unexpected status code: {status_code}"
                    elif response_time_ms > target.latency_threshold_ms:
                        alert_level = AlertLevel.WARNING
                        error = f"High latency: {response_time_ms:.0f}ms (threshold: {target.latency_threshold_ms}ms)"

                    return CheckResult(
                        target_name=target.name,
                        check_type=target.check_type,
                        timestamp=datetime.utcnow(),
                        success=success,
                        status_code=status_code,
                        response_time_ms=response_time_ms,
                        error=error,
                        alert_level=alert_level,
                    )

            except asyncio.TimeoutError:
                return CheckResult(
                    target_name=target.name,
                    check_type=target.check_type,
                    timestamp=datetime.utcnow(),
                    success=False,
                    error=f"Timeout after {target.timeout_seconds}s",
                    alert_level=AlertLevel.CRITICAL,
                )
            except aiohttp.ClientError as e:
                return CheckResult(
                    target_name=target.name,
                    check_type=target.check_type,
                    timestamp=datetime.utcnow(),
                    success=False,
                    error=str(e),
                    alert_level=AlertLevel.CRITICAL,
                )
            except Exception as e:
                return CheckResult(
                    target_name=target.name,
                    check_type=target.check_type,
                    timestamp=datetime.utcnow(),
                    success=False,
                    error=f"Unexpected error: {e}",
                    alert_level=AlertLevel.CRITICAL,
                )


class SSLChecker:
    """SSL certificate checker."""

    def __init__(self, max_concurrent: int = 10):
        self.semaphore = asyncio.Semaphore(max_concurrent)

    async def check(self, target: Target) -> CheckResult:
        """Check SSL certificate expiry."""
        async with self.semaphore:
            try:
                parsed = urlparse(target.url)
                hostname = parsed.hostname
                port = parsed.port or 443

                if not hostname:
                    return CheckResult(
                        target_name=target.name,
                        check_type=CheckType.SSL,
                        timestamp=datetime.utcnow(),
                        success=False,
                        error="Invalid URL: no hostname",
                        alert_level=AlertLevel.CRITICAL,
                    )

                context = ssl.create_default_context(cafile=certifi.where())
                context.check_hostname = target.verify_ssl
                context.verify_mode = ssl.CERT_REQUIRED if target.verify_ssl else ssl.CERT_NONE

                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(hostname, port, ssl=context),
                    timeout=target.timeout_seconds,
                )
                writer.close()
                await writer.wait_closed()

                cert = writer.get_extra_info("ssl_object").getpeercert()
                not_after = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
                days_until_expiry = (not_after - datetime.utcnow()).days

                success = days_until_expiry > target.ssl_check_days_before_expiry
                alert_level = AlertLevel.INFO
                error = None

                if days_until_expiry <= 0:
                    success = False
                    alert_level = AlertLevel.CRITICAL
                    error = f"Certificate expired {abs(days_until_expiry)} days ago"
                elif days_until_expiry <= target.ssl_check_days_before_expiry:
                    alert_level = AlertLevel.WARNING
                    error = f"Certificate expires in {days_until_expiry} days"

                return CheckResult(
                    target_name=target.name,
                    check_type=CheckType.SSL,
                    timestamp=datetime.utcnow(),
                    success=success,
                    ssl_expiry_days=days_until_expiry,
                    error=error,
                    alert_level=alert_level,
                )

            except asyncio.TimeoutError:
                return CheckResult(
                    target_name=target.name,
                    check_type=CheckType.SSL,
                    timestamp=datetime.utcnow(),
                    success=False,
                    error=f"SSL connection timeout after {target.timeout_seconds}s",
                    alert_level=AlertLevel.CRITICAL,
                )
            except ssl.SSLError as e:
                return CheckResult(
                    target_name=target.name,
                    check_type=CheckType.SSL,
                    timestamp=datetime.utcnow(),
                    success=False,
                    error=f"SSL error: {e}",
                    alert_level=AlertLevel.CRITICAL,
                )
            except Exception as e:
                return CheckResult(
                    target_name=target.name,
                    check_type=CheckType.SSL,
                    timestamp=datetime.utcnow(),
                    success=False,
                    error=f"Unexpected error: {e}",
                    alert_level=AlertLevel.CRITICAL,
                )


class CheckerOrchestrator:
    """Orchestrates all checkers."""

    def __init__(self, max_concurrent: int = 10):
        self.http_checker = HTTPChecker(max_concurrent)
        self.ssl_checker = SSLChecker(max_concurrent)

    async def __aenter__(self):
        await self.http_checker.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.http_checker.__aexit__(exc_type, exc_val, exc_tb)

    async def check_target(self, target: Target) -> list[CheckResult]:
        """Run all applicable checks for a target."""
        results = []

        if target.check_type in (CheckType.HTTP, CheckType.HTTPS):
            results.append(await self.http_checker.check(target))

        if target.check_type == CheckType.HTTPS:
            results.append(await self.ssl_checker.check(target))

        return results