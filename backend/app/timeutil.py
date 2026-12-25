"""Timezone helpers.

Timestamps are always **stored in UTC** (see :func:`app.models.utcnow`).
India Standard Time (IST, UTC+05:30) is the operating timezone for the fraud
desk, so any hour-of-day display and the night-time rule are evaluated in IST.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def to_ist(dt: datetime | None) -> datetime | None:
    """Convert a naive-UTC or aware datetime to an aware IST datetime."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def ist_hour(dt: datetime | None) -> int:
    """Return the hour-of-day (0-23) in IST for a UTC/naive timestamp."""
    converted = to_ist(dt)
    return converted.hour if converted is not None else 0
