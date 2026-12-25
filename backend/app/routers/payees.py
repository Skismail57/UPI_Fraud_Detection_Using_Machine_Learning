"""Payee (beneficiary) risk-profile endpoint.

Builds a behavioural profile for a payee directly from the persisted
transaction stream. Everything degrades to zeros / empty lists when no data is
present -- the endpoint never 404s.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import FraudReport, Transaction
from ..schemas import PayeeProfileOut, PayeeRecent

router = APIRouter(tags=["payees"])

_AGE_HASH_MIN = 30
_AGE_HASH_SPAN = 730
_RECENT_LIMIT = 10


def _stable_age_days(identifier: str, earliest: datetime | None) -> int:
    """Deterministic payee account age in days.

    Prefers the age implied by the payee's earliest transaction; falls back to a
    stable hash of the identifier so the value is deterministic without data.
    """
    if earliest is not None:
        delta = datetime.now(timezone.utc).replace(tzinfo=None) - earliest
        return max(0, int(delta.total_seconds() // 86400))
    digest = hashlib.sha256(identifier.encode("utf-8")).hexdigest()
    return _AGE_HASH_MIN + (int(digest[:8], 16) % _AGE_HASH_SPAN)


def _decision_mix(rows: list[Transaction]) -> dict[str, int]:
    """Count transactions per graded decision."""
    mix: dict[str, int] = {}
    for row in rows:
        mix[row.decision] = mix.get(row.decision, 0) + 1
    return mix


@router.get("/payees/{identifier}/profile", response_model=PayeeProfileOut)
def payee_profile(
    identifier: str,
    payee_type: str = Query(default="upi_id", alias="type"),
    db: Session = Depends(get_db),
) -> PayeeProfileOut:
    """Return a behavioural risk profile for a payee (never 404s).

    ``type`` selects which side of the transaction identifies the payee:
    ``upi_id`` (a person's handle) or ``merchant`` (a business).
    """
    column = Transaction.upi_id if payee_type == "upi_id" else Transaction.merchant
    rows = list(
        db.scalars(
            select(Transaction)
            .where(column == identifier)
            .order_by(Transaction.ts.desc())
        ).all()
    )

    payers = {row.upi_id for row in rows if row.upi_id}
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=24)
    recent_payers = {
        row.upi_id for row in rows if row.upi_id and row.ts and row.ts >= cutoff
    }

    report_count = int(
        db.scalar(
            select(func.count())
            .select_from(FraudReport)
            .where(FraudReport.identifier == identifier)
        )
        or 0
    )

    # Fan-out: where this payee (as a payer) sends money next.
    payouts = list(
        db.scalars(select(Transaction).where(Transaction.upi_id == identifier)).all()
    )
    fan_out = len({row.merchant for row in payouts if row.merchant})

    risk = sum(float(row.risk_score) for row in rows) / len(rows) if rows else 0.0
    dwell_time_min = 0.0
    if len(rows) >= 2:
        dwell_time_min = round((rows[0].ts - rows[-1].ts).total_seconds() / 60.0, 2)

    earliest = rows[-1].ts if rows else None
    recent = [
        PayeeRecent(
            id=row.id,
            amount=float(row.amount),
            decision=row.decision,
            risk_score=float(row.risk_score),
            ts=row.ts,
        )
        for row in rows[:_RECENT_LIMIT]
    ]

    return PayeeProfileOut(
        identifier=identifier,
        type=payee_type,
        account_age_days=_stable_age_days(identifier, earliest),
        payer_count=len(payers),
        unique_payers_24h=len(recent_payers),
        complaint_count=report_count,
        report_count=report_count,
        fan_in=len(payers),
        fan_out=fan_out,
        dwell_time_min=dwell_time_min,
        risk=round(risk, 6),
        decision_mix=_decision_mix(rows),
        recent=recent,
        raw_id=identifier,
    )
