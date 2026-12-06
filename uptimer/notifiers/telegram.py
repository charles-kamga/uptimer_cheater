"""Telegram notifier for UpTimer."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import aiohttp

from ..config.schema import TelegramConfig
from ..core.checker import CheckResult, AlertLevel

logger = logging.getLogger(__name__)


@dataclass
class TelegramMessage:
    """Telegram message to send."""
    text: str
    parse_mode: str = "HTML"
    disable_web_page_preview: bool = True


class TelegramNotifier:
    """Sends alerts via Telegram Bot API."""

    def __init__(self, config: TelegramConfig):
        self.config = config
        self.base_url = f"https://api.telegram.org/bot{config.bot_token}"
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def send_message(self, message: TelegramMessage) -> bool:
        """Send a message to Telegram."""
        if not self.session:
            raise RuntimeError("Notifier not initialized. Use async context manager.")

        # Skip if using placeholder credentials
        if self.config.bot_token in ("YOUR_BOT_TOKEN_HERE", "") or self.config.chat_id in ("YOUR_CHAT_ID_HERE", ""):
            logger.debug("Telegram not configured, skipping message")
            return True

        url = f"{self.base_url}/sendMessage"
        payload = {
            "chat_id": self.config.chat_id,
            "text": message.text,
            "parse_mode": message.parse_mode,
            "disable_web_page_preview": message.disable_web_page_preview,
        }

        try:
            async with self.session.post(url, json=payload) as response:
                if response.status == 200:
                    logger.debug("Telegram message sent successfully")
                    return True
                else:
                    error_text = await response.text()
                    logger.error(f"Failed to send Telegram message: {response.status} - {error_text}")
                    return False
        except Exception as e:
            logger.error(f"Error sending Telegram message: {e}")
            return False

    def format_check_result(self, result: CheckResult) -> str:
        """Format a check result as a Telegram message."""
        status_emoji = "✅" if result.success else "❌"
        alert_emoji = {
            AlertLevel.INFO: "ℹ️",
            AlertLevel.WARNING: "⚠️",
            AlertLevel.CRITICAL: "🔴",
        }.get(result.alert_level, "ℹ️")

        lines = [
            f"{status_emoji} <b>{result.target_name}</b> {alert_emoji}",
            f"Check: {result.check_type.value.upper()}",
            f"Time: {result.timestamp.strftime('%Y-%m-%d %H:%M:%S')} UTC",
        ]

        if result.status_code is not None:
            lines.append(f"Status: {result.status_code}")

        if result.response_time_ms is not None:
            lines.append(f"Latency: {result.response_time_ms:.0f}ms")

        if result.ssl_expiry_days is not None:
            expiry_emoji = "🔴" if result.ssl_expiry_days <= 0 else "🟡" if result.ssl_expiry_days <= 30 else "🟢"
            lines.append(f"SSL Expiry: {expiry_emoji} {result.ssl_expiry_days} days")

        if result.error:
            lines.append(f"Error: {result.error}")

        return "\n".join(lines)

    async def send_check_result(self, result: CheckResult) -> bool:
        """Send a check result as an alert."""
        if result.success and result.alert_level == AlertLevel.INFO:
            return True

        message = TelegramMessage(text=self.format_check_result(result))
        return await self.send_message(message)

    async def send_startup_message(self, target_count: int) -> bool:
        """Send startup notification."""
        message = TelegramMessage(
            text=f"🚀 <b>UpTimer Started</b>\nMonitoring {target_count} target(s)"
        )
        return await self.send_message(message)

    async def send_shutdown_message(self) -> bool:
        """Send shutdown notification."""
        message = TelegramMessage(text="🛑 <b>UpTimer Stopped</b>")
        return await self.send_message(message)

    async def send_summary(self, results: list[CheckResult]) -> bool:
        """Send a summary of all check results."""
        if not results:
            return True

        success_count = sum(1 for r in results if r.success)
        total_count = len(results)
        failed = [r for r in results if not r.success]
        warnings = [r for r in results if r.success and r.alert_level == AlertLevel.WARNING]

        lines = [
            f"📊 <b>UpTimer Summary</b>",
            f"Total: {total_count} | ✅ {success_count} | ❌ {len(failed)} | ⚠️ {len(warnings)}",
        ]

        if failed:
            lines.append("\n<b>Failures:</b>")
            for r in failed[:5]:
                lines.append(f"  ❌ {r.target_name} ({r.check_type.value}): {r.error}")

        if warnings:
            lines.append("\n<b>Warnings:</b>")
            for r in warnings[:5]:
                lines.append(f"  ⚠️ {r.target_name} ({r.check_type.value}): {r.error}")

        message = TelegramMessage(text="\n".join(lines))
        return await self.send_message(message)