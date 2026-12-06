"""CLI entry point for UpTimer."""

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from urllib.parse import urlparse

from uptimer.config.loader import load_config, create_sample_config
from uptimer.config.schema import Config, Target, CheckType
from uptimer.core.app import UpTimerApp
from uptimer.utils.schedule import parse_human_schedule
from uptimer.api.server import run_server as run_api_server


def setup_logging(level: str = "INFO") -> None:
    """Configure logging."""
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


async def run_monitor(config_path: str) -> int:
    """Run the monitor continuously."""
    config = load_config(config_path)
    setup_logging(config.log_level)

    async with UpTimerApp(config) as app:
        await app.run_forever()

    return 0


async def run_once(config_path: str, schedule_filter: str = None) -> int:
    """Run a single check cycle, optionally filtered by schedule."""
    config = load_config(config_path)
    setup_logging(config.log_level)

    # Filter targets by schedule if provided
    if schedule_filter:
        original_count = len(config.targets)
        config.targets = [t for t in config.targets if t.schedule and schedule_filter.lower() in t.schedule.lower()]
        if not config.targets:
            print(f"No targets match schedule filter: {schedule_filter}")
            return 0
        print(f"Filtered to {len(config.targets)}/{original_count} targets matching '{schedule_filter}'")
    elif schedule_filter == "":
        # Empty string filter matches nothing
        print("Empty schedule filter matches no targets")
        return 0

    async with UpTimerApp(config) as app:
        results = await app.run_once()

        # Print results
        for result in results:
            status = "✅" if result.success else "❌"
            print(f"{status} {result.target_name} ({result.check_type.value})")
            if result.status_code:
                print(f"    Status: {result.status_code}")
            if result.response_time_ms:
                print(f"    Latency: {result.response_time_ms:.0f}ms")
            if result.ssl_expiry_days is not None:
                print(f"    SSL Expiry: {result.ssl_expiry_days} days")
            if result.error:
                print(f"    Error: {result.error}")

    return 0


async def show_stats(config_path: str, hours: int = 24) -> int:
    """Show uptime statistics."""
    config = load_config(config_path)

    from uptimer.storage.sqlite import SQLiteStorage
    storage = SQLiteStorage(config.storage)

    print(f"\nUptime Statistics (last {hours} hours):")
    print("=" * 60)

    for target in config.targets:
        for check_type in ["https", "ssl"]:
            stats = storage.get_uptime_stats(target.name, check_type, hours)
            if stats["total_checks"] > 0:
                print(f"\n{target.name} ({check_type.upper()}):")
                print(f"  Checks: {stats['total_checks']}")
                print(f"  Uptime: {stats['uptime_percentage']:.1f}%")
                if stats["avg_response_time_ms"]:
                    print(f"  Avg Latency: {stats['avg_response_time_ms']:.0f}ms")

    storage.close()
    return 0


def create_config(config_path: str, include_samples: bool = False) -> int:
    """Create a sample configuration file."""
    create_sample_config(config_path, include_sample_targets=include_samples)
    print(f"Sample configuration created at: {config_path}")
    print("Edit the file to add your targets and Telegram credentials.")
    return 0


def add_target(config_path: str, url: str, name: str = None, schedule: str = None,
               check_type: str = "https", timeout: int = 10) -> int:
    """Add a target to the configuration."""
    import yaml
    from uptimer.config.schema import CheckType as CheckTypeEnum

    path = Path(config_path)
    if not path.exists():
        print(f"Config file not found: {config_path}. Run 'uptimer init' first.")
        return 1

    # Parse URL to get name if not provided
    if not name:
        parsed = urlparse(url)
        name = parsed.netloc or parsed.path
        name = name.replace("www.", "").replace(".", "-")

    # Validate check_type
    try:
        check_type_enum = CheckTypeEnum(check_type)
    except ValueError:
        print(f"Invalid check_type: {check_type}. Use: http, https, ssl, tcp")
        return 1

    # Load existing config
    with open(path, "r") as f:
        data = yaml.safe_load(f) or {}

    if "targets" not in data:
        data["targets"] = []

    # Check if target already exists
    for t in data["targets"]:
        if t.get("url") == url or t.get("name") == name:
            print(f"Target already exists: {name} ({url})")
            return 1

    # Add new target
    # Parse human-readable schedule to cron expression
    cron_schedule = parse_human_schedule(schedule) if schedule else None

    new_target = {
        "name": name,
        "url": url,
        "check_type": check_type,
        "timeout_seconds": timeout,
    }
    if schedule:
        new_target["schedule"] = schedule  # Keep human-readable
    if cron_schedule:
        new_target["cron_schedule"] = cron_schedule  # Store cron for Render

    data["targets"].append(new_target)

    # Write back
    with open(path, "w") as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False)

    print(f"✅ Added target: {name} ({url})")
    if schedule:
        print(f"   Schedule: {schedule}")
    print(f"   Check type: {check_type}")
    return 0


def list_targets(config_path: str) -> int:
    """List all configured targets."""
    import yaml
    path = Path(config_path)
    if not path.exists():
        print(f"Config file not found: {config_path}")
        return 1

    with open(path, "r") as f:
        data = yaml.safe_load(f) or {}

    targets = data.get("targets", [])
    if not targets:
        print("No targets configured.")
        return 0

    print(f"\nConfigured targets ({len(targets)}):")
    print("=" * 60)
    for t in targets:
        schedule = t.get("schedule", "continuous")
        print(f"  📍 {t['name']}")
        print(f"     URL: {t['url']}")
        print(f"     Type: {t.get('check_type', 'https')}")
        print(f"     Schedule: {schedule}")
        print()

    return 0


def remove_target(config_path: str, name: str) -> int:
    """Remove a target from configuration."""
    import yaml
    path = Path(config_path)
    if not path.exists():
        print(f"Config file not found: {config_path}")
        return 1

    with open(path, "r") as f:
        data = yaml.safe_load(f) or {}

    targets = data.get("targets", [])
    original_len = len(targets)
    data["targets"] = [t for t in targets if t.get("name") != name]

    if len(data["targets"]) == original_len:
        print(f"Target not found: {name}")
        return 1

    with open(path, "w") as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False)

    print(f"✅ Removed target: {name}")
    return 0


async def run_api(config_path: str, host: str = "0.0.0.0", port: int = 8080) -> int:
    """Run the API server."""
    from uptimer.api.server import run_server
    setup_logging("INFO")
    await run_server(config_path, host, port)
    return 0


def main() -> int:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(description="UpTimer - Website uptime monitoring")
    parser.add_argument("-c", "--config", default="config.yaml", help="Path to config file")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Run continuously
    subparsers.add_parser("run", help="Run monitor continuously")

    # Run once
    once_parser = subparsers.add_parser("once", help="Run a single check cycle")
    once_parser.add_argument("--schedule", help="Filter targets by schedule (e.g., 'every 2 days')")

    # Show stats
    stats_parser = subparsers.add_parser("stats", help="Show uptime statistics")
    stats_parser.add_argument("--hours", type=int, default=24, help="Hours of history to analyze")

    # Create sample config
    config_parser = subparsers.add_parser("init", help="Create sample configuration file")
    config_parser.add_argument("path", nargs="?", default="config.yaml", help="Output path")

    # Add target
    add_parser = subparsers.add_parser("add", help="Add a target to monitor")
    add_parser.add_argument("url", help="URL to monitor (e.g., https://example.com)")
    add_parser.add_argument("-n", "--name", help="Custom name (default: derived from URL)")
    add_parser.add_argument("-s", "--schedule", help="Schedule (e.g., 'every 2 days', '0 */6 * * *')")
    add_parser.add_argument("-t", "--type", default="https", choices=["http", "https", "ssl", "tcp"],
                           help="Check type (default: https)")
    add_parser.add_argument("--timeout", type=int, default=10, help="Timeout in seconds (default: 10)")

    # List targets
    subparsers.add_parser("list", help="List all configured targets")

    # Remove target
    remove_parser = subparsers.add_parser("remove", help="Remove a target")
    remove_parser.add_argument("name", help="Name of target to remove")

    # API server
    api_parser = subparsers.add_parser("api", help="Start API server for programmatic management")
    api_parser.add_argument("--host", default="0.0.0.0", help="Host to bind to (default: 0.0.0.0)")
    api_parser.add_argument("--port", type=int, default=8080, help="Port to bind to (default: 8080)")

    args = parser.parse_args()

    try:
        if args.command == "run":
            return asyncio.run(run_monitor(args.config))
        elif args.command == "once":
            return asyncio.run(run_once(args.config, args.schedule))
        elif args.command == "stats":
            return asyncio.run(show_stats(args.config, args.hours))
        elif args.command == "init":
            return create_config(args.path)
        elif args.command == "add":
            return add_target(args.config, args.url, args.name, args.schedule, args.type, args.timeout)
        elif args.command == "list":
            return list_targets(args.config)
        elif args.command == "remove":
            return remove_target(args.config, args.name)
        elif args.command == "api":
            return asyncio.run(run_api_server(args.config, args.host, args.port))
    except KeyboardInterrupt:
        print("\nInterrupted")
        return 130
    except Exception as e:
        logging.error(f"Error: {e}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())