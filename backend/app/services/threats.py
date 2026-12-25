"""Threat-indicator seeding and lookup helpers."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ThreatIndicator, Transaction

logger = logging.getLogger(__name__)

# Indicator types the platform understands.
INDICATOR_TYPES: set[str] = {"upi_id", "device", "merchant", "ip", "bank_bin"}

# Default feed seeded once when the table is empty. Values are drawn from the
# simulator's actual mule rings / high-fraud devices and merchants so the hit
# counters and the threat-boosted scoring reflect the data on screen (a feed of
# ids that never appear in traffic would always show zero hits).
DEFAULT_INDICATORS: list[dict] = [
    {"type": "upi_id", "value": "u000245@bharatpay", "risk": 0.93, "source": "regulator"},
    {"type": "upi_id", "value": "u008923@bharatpay", "risk": 0.90, "source": "partner"},
    {"type": "upi_id", "value": "u009503@bharatpay", "risk": 0.89, "source": "internal"},
    {"type": "upi_id", "value": "u005273@bharatpay", "risk": 0.87, "source": "regulator"},
    {"type": "upi_id", "value": "u003428@bharatpay", "risk": 0.86, "source": "partner"},
    {"type": "upi_id", "value": "u006219@bharatpay", "risk": 0.84, "source": "internal"},
    {"type": "device", "value": "DEV00003428", "risk": 0.95, "source": "internal"},
    {"type": "device", "value": "DEV00008923", "risk": 0.90, "source": "partner"},
    {"type": "device", "value": "DEV00009503", "risk": 0.88, "source": "regulator"},
    {"type": "merchant", "value": "m000448@bharatpay", "risk": 0.85, "source": "internal"},
    {"type": "merchant", "value": "m000789@bharatpay", "risk": 0.82, "source": "partner"},
    {"type": "merchant", "value": "m000282@bharatpay", "risk": 0.78, "source": "internal"},
]

# Payload field that each indicator type is matched against.
_TYPE_FIELD = {
    "upi_id": "upi_id",
    "device": "device_id",
    "merchant": "merchant",
}


def seed_threat_indicators(db: Session) -> None:
    """Insert the default threat indicators, de-duplicating by (type, value)."""
    existing = list(db.scalars(select(ThreatIndicator)).all())
    seen: set[tuple[str, str]] = set()
    for row in existing:
        key = (row.type, row.value)
        if key in seen:
            # Collapse duplicate rows left behind by earlier seed runs.
            db.delete(row)
            continue
        seen.add(key)
    for spec in DEFAULT_INDICATORS:
        key = (spec["type"], spec["value"])
        if key in seen:
            continue
        seen.add(key)
        db.add(
            ThreatIndicator(
                id=uuid.uuid4().hex,
                type=spec["type"],
                value=spec["value"],
                risk=float(spec["risk"]),
                source=spec["source"],
                active=True,
            )
        )
    db.commit()
    logger.info("Threat indicators ready (%d total)", len(seen))


def count_hits(db: Session, indicator: ThreatIndicator) -> int:
    """Count transactions matching an indicator (0 for unsupported types)."""
    if indicator.type == "upi_id":
        column = Transaction.upi_id
    elif indicator.type == "device":
        column = Transaction.device_id
    elif indicator.type == "merchant":
        column = Transaction.merchant
    else:
        return 0
    stmt = select(func.count()).select_from(Transaction).where(column == indicator.value)
    return int(db.scalar(stmt) or 0)


def active_indicators(db: Session) -> list[dict]:
    """Return active indicators as plain dicts for scoring."""
    rows = db.scalars(select(ThreatIndicator).where(ThreatIndicator.active.is_(True))).all()
    return [{"type": row.type, "value": row.value, "risk": row.risk} for row in rows]


def match_indicators(indicators: list[dict], data: dict) -> tuple[list[str], float]:
    """Match a payment against active indicators.

    Returns ``(reasons, floor)`` where ``floor`` is the highest matched indicator
    risk (0.0 when nothing matches) so scoring can raise — never lower — risk.
    """
    reasons: list[str] = []
    floor = 0.0
    for indicator in indicators:
        field = _TYPE_FIELD.get(indicator.get("type"))
        if field is None:
            continue
        if data.get(field) != indicator.get("value"):
            continue
        risk = float(indicator.get("risk") or 0.0)
        floor = max(floor, risk)
        reasons.append(
            f"matches active threat indicator {indicator['value']} ({indicator['type']})"
        )
    return reasons, floor

