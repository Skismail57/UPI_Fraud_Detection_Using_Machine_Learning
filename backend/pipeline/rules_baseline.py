"""Transparent rules baseline.

A hand-written scorer using the blueprint's strongest signals. It exists so we
can quantify how much the ML models actually add over plain rules -- the first
model in the blueprint's build order.

The rules are deliberately composed so that no *single* weak signal flags a
payment: a payment has to accumulate evidence. Two of the blueprint's signals are
only meaningful for person-to-person payees (a busy merchant legitimately has a
high fan-in, so graph rules ignore merchants).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.features import build_features

FLAG_THRESHOLD = 0.6


def score_record(feats: dict) -> float:
    """Deterministic risk score in 0..1 from a feature dictionary."""
    score = 0.0
    amount = feats.get("amount", 0.0) or 0.0
    first_payee = float(feats.get("payer_is_first_payee") or 0.0) >= 1.0
    is_merchant = float(feats.get("payee_is_merchant") or 0.0) >= 1.0

    # --- account takeover: SIM swap / device takeover + large transfer
    if feats.get("sim_change_recent"):
        score += 0.30
        if amount >= 10_000:
            score += 0.20
    if feats.get("pin_reset_recent"):
        score += 0.20

    # --- impersonation ("digital arrest"): long call + large first-time payment
    if feats.get("active_call") and amount >= 20_000:
        score += 0.35
    if first_payee and amount >= 10_000:
        score += 0.25

    # --- geo anomaly
    if feats.get("impossible_travel"):
        score += 0.30

    # --- known-bad relationships
    if feats.get("payee_links_to_fraud", 0) >= 1:
        score += 0.50

    # --- mule pattern (person-to-person only)
    if not is_merchant and feats.get("payee_fan_in_24h", 0) >= 8:
        score += 0.20
        if feats.get("payee_inflow_outflow_ratio", 0) is not None and (
            feats.get("payee_inflow_outflow_ratio") or 0.0
        ) >= 0.8:
            score += 0.20

    # --- fake QR: young non-merchant payee / name mismatch
    if not is_merchant and (feats.get("payee_account_age_days", 999) or 999) < 30:
        score += 0.15
    if feats.get("payee_name_mismatch"):
        score += 0.20

    # --- device novelty combined with a fresh payee
    if feats.get("is_new_device") and first_payee:
        score += 0.20

    # --- velocity
    if feats.get("payer_txn_count_1h", 0) >= 4:
        score += 0.20

    return float(min(1.0, score))


def predict(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Return (scores, flagged) for a DataFrame of event rows."""
    scores = np.array([score_record(build_features(rec)) for rec in df.to_dict("records")])
    return scores, (scores >= FLAG_THRESHOLD).astype(int)
