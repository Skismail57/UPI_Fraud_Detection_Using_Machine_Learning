"""Canonical feature engineering -- the single source of truth.

The *same* function builds features during training and at serve time, which is
what prevents train/serve skew. Given a payment record it returns a fixed-order,
flat numeric vector; missing values are encoded as ``NaN`` so gradient-boosted
trees can handle them natively (and so imputation for linear models stays a
training-only concern).

Feature groups follow the blueprint:

* **Transaction** -- amount, log amount, hour, day, weekend, round-number, channel
* **Payer behaviour** -- amount vs the payer's prior average, counts/value in the
  last 1 min / 1 hr / 24 hr, unusual hour, seconds since the last payment
* **Payee** -- account age, first time paid by this payer, unique payers in 24 h,
  prior complaints, name mismatch
* **Device & session** -- new device, recent SIM change, recent PIN reset, failed
  PIN attempts, remote-access app, active call
* **Location** -- distance from the last payment, impossible travel, new city, IP risk
* **Network (graph)** -- fan-in/fan-out, dwell time, links to confirmed-fraud accounts
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Mapping

import numpy as np

CHANNELS: tuple[str, ...] = ("QR", "UPI_ID", "INTENT", "COLLECT")

# Fixed feature order. Never reorder without retraining -- the order is baked
# into the saved model artifacts.
FEATURE_NAMES: tuple[str, ...] = (
    # transaction
    "amount",
    "log_amount",
    "hour",
    "day_of_week",
    "is_weekend",
    "is_night",
    "is_round_number",
    "is_high_value",
    # channel (one-hot)
    "channel_QR",
    "channel_UPI_ID",
    "channel_INTENT",
    "channel_COLLECT",
    # payer behaviour
    "amount_vs_payer_avg",
    "payer_txn_count_1m",
    "payer_txn_count_1h",
    "payer_txn_count_24h",
    "payer_value_1h",
    "payer_value_24h",
    "payer_has_history",
    "payer_seconds_since_last",
    "payer_known_devices",
    "payer_unique_payees",
    "payer_is_first_payee",
    "payer_unusual_hour",
    # payee
    "payee_is_merchant",
    "payee_account_age_days",
    "payee_unique_payers_24h",
    "payee_prior_complaints",
    "payee_name_mismatch",
    # device & session
    "is_new_device",
    "sim_change_days",
    "sim_change_recent",
    "pin_reset_days",
    "pin_reset_recent",
    "failed_pin_attempts",
    "remote_access_app",
    "active_call",
    "active_call_minutes",
    # location
    "distance_from_last_km",
    "impossible_travel",
    "is_new_city",
    "ip_risk",
    # network / graph
    "payee_fan_in_24h",
    "payee_fan_out_24h",
    "payee_dwell_time_s",
    "payee_links_to_fraud",
    "payee_inflow_outflow_ratio",
)

_ZERO_IF_MISSING = {
    "payer_txn_count_1m", "payer_txn_count_1h", "payer_txn_count_24h",
    "payer_value_1h", "payer_value_24h", "payer_known_devices",
    "payer_unique_payees", "payee_unique_payers_24h", "payee_prior_complaints",
    "payee_fan_in_24h", "payee_fan_out_24h", "payee_links_to_fraud",
    "failed_pin_attempts", "active_call_minutes", "distance_from_last_km",
}


def _num(value: Any) -> float:
    """Coerce to float, mapping None/blank to NaN."""
    if value is None or value == "":
        return float("nan")
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _bool(value: Any) -> float:
    """Coerce a truthy value to 0/1 (None -> 0)."""
    return 1.0 if bool(value) else 0.0


def _hour_of(rec: Mapping[str, Any]) -> int:
    ts = rec.get("ts")
    if isinstance(ts, datetime):
        return ts.hour
    if "hour" in rec and rec["hour"] is not None:
        try:
            return int(rec["hour"])
        except (TypeError, ValueError):
            return 12
    return 12


def _dow_of(rec: Mapping[str, Any]) -> int:
    ts = rec.get("ts")
    if isinstance(ts, datetime):
        return ts.weekday()
    try:
        return int(rec.get("day_of_week") or 0)
    except (TypeError, ValueError):
        return 0


def _is_round(amount: float) -> bool:
    if not math.isfinite(amount) or amount <= 0:
        return False
    return amount % 100.0 == 0.0 or amount % 500.0 == 0.0


def build_features(rec: Mapping[str, Any]) -> dict[str, float]:
    """Build the flat feature dictionary for one payment record.

    ``rec`` may be a raw simulator row, a stored transaction, or a live scoring
    payload -- anything carrying the documented keys. Missing keys degrade to
    NaN/0 rather than raising, so serving never fails on a sparse payload.
    """
    amount = _num(rec.get("amount"))
    amount = amount if math.isfinite(amount) else 0.0
    log_amount = math.log1p(max(amount, 0.0))

    hour = _hour_of(rec)
    dow = _dow_of(rec)
    channel = str(rec.get("channel") or "UPI_ID").upper()

    avg_prior = _num(rec.get("payer_avg_amount_prior"))
    amount_vs_avg = _num(rec.get("payer_amount_vs_avg"))
    if not math.isfinite(amount_vs_avg):
        amount_vs_avg = (amount / avg_prior) if math.isfinite(avg_prior) and avg_prior > 0 else float("nan")

    sim_days = _num(rec.get("sim_change_days"))
    pin_days = _num(rec.get("pin_reset_days"))

    dv = _num(rec.get("payee_dwell_time_s"))
    fan_in = _num(rec.get("payee_fan_in_24h"))
    fan_out = _num(rec.get("payee_fan_out_24h"))
    ratio = (fan_out / fan_in) if math.isfinite(fan_in) and fan_in > 0 else float("nan")

    feats = {
        "amount": amount,
        "log_amount": log_amount,
        "hour": float(hour),
        "day_of_week": float(dow),
        "is_weekend": 1.0 if dow >= 5 else 0.0,
        "is_night": 1.0 if (hour < 6 or hour >= 22) else 0.0,
        "is_round_number": 1.0 if _is_round(amount) else 0.0,
        "is_high_value": 1.0 if amount >= 20_000 else 0.0,
        "channel_QR": 1.0 if channel == "QR" else 0.0,
        "channel_UPI_ID": 1.0 if channel == "UPI_ID" else 0.0,
        "channel_INTENT": 1.0 if channel == "INTENT" else 0.0,
        "channel_COLLECT": 1.0 if channel == "COLLECT" else 0.0,
        "amount_vs_payer_avg": amount_vs_avg,
        "payer_txn_count_1m": _num(rec.get("payer_txn_count_1m")),
        "payer_txn_count_1h": _num(rec.get("payer_txn_count_1h")),
        "payer_txn_count_24h": _num(rec.get("payer_txn_count_24h")),
        "payer_value_1h": _num(rec.get("payer_value_1h")),
        "payer_value_24h": _num(rec.get("payer_value_24h")),
        "payer_has_history": _bool(rec.get("payer_has_history")),
        "payer_seconds_since_last": _num(rec.get("payer_seconds_since_last")),
        "payer_known_devices": _num(rec.get("payer_known_devices")),
        "payer_unique_payees": _num(rec.get("payer_unique_payees")),
        "payer_is_first_payee": _bool(rec.get("payer_is_first_payee")),
        "payer_unusual_hour": _bool(rec.get("payer_unusual_hour")),
        "payee_is_merchant": 1.0 if str(rec.get("payee_type") or "").lower() == "merchant" else 0.0,
        "payee_account_age_days": _num(rec.get("payee_account_age_days")),
        "payee_unique_payers_24h": _num(rec.get("payee_unique_payers_24h")),
        "payee_prior_complaints": _num(rec.get("payee_prior_complaints")),
        "payee_name_mismatch": _bool(rec.get("payee_name_mismatch")),
        "is_new_device": _bool(rec.get("is_new_device")),
        "sim_change_days": sim_days,
        "sim_change_recent": 1.0 if math.isfinite(sim_days) and sim_days <= 3 else 0.0,
        "pin_reset_days": pin_days,
        "pin_reset_recent": 1.0 if math.isfinite(pin_days) and pin_days <= 2 else 0.0,
        "failed_pin_attempts": _num(rec.get("failed_pin_attempts")),
        "remote_access_app": _bool(rec.get("remote_access_app")),
        "active_call": _bool(rec.get("active_call")),
        "active_call_minutes": round(_num(rec.get("active_call_seconds")) / 60.0, 2)
        if math.isfinite(_num(rec.get("active_call_seconds")))
        else 0.0,
        "distance_from_last_km": _num(rec.get("distance_from_last_km")),
        "impossible_travel": _bool(rec.get("impossible_travel")),
        "is_new_city": _bool(rec.get("is_new_city")),
        "ip_risk": _num(rec.get("ip_risk")),
        "payee_fan_in_24h": fan_in,
        "payee_fan_out_24h": fan_out,
        "payee_dwell_time_s": dv,
        "payee_links_to_fraud": _num(rec.get("payee_links_to_fraud")),
        "payee_inflow_outflow_ratio": ratio,
    }

    # Fill documented "count-like" features with 0 when absent, leaving true
    # unknown gates as NaN so the model can tell "none" from "not yet known".
    for key in _ZERO_IF_MISSING:
        if not math.isfinite(feats[key]):
            feats[key] = 0.0

    return feats


def to_vector(features: Mapping[str, float]) -> np.ndarray:
    """Return the feature dict as a 1-D vector in the canonical order."""
    return np.array([features.get(name, float("nan")) for name in FEATURE_NAMES], dtype=float)


def records_to_matrix(records) -> np.ndarray:
    """Build an (n_samples, n_features) matrix for an iterable of records."""
    rows = [to_vector(build_features(rec)) for rec in records]
    if not rows:
        return np.empty((0, len(FEATURE_NAMES)), dtype=float)
    return np.vstack(rows)


def feature_names() -> list[str]:
    """Return the canonical feature order as a list."""
    return list(FEATURE_NAMES)
