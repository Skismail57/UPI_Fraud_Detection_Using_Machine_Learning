"""Analytics endpoints. Every figure is computed from persisted rows via SQL."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import Integer, case, cast, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..decision import APPROVE, BLOCK, DECISIONS, HOLD, STEP_UP, WARN
from ..models import Alert, Case, Transaction, utcnow
from ..schemas import (
    DriftFeature,
    DriftOut,
    GeoStat,
    HourStat,
    MerchantStat,
    OverviewOut,
    RealtimeOut,
    RiskBucket,
    TimeseriesPoint,
    TopPayee,
)
from ..security import mask_identifier
from ..services.mldata import baseline_values

router = APIRouter(tags=["metrics"])
logger = logging.getLogger(__name__)

# Map legacy decision strings to the graded model (defensive).
_LEGACY = {"ALLOW": APPROVE, "CHALLENGE": STEP_UP}


def _normalize_decision(decision: str | None) -> str:
    value = (decision or APPROVE).upper()
    return _LEGACY.get(value, value)


# Display timezone offset: timestamps are stored in UTC but the desk reads IST
# (UTC+05:30). Charts shift labels by this many minutes so hours match the clock.
_IST_OFFSET_MIN = 330


def _bucket_strftime(bucket: str) -> str:
    return "%Y-%m-%dT%H:00:00" if bucket == "hour" else "%Y-%m-%dT%H:%M:00"


def compute_overview(db: Session, settings, window_minutes: int | None = None) -> dict:
    """Aggregate high-level metrics over a rolling window."""
    window = int(window_minutes or settings.metrics_window_minutes)
    window = max(1, window)
    start = utcnow() - timedelta(minutes=window)

    total = db.scalar(
        select(func.count()).select_from(Transaction).where(Transaction.ts >= start)
    ) or 0
    fraud = db.scalar(
        select(func.count())
        .select_from(Transaction)
        .where(Transaction.ts >= start, Transaction.is_fraud.is_(True))
    ) or 0
    avg_risk = db.scalar(
        select(func.avg(Transaction.risk_score)).where(Transaction.ts >= start)
    ) or 0.0

    decision_rows = db.execute(
        select(Transaction.decision, func.count())
        .where(Transaction.ts >= start)
        .group_by(Transaction.decision)
    ).all()
    counts = {d: 0 for d in DECISIONS}
    for decision, count in decision_rows:
        key = _normalize_decision(decision)
        if key in counts:
            counts[key] = int(count)

    denom = total or 1
    actions_required = counts[STEP_UP] + counts[HOLD] + counts[BLOCK]
    avg_latency = db.scalar(
        select(func.avg(Transaction.latency_ms)).where(Transaction.ts >= start)
    ) or 0.0
    # Alerts and cases are windowed exactly like the transaction counts above so
    # the summary cards never contradict the tables beside them (an all-time
    # alert count against a rolling-window transaction total was the mismatch).
    pending_alerts = db.scalar(
        select(func.count())
        .select_from(Alert)
        .join(Transaction, Transaction.id == Alert.transaction_id)
        .where(Alert.acknowledged.is_(False), Transaction.ts >= start)
    ) or 0
    open_cases = db.scalar(
        select(func.count())
        .select_from(Case)
        .where(Case.status == "open", Case.created_at >= start)
    ) or 0
    return {
        "total_transactions": int(total),
        "fraud_count": int(fraud),
        "fraud_rate": round(float(fraud) / denom, 6),
        "blocked_count": counts[BLOCK],
        "actions_required": actions_required,
        "avg_risk": round(float(avg_risk), 6),
        "avg_latency_ms": round(float(avg_latency), 3),
        "pending_alerts": int(pending_alerts),
        "open_cases": int(open_cases),
        "window_minutes": window,
        "decisions": {
            APPROVE: counts[APPROVE],
            WARN: counts[WARN],
            STEP_UP: counts[STEP_UP],
            HOLD: counts[HOLD],
            BLOCK: counts[BLOCK],
        },
    }


def compute_timeseries(db: Session, minutes: int, bucket: str) -> list[dict]:
    """Continuous time-bucketed series of totals/fraud/blocked/avg risk.

    Rows are selected by UTC timestamp but the bucket label is shifted to IST so
    the axis reads in the desk's local time rather than UTC.
    """
    minutes = max(1, min(minutes, 24 * 60))
    fmt = _bucket_strftime(bucket)
    label = func.strftime(fmt, Transaction.ts, f"+{_IST_OFFSET_MIN} minutes")
    start = utcnow() - timedelta(minutes=minutes)

    rows = db.execute(
        select(
            label.label("bucket"),
            func.count().label("total"),
            func.sum(case((Transaction.is_fraud.is_(True), 1), else_=0)).label("fraud"),
            func.sum(case((Transaction.decision == "BLOCK", 1), else_=0)).label("blocked"),
            func.avg(Transaction.risk_score).label("avg_risk"),
        )
        .where(Transaction.ts >= start)
        .group_by(label)
    ).all()
    agg = {row.bucket: row for row in rows}

    series: list[dict] = []
    now = (utcnow() + timedelta(minutes=_IST_OFFSET_MIN)).replace(second=0, microsecond=0)
    if bucket == "hour":
        now = now.replace(minute=0)
        step = timedelta(hours=1)
        count = max(1, minutes // 60)
    else:
        step = timedelta(minutes=1)
        count = minutes

    for offset in range(count - 1, -1, -1):
        point_time = now - step * offset
        key = point_time.strftime(fmt)
        row = agg.get(key)
        series.append(
            {
                "ts": point_time,
                "total": int(row.total) if row else 0,
                "fraud": int(row.fraud or 0) if row else 0,
                "blocked": int(row.blocked or 0) if row else 0,
                "avg_risk": round(float(row.avg_risk or 0.0), 6) if row else 0.0,
            }
        )
    return series


def compute_merchants(db: Session, limit: int, window_minutes: int | None = None) -> list[dict]:
    """Top merchants by transaction volume within the same window as the summary.

    Uses the identical rolling window as :func:`compute_overview` so the fraud
    counts on the summary cards and the merchant table always agree.
    """
    limit = max(1, min(limit, 100))
    window = max(1, int(window_minutes)) if window_minutes else None
    stmt = (
        select(
            Transaction.merchant,
            func.count().label("count"),
            func.sum(case((Transaction.is_fraud.is_(True), 1), else_=0)).label("fraud_count"),
            func.avg(Transaction.amount).label("avg_amount"),
        )
        .where(Transaction.merchant.isnot(None))
        .group_by(Transaction.merchant)
        .order_by(func.count().desc())
        .limit(limit)
    )
    if window is not None:
        stmt = stmt.where(Transaction.ts >= utcnow() - timedelta(minutes=window))
    rows = db.execute(stmt).all()
    # Masking is lossy, so two distinct merchants can share a display label
    # (e.g. merchant1239@bharatpay and merchant9239@bharatpay -> m***9@bharatpay).
    # Merge those collisions so the identifier stays unique for callers that key
    # a list on it, and the volume shown matches the single visible label.
    merged: dict[str, dict] = {}
    for row in rows:
        label = mask_identifier(row.merchant)
        count = int(row.count)
        amount_sum = float(row.avg_amount or 0.0) * count
        fraud = int(row.fraud_count or 0)
        entry = merged.get(label)
        if entry is None:
            merged[label] = {
                "merchant": label,
                "count": count,
                "fraud_count": fraud,
                "_amount_sum": amount_sum,
            }
        else:
            entry["count"] += count
            entry["fraud_count"] += fraud
            entry["_amount_sum"] += amount_sum
    return [
        {
            "merchant": entry["merchant"],
            "count": entry["count"],
            "fraud_count": entry["fraud_count"],
            "avg_amount": round(entry["_amount_sum"] / entry["count"], 4)
            if entry["count"]
            else 0.0,
        }
        for entry in merged.values()
    ]


def compute_risk_histogram(db: Session) -> list[dict]:
    """Distribution of risk scores into ten 0.1-wide buckets."""
    bucket_expr = cast(Transaction.risk_score * 10, Integer)
    rows = db.execute(
        select(bucket_expr.label("idx"), func.count().label("count")).group_by(bucket_expr)
    ).all()
    counts: dict[int, int] = {int(row.idx): int(row.count) for row in rows}
    histogram: list[dict] = []
    for idx in range(10):
        histogram.append(
            {
                "bucket": f"{idx / 10:.1f}-{(idx + 1) / 10:.1f}",
                "count": counts.get(idx, 0),
            }
        )
    return histogram


@router.get("/metrics/overview", response_model=OverviewOut)
def metrics_overview(
    request: Request,
    window_minutes: int | None = Query(default=None, ge=1, le=1440),
    db: Session = Depends(get_db),
) -> dict:
    """Rolling overview metrics computed from the DB."""
    return compute_overview(db, request.app.state.settings, window_minutes)


@router.get("/metrics/timeseries", response_model=list[TimeseriesPoint])
def metrics_timeseries(
    minutes: int = Query(default=60, ge=1, le=1440),
    bucket: str = Query(default="minute", pattern="^(minute|hour)$"),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Time-bucketed transaction series."""
    return compute_timeseries(db, minutes, bucket)


@router.get("/metrics/merchants", response_model=list[MerchantStat])
def metrics_merchants(
    request: Request,
    limit: int = Query(default=8, ge=1, le=100),
    window_minutes: int | None = Query(default=None, ge=1, le=1440),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Top merchants by volume, over the same window as the overview summary."""
    window = window_minutes or request.app.state.settings.metrics_window_minutes
    return compute_merchants(db, limit, window)


@router.get("/metrics/risk-histogram", response_model=list[RiskBucket])
def metrics_risk_histogram(db: Session = Depends(get_db)) -> list[dict]:
    """Risk-score distribution (for the analytics page)."""
    return compute_risk_histogram(db)


# --------------------------------------------------------------------------- #
# Realtime / geo / hourly / payees / drift
# --------------------------------------------------------------------------- #
def _percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile (returns 0.0 for an empty sample)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    k = max(1, min(len(ordered), math.ceil(pct * len(ordered))))
    return float(ordered[k - 1])


def compute_realtime(db: Session, settings) -> dict:
    """Live dashboard snapshot for the chosen rolling window."""
    window = max(1, int(settings.metrics_window_minutes))
    start = utcnow() - timedelta(minutes=window)

    total = int(
        db.scalar(select(func.count()).select_from(Transaction).where(Transaction.ts >= start))
        or 0
    )
    fraud = int(
        db.scalar(
            select(func.count())
            .select_from(Transaction)
            .where(Transaction.ts >= start, Transaction.is_fraud.is_(True))
        )
        or 0
    )
    value_blocked = float(
        db.scalar(
            select(func.sum(Transaction.amount)).where(
                Transaction.ts >= start, Transaction.decision.in_([HOLD, BLOCK])
            )
        )
        or 0.0
    )
    actionable = int(
        db.scalar(
            select(func.count())
            .select_from(Transaction)
            .where(Transaction.ts >= start, Transaction.decision.in_([STEP_UP, HOLD, BLOCK]))
        )
        or 0
    )
    false_alarms = int(
        db.scalar(
            select(func.count())
            .select_from(Transaction)
            .where(
                Transaction.ts >= start,
                Transaction.decision.in_([STEP_UP, HOLD, BLOCK]),
                Transaction.is_fraud.is_(False),
            )
        )
        or 0
    )
    latencies = [
        float(v)
        for v in db.scalars(
            select(Transaction.latency_ms).where(Transaction.ts >= start)
        ).all()
        if v is not None
    ]

    return {
        "payments_per_sec": round(total / (window * 60), 4),
        "fraud_rate": round(fraud / total, 6) if total else 0.0,
        "value_blocked_inr": round(value_blocked, 2),
        "false_alarm_rate": round(false_alarms / actionable, 6) if actionable else 0.0,
        "p95_latency_ms": round(_percentile(latencies, 0.95), 3),
        "total_payments": total,
        "window_minutes": window,
    }


def compute_geo(db: Session, minutes: int) -> list[dict]:
    """Per-state totals / fraud derived from the ``location`` column."""
    minutes = max(1, min(minutes, 24 * 60 * 14))
    start = utcnow() - timedelta(minutes=minutes)
    rows = db.execute(
        select(
            Transaction.location.label("state"),
            func.count().label("total"),
            func.sum(case((Transaction.is_fraud.is_(True), 1), else_=0)).label("fraud"),
        )
        .where(Transaction.ts >= start)
        .group_by(Transaction.location)
        .order_by(func.count().desc())
    ).all()
    out: list[dict] = []
    for row in rows:
        total = int(row.total)
        fraud = int(row.fraud or 0)
        out.append(
            {
                "state": row.state or "Unknown",
                "total": total,
                "fraud": fraud,
                "fraud_rate": round(fraud / total, 6) if total else 0.0,
            }
        )
    return out


def compute_hourly(db: Session, hours: int) -> list[dict]:
    """24-hour histogram (hour-of-day) of volume and fraud."""
    hours = max(1, min(hours, 24 * 14))
    start = utcnow() - timedelta(hours=hours)
    rows = db.execute(
        select(
            Transaction.hour.label("hour"),
            func.count().label("total"),
            func.sum(case((Transaction.is_fraud.is_(True), 1), else_=0)).label("fraud"),
        )
        .where(Transaction.ts >= start)
        .group_by(Transaction.hour)
    ).all()
    agg = {int(row.hour): (int(row.total), int(row.fraud or 0)) for row in rows}
    out: list[dict] = []
    for hour in range(24):
        total, fraud = agg.get(hour, (0, 0))
        out.append(
            {
                "hour": hour,
                "total": total,
                "fraud": fraud,
                "fraud_rate": round(fraud / total, 6) if total else 0.0,
            }
        )
    return out


def compute_top_payees(db: Session, limit: int) -> list[dict]:
    """Highest-risk payees across both UPI ids and merchants.

    Candidates are pre-filtered by volume (so we do not scan the whole table),
    then ranked by *risk* -- ``max(avg risk, fraud share)`` -- not by volume.
    """
    limit = max(1, min(limit, 100))
    # Masking is lossy, so distinct payees can collapse to one display label
    # (e.g. user1237@demo and user9237@demo -> u***7@demo). Merge those so the
    # identifier stays unique for callers that key a list on it, and the totals
    # shown match the single visible label.
    merged: dict[tuple[str, str], dict] = {}
    for column, kind in ((Transaction.upi_id, "upi_id"), (Transaction.merchant, "merchant")):
        rows = db.execute(
            select(
                column.label("identifier"),
                func.count().label("total"),
                func.sum(case((Transaction.is_fraud.is_(True), 1), else_=0)).label("fraud"),
                func.avg(Transaction.risk_score).label("avg_risk"),
            )
            .where(column.isnot(None))
            .group_by(column)
            .order_by(func.avg(Transaction.risk_score).desc())
            .limit(limit * 5)
        ).all()
        for row in rows:
            label = mask_identifier(row.identifier)
            total = int(row.total)
            fraud = int(row.fraud or 0)
            avg_risk = float(row.avg_risk or 0.0)
            entry = merged.get((label, kind))
            if entry is None:
                merged[(label, kind)] = {
                    "identifier": label,
                    "type": kind,
                    "total": total,
                    "fraud": fraud,
                    "_risk_sum": avg_risk * total,
                }
            else:
                entry["total"] += total
                entry["fraud"] += fraud
                entry["_risk_sum"] += avg_risk * total
    out: list[dict] = []
    for entry in merged.values():
        total = entry["total"]
        fraud = entry["fraud"]
        avg_risk = entry["_risk_sum"] / total if total else 0.0
        out.append(
            {
                "identifier": entry["identifier"],
                "type": entry["type"],
                "total": total,
                "fraud": fraud,
                "avg_risk": round(avg_risk, 6),
                "risk": round(max(avg_risk, fraud / total if total else 0.0), 6),
            }
        )
    out.sort(key=lambda item: (item["risk"], item["fraud"], item["total"]), reverse=True)
    return out[:limit]


_DRIFT_FEATURES = [
    "amount",
    "device_risk_score",
    "location_risk_score",
    "user_behavior_score",
    "velocity_1h",
]


def _psi(baseline: list[float], live: list[float], bins: int = 10) -> float:
    """Population Stability Index between two samples."""
    if not baseline or not live:
        return 0.0
    low = min(min(baseline), min(live))
    high = max(max(baseline), max(live))
    if high <= low:
        return 0.0
    width = (high - low) / bins

    def histogram(values: list[float]) -> list[float]:
        counts = [0] * bins
        for value in values:
            idx = int((value - low) / width)
            idx = max(0, min(bins - 1, idx))
            counts[idx] += 1
        total = len(values) or 1
        return [c / total for c in counts]

    base_pct = histogram(baseline)
    live_pct = histogram(live)
    eps = 1e-6
    psi = 0.0
    for b, l in zip(base_pct, live_pct):
        b = max(b, eps)
        l = max(l, eps)
        psi += (l - b) * math.log(l / b)
    return round(psi, 6)


# Cache of the training-population baseline, keyed by dataset path + mtime.
_TRAIN_BASELINE_CACHE: dict[tuple[str, float], dict[str, list[float]]] = {}


def _training_drift_baseline(settings) -> dict[str, list[float]]:
    """Derive the drift features from the *training* dataset.

    PSI is only meaningful when the reference distribution is the population the
    models were trained on -- comparing a live window against an arbitrary slice
    of older live traffic conflates real drift with sampling noise. Here we
    rebuild the five monitored features from ``data/events.parquet`` (the exact
    data the models were fitted on) using the same derivation the live feed uses,
    so a "stable" verdict actually means the simulator resembles training.
    """
    repo_root = Path(settings.model_dir).resolve().parent
    path = repo_root / "data" / "events.parquet"
    if not path.is_file():
        return {}
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:  # noqa: BLE001 - stat race is not fatal
        return {}
    cached = _TRAIN_BASELINE_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        import numpy as np
        import pandas as pd

        columns = [
            "amount",
            "is_new_device",
            "remote_access_app",
            "ip_risk",
            "impossible_travel",
            "payer_txn_count_1h",
        ]
        frame = pd.read_parquet(path, columns=columns)
        frame = frame.sample(n=min(5000, len(frame)), random_state=7)
        amount = frame["amount"].astype(float).fillna(0.0).to_numpy()
        velocity = frame["payer_txn_count_1h"].astype(float).fillna(0.0).to_numpy()
        is_new = frame["is_new_device"].fillna(False).astype(bool).to_numpy()
        remote = frame["remote_access_app"].fillna(False).astype(bool).to_numpy()
        ip_risk = frame["ip_risk"].astype(float).fillna(0.0).to_numpy()
        impossible = frame["impossible_travel"].fillna(False).astype(bool).to_numpy()
        device = np.clip(0.15 + 0.60 * is_new + 0.25 * remote, 0.0, 1.0)
        location = np.clip(0.40 * ip_risk + 0.60 * impossible, 0.0, 1.0)
        behavior = np.clip(1.0 - np.clip(velocity / 10.0, 0.0, 1.0), 0.0, 1.0)
        baseline = {
            "amount": [float(v) for v in amount],
            "device_risk_score": [float(v) for v in device],
            "location_risk_score": [float(v) for v in location],
            "user_behavior_score": [float(v) for v in behavior],
            "velocity_1h": [float(v) for v in velocity],
        }
    except Exception:  # noqa: BLE001 - drift is best-effort only
        logger.warning("Could not derive training drift baseline from %s", path)
        return {}
    _TRAIN_BASELINE_CACHE.clear()
    _TRAIN_BASELINE_CACHE[key] = baseline
    return baseline


def compute_drift(db: Session, settings) -> dict:
    """PSI drift between the training population and the live window."""
    window_hours = max(1, int(settings.drift_window_hours))
    live_start = utcnow() - timedelta(hours=window_hours)
    configured = baseline_values(settings)
    training = _training_drift_baseline(settings)

    live_rows = db.execute(
        select(
            Transaction.amount,
            Transaction.device_risk_score,
            Transaction.location_risk_score,
            Transaction.user_behavior_score,
            Transaction.velocity_1h,
        ).where(Transaction.ts >= live_start)
    ).all()
    live_cols: dict[str, list[float]] = {f: [] for f in _DRIFT_FEATURES}
    for row in live_rows:
        mapping = dict(zip(_DRIFT_FEATURES, row))
        for feature in _DRIFT_FEATURES:
            live_cols[feature].append(float(mapping[feature] or 0.0))

    # Computed baseline: transactions older than the live window (up to 5000).
    baseline_rows = db.execute(
        select(
            Transaction.amount,
            Transaction.device_risk_score,
            Transaction.location_risk_score,
            Transaction.user_behavior_score,
            Transaction.velocity_1h,
        )
        .where(Transaction.ts < live_start)
        .order_by(Transaction.ts.desc())
        .limit(5000)
    ).all()
    computed: dict[str, list[float]] = {f: [] for f in _DRIFT_FEATURES}
    for row in baseline_rows:
        mapping = dict(zip(_DRIFT_FEATURES, row))
        for feature in _DRIFT_FEATURES:
            computed[feature].append(float(mapping[feature] or 0.0))

    features: list[dict] = []
    max_psi = 0.0
    for feature in _DRIFT_FEATURES:
        live_vals = live_cols[feature]
        # Prefer the training population, then any configured baselines, then a
        # fallback slice of older traffic.
        base_vals = training.get(feature) or configured.get(feature) or computed[feature]
        if not base_vals:
            base_vals = live_vals  # nothing to compare against
        psi = _psi(base_vals, live_vals)
        max_psi = max(max_psi, psi)
        train_mean = round(sum(base_vals) / len(base_vals), 6) if base_vals else 0.0
        live_mean = round(sum(live_vals) / len(live_vals), 6) if live_vals else 0.0
        features.append(
            {
                "feature": feature,
                "train_mean": train_mean,
                "live_mean": live_mean,
                "psi": psi,
            }
        )

    if max_psi < 0.1:
        status = "stable"
    elif max_psi < 0.25:
        status = "watch"
    else:
        status = "drift"
    return {
        "status": status,
        "psi": round(max_psi, 6),
        "window_hours": window_hours,
        "features": features,
    }


@router.get("/metrics/realtime", response_model=RealtimeOut)
def metrics_realtime(request: Request, db: Session = Depends(get_db)) -> dict:
    """Live payments/sec, fraud rate, blocked value, false alarms and p95 latency."""
    return compute_realtime(db, request.app.state.settings)


@router.get("/metrics/geo", response_model=list[GeoStat])
def metrics_geo(
    minutes: int = Query(default=1440, ge=1, le=20160),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Per-state transaction and fraud counts."""
    return compute_geo(db, minutes)


@router.get("/metrics/hourly", response_model=list[HourStat])
def metrics_hourly(
    hours: int = Query(default=24, ge=1, le=336),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Hour-of-day volume / fraud histogram."""
    return compute_hourly(db, hours)


@router.get("/metrics/top-payees", response_model=list[TopPayee])
def metrics_top_payees(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Top payees across UPI ids and merchants."""
    return compute_top_payees(db, limit)


@router.get("/metrics/drift", response_model=DriftOut)
def metrics_drift(request: Request, db: Session = Depends(get_db)) -> dict:
    """Feature drift (PSI) between baseline and live window."""
    return compute_drift(db, request.app.state.settings)
