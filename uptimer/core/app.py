"""Main application orchestrator for UpTimer."""

import asyncio
import logging
import signal
from datetime import datetime
from typing import Optional

from ..config.schema import Config
from ..core.checker import CheckerOrchestrator, CheckResult
from ..notifiers.telegram import TelegramNotifier
from ..storage.sqlite import SQLiteStorage, create_storage

logger = logging.getLogger(__name__)


class UpTimerApp:
    """Main UpTimer application."""

    def __init__(self, config: Config):
        self.config = config
        self.checker: Optional[CheckerOrchestrator] = None
        self.notifier: Optional[TelegramNotifier] = None
        self.storage: Optional[SQLiteStorage] = None
        self.running = False
        self._tasks: list[asyncio.Task] = []

    async def __aenter__(self):
        self.checker = CheckerOrchestrator(self.config.max_concurrent_checks)
        await self.checker.__aenter__()

        if self.config.telegram:
            self.notifier = TelegramNotifier(self.config.telegram)
            await self.notifier.__aenter__()
            await self.notifier.send_startup_message(len(self.config.targets))

        self.storage = SQLiteStorage(self.config.storage)

        # Setup signal handlers
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, lambda: asyncio.create_task(self.shutdown()))

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.shutdown()

    async def shutdown(self) -> None:
        """Graceful shutdown."""
        if not self.running:
            return

        logger.info("Shutting down UpTimer...")
        self.running = False

        # Cancel all running tasks
        for task in self._tasks:
            task.cancel()

        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

        if self.checker:
            await self.checker.__aexit__(None, None, None)

        if self.notifier:
            try:
                await self.notifier.send_shutdown_message()
            except Exception:
                pass
            await self.notifier.__aexit__(None, None, None)

        if self.storage:
            self.storage.close()

        logger.info("UpTimer stopped")

    async def run_check_cycle(self) -> list[CheckResult]:
        """Run a single check cycle for all targets."""
        all_results = []

        for target in self.config.targets:
            results = await self.checker.check_target(target)
            all_results.extend(results)

        # Store results
        if self.storage:
            self.storage.store_results(all_results)

        # Send notifications for failures/warnings
        if self.notifier:
            for result in all_results:
                await self.notifier.send_check_result(result)

        return all_results

    async def run_forever(self) -> None:
        """Run the monitoring loop forever."""
        self.running = True
        logger.info(f"Starting UpTimer with {len(self.config.targets)} targets")

        while self.running:
            cycle_start = datetime.utcnow()

            try:
                results = await self.run_check_cycle()

                # Log summary
                success_count = sum(1 for r in results if r.success)
                logger.info(f"Check cycle complete: {success_count}/{len(results)} passed")

                # Send periodic summary (every 10 cycles)
                if self.notifier and len(self._tasks) % 10 == 0:
                    await self.notifier.send_summary(results)

            except Exception as e:
                logger.error(f"Error in check cycle: {e}")

            # Cleanup old data periodically
            if self.storage:
                self.storage.cleanup_old_results()

            # Wait for next cycle
            cycle_duration = (datetime.utcnow() - cycle_start).total_seconds()
            sleep_time = max(0, self.config.check_interval_seconds - cycle_duration)

            if sleep_time > 0:
                await asyncio.sleep(sleep_time)

    async def run_once(self) -> list[CheckResult]:
        """Run a single check cycle and return results."""
        logger.info(f"Running single check cycle for {len(self.config.targets)} targets")
        try:
            return await self.run_check_cycle()
        finally:
            # Ensure cleanup even for single run
            if self.checker:
                await self.checker.__aexit__(None, None, None)
            if self.notifier:
                await self.notifier.__aexit__(None, None, None)