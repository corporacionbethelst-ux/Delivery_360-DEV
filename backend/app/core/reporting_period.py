"""Bounded local calendar windows, queried as half-open UTC timestamps."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from app.core.config import settings
from app.core.business_calendar import aware_utc, utc_naive, local_day, day_bounds


@dataclass(frozen=True)
class ReportingWindow:
    start: datetime
    end: datetime
    zone: str
    dates: tuple[date, ...]


def calendar_window(days: int = 7, now: datetime | None = None) -> ReportingWindow:
    if type(days) is not int or not 1 <= days <= 31:
        raise ValueError("El período admite entre 1 y 31 días")
    clock = aware_utc(now or datetime.now(timezone.utc))
    zone = ZoneInfo(settings.CELERY_TIMEZONE)
    today = local_day(clock, zone.key)
    first = today - timedelta(days=days - 1)
    start, _ = day_bounds(first, zone.key)
    return ReportingWindow(
        start,
        utc_naive(clock),
        zone.key,
        tuple(first + timedelta(days=i) for i in range(days)),
    )


def explicit_window(start: datetime, end: datetime) -> ReportingWindow:
    start, end = utc_naive(start), utc_naive(end)
    if end <= start or end - start > timedelta(days=32):
        raise ValueError("El intervalo debe ser positivo y no superar 32 días")
    zone = ZoneInfo(settings.CELERY_TIMEZONE)
    first = aware_utc(start).astimezone(zone).date()
    last = aware_utc(end - timedelta(microseconds=1)).astimezone(zone).date()
    return ReportingWindow(
        start,
        end,
        zone.key,
        tuple(first + timedelta(days=i) for i in range((last - first).days + 1)),
    )
