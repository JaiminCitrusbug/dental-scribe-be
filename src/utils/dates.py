"""Helpers for parsing 'YYYY-MM-DD' filter strings into UTC datetime bounds."""

from datetime import datetime, timedelta, timezone


def day_start(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        d = datetime.fromisoformat(value)
    except ValueError:
        return None
    return d.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)


def day_end_exclusive(value: str | None) -> datetime | None:
    start = day_start(value)
    return start + timedelta(days=1) if start else None
