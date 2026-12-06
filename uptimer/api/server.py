"""API server for UpTimer - HTTP endpoints for programmatic management."""

import asyncio
import yaml
from pathlib import Path
from typing import Optional
from aiohttp import web
from aiohttp.web_request import Request
from aiohttp.web_response import Response

from uptimer.config.loader import load_config, parse_config
from uptimer.config.schema import Config, Target, CheckType


class ConfigManager:
    """Thread-safe config file manager with atomic writes."""

    def __init__(self, config_path: str):
        self.config_path = Path(config_path)
        self._lock = asyncio.Lock()

    def _target_to_dict(self, target: Target) -> dict:
        """Convert Target to dict for YAML serialization."""
        data = {
            "name": target.name,
            "url": target.url,
            "check_type": target.check_type.value,
            "interval_seconds": target.interval_seconds,
            "timeout_seconds": target.timeout_seconds,
        }
        if target.expected_status_codes != [200, 201, 202, 204, 301, 302, 304, 307, 308]:
            data["expected_status_codes"] = target.expected_status_codes
        if target.ssl_check_days_before_expiry != 30:
            data["ssl_check_days_before_expiry"] = target.ssl_check_days_before_expiry
        if target.latency_threshold_ms != 5000:
            data["latency_threshold_ms"] = target.latency_threshold_ms
        if target.headers:
            data["headers"] = target.headers
        if not target.follow_redirects:
            data["follow_redirects"] = target.follow_redirects
        if not target.verify_ssl:
            data["verify_ssl"] = target.verify_ssl
        if target.schedule:
            data["schedule"] = target.schedule
        return data

    def _dict_to_target(self, data: dict) -> Target:
        """Convert dict to Target."""
        return Target(
            name=data["name"],
            url=data["url"],
            check_type=CheckType(data.get("check_type", "https")),
            interval_seconds=data.get("interval_seconds", 60),
            timeout_seconds=data.get("timeout_seconds", 10),
            expected_status_codes=data.get("expected_status_codes", [200, 201, 202, 204, 301, 302, 304, 307, 308]),
            ssl_check_days_before_expiry=data.get("ssl_check_days_before_expiry", 30),
            latency_threshold_ms=data.get("latency_threshold_ms", 5000),
            headers=data.get("headers", {}),
            follow_redirects=data.get("follow_redirects", True),
            verify_ssl=data.get("verify_ssl", True),
            schedule=data.get("schedule"),
        )

    async def load(self) -> Config:
        """Load config from file."""
        async with self._lock:
            return load_config(str(self.config_path))

    async def save(self, config: Config) -> None:
        """Save config to file atomically."""
        async with self._lock:
            # Load existing raw data to preserve non-target fields
            with open(self.config_path, "r") as f:
                raw_data = yaml.safe_load(f) or {}

            # Update targets
            raw_data["targets"] = [self._target_to_dict(t) for t in config.targets]

            # Write to temp file then rename (atomic on POSIX)
            temp_path = self.config_path.with_suffix(".yaml.tmp")
            with open(temp_path, "w") as f:
                yaml.dump(raw_data, f, default_flow_style=False, sort_keys=False)
            temp_path.replace(self.config_path)

    async def get_targets(self) -> list[Target]:
        """Get all targets."""
        config = await self.load()
        return config.targets

    async def get_target(self, name: str) -> Optional[Target]:
        """Get a single target by name."""
        targets = await self.get_targets()
        for t in targets:
            if t.name == name:
                return t
        return None

    async def add_target(self, target: Target) -> None:
        """Add a new target."""
        config = await self.load()
        # Check for duplicate
        for t in config.targets:
            if t.name == target.name or t.url == target.url:
                raise ValueError(f"Target already exists: {target.name} ({target.url})")
        config.targets.append(target)
        await self.save(config)

    async def remove_target(self, name: str) -> bool:
        """Remove a target by name. Returns True if removed."""
        config = await self.load()
        original_len = len(config.targets)
        config.targets = [t for t in config.targets if t.name != name]
        if len(config.targets) == original_len:
            return False
        await self.save(config)
        return True


async def list_targets(request: Request) -> Response:
    """GET /api/targets - List all targets."""
    manager: ConfigManager = request.app["config_manager"]
    targets = await manager.get_targets()
    return web.json_response([{
        "name": t.name,
        "url": t.url,
        "check_type": t.check_type.value,
        "interval_seconds": t.interval_seconds,
        "timeout_seconds": t.timeout_seconds,
        "schedule": t.schedule,
    } for t in targets])


async def get_target(request: Request) -> Response:
    """GET /api/targets/{name} - Get a single target."""
    manager: ConfigManager = request.app["config_manager"]
    name = request.match_info["name"]
    target = await manager.get_target(name)
    if target is None:
        return web.json_response({"error": "Target not found"}, status=404)
    return web.json_response({
        "name": target.name,
        "url": target.url,
        "check_type": target.check_type.value,
        "interval_seconds": target.interval_seconds,
        "timeout_seconds": target.timeout_seconds,
        "expected_status_codes": target.expected_status_codes,
        "ssl_check_days_before_expiry": target.ssl_check_days_before_expiry,
        "latency_threshold_ms": target.latency_threshold_ms,
        "headers": target.headers,
        "follow_redirects": target.follow_redirects,
        "verify_ssl": target.verify_ssl,
        "schedule": target.schedule,
    })


async def add_target(request: Request) -> Response:
    """POST /api/targets - Add a new target."""
    manager: ConfigManager = request.app["config_manager"]
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON body"}, status=400)

    # Validate required fields
    if "url" not in data:
        return web.json_response({"error": "Missing required field: url"}, status=400)

    # Derive name from URL if not provided
    name = data.get("name")
    if not name:
        from urllib.parse import urlparse
        parsed = urlparse(data["url"])
        name = parsed.netloc or parsed.path
        name = name.replace("www.", "").replace(".", "-")

    # Validate check_type
    check_type_str = data.get("check_type", "https")
    try:
        check_type = CheckType(check_type_str)
    except ValueError:
        return web.json_response(
            {"error": f"Invalid check_type: {check_type_str}. Use: http, https, ssl, tcp"},
            status=400
        )

    # Create target
    target = Target(
        name=name,
        url=data["url"],
        check_type=check_type,
        interval_seconds=data.get("interval_seconds", 60),
        timeout_seconds=data.get("timeout_seconds", 10),
        expected_status_codes=data.get("expected_status_codes", [200, 201, 202, 204, 301, 302, 304, 307, 308]),
        ssl_check_days_before_expiry=data.get("ssl_check_days_before_expiry", 30),
        latency_threshold_ms=data.get("latency_threshold_ms", 5000),
        headers=data.get("headers", {}),
        follow_redirects=data.get("follow_redirects", True),
        verify_ssl=data.get("verify_ssl", True),
        schedule=data.get("schedule"),
    )

    try:
        await manager.add_target(target)
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=409)

    return web.json_response({
        "name": target.name,
        "url": target.url,
        "check_type": target.check_type.value,
        "interval_seconds": target.interval_seconds,
        "timeout_seconds": target.timeout_seconds,
        "schedule": target.schedule,
    }, status=201)


async def remove_target(request: Request) -> Response:
    """DELETE /api/targets/{name} - Remove a target."""
    manager: ConfigManager = request.app["config_manager"]
    name = request.match_info["name"]
    removed = await manager.remove_target(name)
    if not removed:
        return web.json_response({"error": "Target not found"}, status=404)
    return web.json_response({"message": f"Target {name} removed"})


def create_app(config_path: str) -> web.Application:
    """Create the aiohttp application."""
    app = web.Application()
    app["config_manager"] = ConfigManager(config_path)

    # Routes
    app.router.add_get("/api/targets", list_targets)
    app.router.add_get("/api/targets/{name}", get_target)
    app.router.add_post("/api/targets", add_target)
    app.router.add_delete("/api/targets/{name}", remove_target)

    return app


async def run_server(config_path: str, host: str = "0.0.0.0", port: int = 8080) -> None:
    """Run the API server."""
    app = create_app(config_path)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    print(f"API server running on http://{host}:{port}")
    try:
        await asyncio.Event().wait()  # Run forever
    except KeyboardInterrupt:
        pass
    finally:
        await runner.cleanup()