"""Schedule parsing utilities for UpTimer."""

import re
from typing import Optional


# Common human-readable schedules mapped to cron expressions
SCHEDULE_PRESETS = {
    "every minute": "* * * * *",
    "every 5 minutes": "*/5 * * * *",
    "every 15 minutes": "*/15 * * * *",
    "every 30 minutes": "*/30 * * * *",
    "hourly": "0 * * * *",
    "every 2 hours": "0 */2 * * *",
    "every 6 hours": "0 */6 * * *",
    "every 12 hours": "0 */12 * * *",
    "daily": "0 6 * * *",
    "every day": "0 6 * * *",
    "every 2 days": "0 6 */2 * *",
    "every 3 days": "0 6 */3 * *",
    "every 5 days": "0 6 */5 * *",
    "every week": "0 6 * * 0",
    "weekly": "0 6 * * 0",
    "monthly": "0 6 1 * *",
}


def parse_human_schedule(schedule: str) -> Optional[str]:
    """
    Parse human-readable schedule to cron expression.

    Examples:
        "every 2 days" -> "0 6 */2 * *"
        "every 5 days" -> "0 6 */5 * *"
        "daily" -> "0 6 * * *"
        "0 */6 * * *" -> "0 */6 * * *" (pass-through for cron)
    """
    if not schedule:
        return None

    schedule = schedule.strip().lower()

    # If it looks like a cron expression already (contains * or numbers with spaces)
    if re.match(r'^[\d\*\/\-\,\s]+$', schedule) and len(schedule.split()) >= 5:
        return schedule

    # Check presets
    if schedule in SCHEDULE_PRESETS:
        return SCHEDULE_PRESETS[schedule]

    # Try to parse "every X days/hours/minutes"
    match = re.match(r'^every\s+(\d+)\s+(minute|minutes|hour|hours|day|days|week|weeks|month|months)$', schedule)
    if match:
        value = int(match.group(1))
        unit = match.group(2)

        if unit in ("minute", "minutes"):
            return f"*/{value} * * * *"
        elif unit in ("hour", "hours"):
            return f"0 */{value} * * *"
        elif unit in ("day", "days"):
            return f"0 6 */{value} * *"
        elif unit in ("week", "weeks"):
            return f"0 6 * * */{value}"
        elif unit in ("month", "months"):
            # Monthly is tricky with cron, use day 1 of every N months
            return f"0 6 1 */{value} *"

    # Try "every X" (assume days)
    match = re.match(r'^every\s+(\d+)$', schedule)
    if match:
        value = int(match.group(1))
        return f"0 6 */{value} * *"

    return None


def get_cron_for_render(schedule: str) -> str:
    """Get cron expression suitable for Render Cron Job."""
    cron = parse_human_schedule(schedule)
    if cron:
        return cron
    # Default to every 6 hours if unrecognized
    return "0 */6 * * *"


def describe_cron(cron: str) -> str:
    """Human-readable description of a cron expression."""
    # Basic parsing for common patterns (more descriptive than preset keys)
    parts = cron.split()
    if len(parts) == 5:
        minute, hour, day, month, dow = parts
        if minute == "0" and hour == "6" and day == "*" and month == "*" and dow == "*":
            return "daily at 6:00 AM"
        if minute == "0" and hour == "6" and day.startswith("*/") and month == "*" and dow == "*":
            days = day[2:]
            return f"every {days} days at 6:00 AM"
        if minute == "0" and hour.startswith("*/") and day == "*" and month == "*" and dow == "*":
            hours = hour[2:]
            return f"every {hours} hours"
        if minute.startswith("*/") and hour == "*" and day == "*" and month == "*" and dow == "*":
            mins = minute[2:]
            return f"every {mins} minutes"

    # Reverse lookup for presets
    for human, cron_expr in SCHEDULE_PRESETS.items():
        if cron_expr == cron:
            return human

    return cron