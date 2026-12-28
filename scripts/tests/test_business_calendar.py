"""Calendar storage, local midnight and configured timezone contracts."""

from datetime import date, datetime, timedelta, timezone
import os
import time
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from backend.app.core.business_calendar import (
    DEFAULT_TIMEZONE,
    aware_utc,
    day_bounds,
    local_day,
    utc_naive,
    validate_timezone,
)


class BusinessCalendarTests(unittest.TestCase):
    def test_default_matches_venezuelan_business_calendar(self):
        self.assertEqual(DEFAULT_TIMEZONE, "America/Caracas")

    def test_early_utc_hours_still_belong_to_the_previous_caracas_day(self):
        self.assertEqual(
            local_day(datetime(2026, 10, 30, 3, 59, 59, tzinfo=timezone.utc)),
            date(2026, 10, 29),
        )
        self.assertEqual(
            local_day(datetime(2026, 10, 30, 4, tzinfo=timezone.utc)),
            date(2026, 10, 30),
        )

    def test_naive_stored_timestamps_mean_utc(self):
        value = datetime(2026, 10, 30, 3, 30)
        self.assertEqual(
            local_day(value), local_day(value.replace(tzinfo=timezone.utc))
        )
        self.assertEqual(aware_utc(value), value.replace(tzinfo=timezone.utc))

    def test_machine_timezone_does_not_reinterpret_naive_storage(self):
        if not hasattr(time, "tzset"):
            self.skipTest("POSIX timezone process controls are unavailable")
        try:
            with patch.dict(os.environ, {"TZ": "Pacific/Honolulu"}):
                time.tzset()
                self.assertEqual(
                    local_day(datetime(2026, 10, 30, 3, 30)), date(2026, 10, 29)
                )
        finally:
            time.tzset()

    def test_aware_offsets_are_converted_before_choosing_the_business_date(self):
        value = datetime(2026, 10, 30, 12, 30, tzinfo=ZoneInfo("Asia/Tokyo"))
        self.assertEqual(local_day(value), date(2026, 10, 29))
        self.assertEqual(utc_naive(value), datetime(2026, 10, 30, 3, 30))

    def test_caracas_day_has_half_open_utc_boundaries(self):
        start, end = day_bounds(date(2026, 10, 29))
        self.assertEqual(start, datetime(2026, 10, 29, 4))
        self.assertEqual(end, datetime(2026, 10, 30, 4))
        self.assertIsNone(start.tzinfo)
        self.assertIsNone(end.tzinfo)
        self.assertEqual(day_bounds(date(2026, 10, 30))[0], end)

    def test_spring_forward_day_is_not_forced_to_24_hours(self):
        start, end = day_bounds(date(2026, 3, 8), "America/New_York")
        self.assertEqual(end - start, timedelta(hours=23))
        self.assertEqual(day_bounds(date(2026, 3, 9), "America/New_York")[0], end)

    def test_fall_back_day_is_not_forced_to_24_hours(self):
        start, end = day_bounds(date(2026, 11, 1), "America/New_York")
        self.assertEqual(end - start, timedelta(hours=25))
        self.assertEqual(day_bounds(date(2026, 11, 2), "America/New_York")[0], end)

    def test_historical_caracas_half_hour_changes_use_iana_rules(self):
        for day, minutes in (
            (date(2007, 12, 9), 24 * 60 + 30),
            (date(2016, 5, 1), 24 * 60 - 30),
        ):
            with self.subTest(day=day):
                start, end = day_bounds(day)
                self.assertEqual(end - start, timedelta(minutes=minutes))

    def test_explicit_utc_override_is_preserved(self):
        self.assertEqual(
            day_bounds(date(2026, 10, 30), "UTC"),
            (datetime(2026, 10, 30), datetime(2026, 10, 31)),
        )
        self.assertEqual(
            local_day(datetime(2026, 10, 30, 3, 30), "UTC"), date(2026, 10, 30)
        )

    def test_leap_day_and_year_boundaries_are_contiguous(self):
        for day, next_day in (
            (date(2028, 2, 29), date(2028, 3, 1)),
            (date(2026, 12, 31), date(2027, 1, 1)),
        ):
            with self.subTest(day=day):
                self.assertEqual(day_bounds(day)[1], day_bounds(next_day)[0])

    def test_invalid_zone_errors_do_not_echo_values(self):
        for value in (None, [], "", "../PRIVATE-MARKER", "PRIVATE-MARKER"):
            with self.subTest(kind=type(value).__name__), self.assertRaises(
                ValueError
            ) as raised:
                validate_timezone(value)
            self.assertNotIn("PRIVATE-MARKER", str(raised.exception))

    def test_invalid_calendar_days_fail_with_controlled_errors(self):
        for value in (None, True, "2026-10-30", datetime(2026, 10, 30), date.max):
            with self.subTest(kind=type(value).__name__), self.assertRaises(ValueError):
                day_bounds(value)

    def test_utc_underflow_is_not_exposed_as_an_overflow_trace(self):
        with self.assertRaises(ValueError):
            day_bounds(date.min, "Asia/Tokyo")


if __name__ == "__main__":
    unittest.main()
