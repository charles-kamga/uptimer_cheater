"""Tests for schedule parsing utilities."""

import pytest

from uptimer.utils.schedule import (
    parse_human_schedule,
    get_cron_for_render,
    describe_cron,
    SCHEDULE_PRESETS
)


class TestParseHumanSchedule:
    """Tests for parse_human_schedule function."""

    # Test preset schedules
    def test_preset_every_minute(self):
        assert parse_human_schedule("every minute") == "* * * * *"

    def test_preset_every_5_minutes(self):
        assert parse_human_schedule("every 5 minutes") == "*/5 * * * *"

    def test_preset_every_15_minutes(self):
        assert parse_human_schedule("every 15 minutes") == "*/15 * * * *"

    def test_preset_every_30_minutes(self):
        assert parse_human_schedule("every 30 minutes") == "*/30 * * * *"

    def test_preset_hourly(self):
        assert parse_human_schedule("hourly") == "0 * * * *"

    def test_preset_every_2_hours(self):
        assert parse_human_schedule("every 2 hours") == "0 */2 * * *"

    def test_preset_every_6_hours(self):
        assert parse_human_schedule("every 6 hours") == "0 */6 * * *"

    def test_preset_every_12_hours(self):
        assert parse_human_schedule("every 12 hours") == "0 */12 * * *"

    def test_preset_daily(self):
        assert parse_human_schedule("daily") == "0 6 * * *"

    def test_preset_every_day(self):
        assert parse_human_schedule("every day") == "0 6 * * *"

    def test_preset_every_2_days(self):
        assert parse_human_schedule("every 2 days") == "0 6 */2 * *"

    def test_preset_every_3_days(self):
        assert parse_human_schedule("every 3 days") == "0 6 */3 * *"

    def test_preset_every_5_days(self):
        assert parse_human_schedule("every 5 days") == "0 6 */5 * *"

    def test_preset_every_week(self):
        assert parse_human_schedule("every week") == "0 6 * * 0"

    def test_preset_weekly(self):
        assert parse_human_schedule("weekly") == "0 6 * * 0"

    def test_preset_monthly(self):
        assert parse_human_schedule("monthly") == "0 6 1 * *"

    # Test case insensitivity
    def test_case_insensitive(self):
        assert parse_human_schedule("EVERY MINUTE") == "* * * * *"
        assert parse_human_schedule("Every Minute") == "* * * * *"
        assert parse_human_schedule("Every 2 Days") == "0 6 */2 * *"

    # Test whitespace handling
    def test_whitespace_handling(self):
        assert parse_human_schedule("  every minute  ") == "* * * * *"
        assert parse_human_schedule("\tevery 5 minutes\n") == "*/5 * * * *"

    # Test "every X minutes/hours/days/weeks/months" patterns
    def test_every_x_minutes(self):
        assert parse_human_schedule("every 10 minutes") == "*/10 * * * *"
        assert parse_human_schedule("every 1 minute") == "*/1 * * * *"

    def test_every_x_hours(self):
        assert parse_human_schedule("every 3 hours") == "0 */3 * * *"
        assert parse_human_schedule("every 1 hour") == "0 */1 * * *"

    def test_every_x_days(self):
        assert parse_human_schedule("every 7 days") == "0 6 */7 * *"
        assert parse_human_schedule("every 1 day") == "0 6 */1 * *"

    def test_every_x_weeks(self):
        assert parse_human_schedule("every 2 weeks") == "0 6 * * */2"
        assert parse_human_schedule("every 1 week") == "0 6 * * */1"

    def test_every_x_months(self):
        assert parse_human_schedule("every 3 months") == "0 6 1 */3 *"
        assert parse_human_schedule("every 1 month") == "0 6 1 */1 *"

    # Test "every X" (assumes days)
    def test_every_x_assumes_days(self):
        assert parse_human_schedule("every 4") == "0 6 */4 * *"
        assert parse_human_schedule("every 10") == "0 6 */10 * *"

    # Test cron expression pass-through
    def test_cron_expression_passthrough(self):
        assert parse_human_schedule("0 */6 * * *") == "0 */6 * * *"
        assert parse_human_schedule("0 0 * * 0") == "0 0 * * 0"
        assert parse_human_schedule("*/15 * * * *") == "*/15 * * * *"
        assert parse_human_schedule("0 9 * * 1-5") == "0 9 * * 1-5"

    # Test None/empty input
    def test_none_input(self):
        assert parse_human_schedule(None) is None

    def test_empty_string(self):
        assert parse_human_schedule("") is None

    def test_whitespace_only(self):
        assert parse_human_schedule("   ") is None

    # Test unrecognized schedules return None
    def test_unrecognized_returns_none(self):
        assert parse_human_schedule("invalid") is None
        assert parse_human_schedule("every foo") is None
        assert parse_human_schedule("random text") is None


class TestGetCronForRender:
    """Tests for get_cron_for_render function."""

    def test_returns_parsed_cron(self):
        assert get_cron_for_render("every 2 days") == "0 6 */2 * *"
        assert get_cron_for_render("hourly") == "0 * * * *"

    def test_returns_default_for_unrecognized(self):
        assert get_cron_for_render("invalid") == "0 */6 * * *"
        assert get_cron_for_render("") == "0 */6 * * *"
        assert get_cron_for_render(None) == "0 */6 * * *"

    def test_passthrough_cron(self):
        assert get_cron_for_render("0 */3 * * *") == "0 */3 * * *"


class TestDescribeCron:
    """Tests for describe_cron function."""

    def test_known_presets(self):
        assert describe_cron("* * * * *") == "every minute"
        assert describe_cron("*/5 * * * *") == "every 5 minutes"
        assert describe_cron("0 * * * *") == "hourly"
        assert describe_cron("0 6 * * *") == "daily at 6:00 AM"
        assert describe_cron("0 6 */2 * *") == "every 2 days at 6:00 AM"
        assert describe_cron("0 */6 * * *") == "every 6 hours"
        assert describe_cron("*/15 * * * *") == "every 15 minutes"

    def test_unknown_cron_returns_original(self):
        assert describe_cron("0 9 * * 1-5") == "0 9 * * 1-5"
        assert describe_cron("30 2 * * *") == "30 2 * * *"

    def test_edge_cases(self):
        # Test with extra spaces
        assert describe_cron("0  6  *  *  *") == "daily at 6:00 AM"