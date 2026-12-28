"""Local business dates over UTC storage; no application initialization or I/O."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "America/Caracas"


def validate_timezone(value: str) -> str:
    try:
        if not isinstance(value, str) or not value:
            raise ValueError()
        ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("An IANA business timezone is required") from None
    return value


def utc_naive(value: datetime) -> datetime:
    """Persisted naive timestamps mean UTC, independently of the machine zone."""
    return (
        value.astimezone(timezone.utc).replace(tzinfo=None)
        if value.tzinfo is not None
        else value
    )


def aware_utc(value: datetime) -> datetime:
    return utc_naive(value).replace(tzinfo=timezone.utc)


def local_day(value: datetime, zone: str = DEFAULT_TIMEZONE) -> date:
    return aware_utc(value).astimezone(ZoneInfo(validate_timezone(zone))).date()


def day_bounds(day: date, zone: str = DEFAULT_TIMEZONE) -> tuple[datetime, datetime]:
    """Half-open UTC boundaries honoring offset changes, including historical ones."""
    if type(day) is not date or day == date.max:
        raise ValueError("A calendar day with a following day is required")
    selected = ZoneInfo(validate_timezone(zone))
    start = datetime.combine(day, time(), selected)
    end = datetime.combine(day + timedelta(days=1), time(), selected)
    try:
        return utc_naive(start), utc_naive(end)
    except (OverflowError, ValueError):
        raise ValueError("The calendar day is outside UTC storage bounds") from None
