"""Deterministic, transparent scoring pipeline.

The pipeline always returns a valid result and never raises:

* Features are engineered with :func:`app.ml.features.build_features` -- the
  *exact same* code the trainer uses, so there is no train/serve skew.
* Every loaded model is asked for a probability; per-model failures are caught
  and that model simply drops out.
* The final risk score is a **combined** score over four components, weighted by
  ``settings.score_weights``:

    * ``supervised``  -- the weighted ensemble of the supervised classifiers
      (LightGBM main model + logistic-regression benchmark; ``settings.model_weights``).
    * ``anomaly``     -- the IsolationForest score mapped to 0..1.
    * ``graph``       -- relationship/fan-in/fan-out risk from the feature vector.
    * ``rules``       -- the rules-engine severity.

* Reasons combine rule hits with SHAP attributions from the LightGBM model, so
  every flagged payment carries the top drivers that moved *its* score.
* The graded decision is produced by :func:`app.decision.decide`.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime

import numpy as np

from ..decision import DECISIONS, most_severe
from ..decision import decide as decide_action
from ..timeutil import ist_hour
from .explain import (
    build_contributions as legacy_contributions,
    heuristic_score,
    merchant_ordinal,
    merchant_risk,
)
from .explain_shap import ShapExplainer
from .features import FEATURE_NAMES, build_features, to_vector
from .loader import ModelRegistry

logger = logging.getLogger(__name__)

_ANOMALY_MODEL = "isolation_forest"

# Legacy rules-engine decisions -> graded decisions (services/rules.py may emit
# either the old ALLOW/CHALLENGE/BLOCK strings or the new graded ones).
_LEGACY_DECISION_MAP: dict[str, str] = {
    "ALLOW": "APPROVE",
    "CHALLENGE": "STEP_UP",
    "BLOCK": "BLOCK",
}

# Rules decision -> numeric contribution to the combined score.
_RULES_SCORE: dict[str, float] = {
    "APPROVE": 0.0,
    "WARN": 0.30,
    "STEP_UP": 0.55,
    "HOLD": 0.72,
    "BLOCK": 0.90,
}

# One SHAP explainer per model object (created lazily, cached for the process).
_SHAP_CACHE: dict[int, ShapExplainer] = {}


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _finite(value, default: float = 0.0) -> float:
    """Coerce a possibly-missing / NaN value to a finite float."""
    if value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _normalize_decision(value: str | None) -> str:
    """Map any legacy or graded decision string onto a graded decision."""
    key = str(value or "APPROVE").upper()
    if key in DECISIONS:
        return key
    return _LEGACY_DECISION_MAP.get(key, "APPROVE")


def _ist_hour(data: dict) -> int:
    """Hour-of-day (0-23) in IST for the rules engine.

    The stored ``hour`` field is documented and populated in IST (the fraud
    desk's operating timezone) while ``ts`` is kept in UTC. Every ingest path
    sets ``hour`` in IST; if a caller omits it we convert the UTC timestamp so
    the night rule and the hour-of-day chart always agree with the IST clock.
    """
    raw = data.get("hour")
    if raw is not None:
        try:
            return int(raw) % 24
        except (TypeError, ValueError):
            pass
    ts = data.get("ts")
    if isinstance(ts, datetime):
        return ist_hour(ts)
    return 12


def engineer_features(data: dict) -> dict:
    """Legacy engineered features consumed by the rules engine and heuristic.

    Kept alongside the canonical model features so the configurable rules engine
    (which references fields like ``device_risk_score`` / ``velocity_1h``) keeps
    working unchanged.
    """
    amount = float(data.get("amount") or 0.0)
    hour = _ist_hour(data)
    device_risk = _clamp01(data.get("device_risk_score") or 0.0)
    location_risk = _clamp01(data.get("location_risk_score") or 0.0)
    behavior = _clamp01(
        data.get("user_behavior_score") if data.get("user_behavior_score") is not None else 0.5
    )
    velocity = max(0.0, float(data.get("velocity_1h") or 0.0))

    is_night = 1.0 if (hour < 6 or hour >= 22) else 0.0
    is_high_value = 1.0 if amount >= 20000.0 else 0.0
    is_new_device = 1.0 if device_risk >= 0.6 else 0.0
    is_foreign_geo = 1.0 if location_risk >= 0.65 else 0.0

    amount_zscore = (amount - 5000.0) / 8000.0
    amount_norm = min(1.0, math.log10(max(amount, 1.0)) / math.log10(200000.0))
    amount_zscore_risk = _clamp01(0.5 + amount_zscore / 6.0)

    return {
        "amount": amount,
        "amount_norm": amount_norm,
        "amount_zscore": amount_zscore,
        "amount_zscore_risk": amount_zscore_risk,
        "is_high_value": is_high_value,
        "hour": hour,
        "is_night": is_night,
        "device_risk_score": device_risk,
        "location_risk_score": location_risk,
        "user_behavior_score": behavior,
        "behavior_risk": 1.0 - behavior,
        "velocity_1h": velocity,
        "velocity_risk": min(1.0, velocity / 10.0),
        "is_new_device": is_new_device,
        "is_foreign_geo": is_foreign_geo,
        "merchant_risk": merchant_risk(data.get("merchant_category")),
        "merchant_category_ordinal": merchant_ordinal(data.get("merchant_category")),
    }


def _model_probability(entry, features: np.ndarray) -> float:
    """Return a 0..1 fraud probability from a single model, or raise."""
    model = entry.obj
    if hasattr(model, "predict_proba"):
        proba = np.asarray(model.predict_proba(features))
        if proba.ndim == 2 and proba.shape[1] >= 2:
            return _clamp01(float(proba[0][1]))
        return _clamp01(float(proba.reshape(-1)[-1]))
    if hasattr(model, "decision_function"):
        # IsolationForest: higher score == more normal -> invert via sigmoid.
        score = float(np.asarray(model.decision_function(features)).reshape(-1)[0])
        return _clamp01(1.0 / (1.0 + math.exp(2.0 * score)))
    raise TypeError(f"model {entry.name} exposes neither predict_proba nor decision_function")


def _explainer_for(entry) -> ShapExplainer:
    key = id(entry.obj)
    explainer = _SHAP_CACHE.get(key)
    if explainer is None:
        explainer = ShapExplainer(entry.obj)
        _SHAP_CACHE[key] = explainer
    return explainer


def _graph_risk(feats: dict) -> float:
    """Collapse the graph/feature-store signals into a 0..1 relationship risk.

    High fan-in (many distinct senders) is the classic mule-collector pattern and
    high fan-out is rapid dispersal; a first-time payee, a mismatched name or a
    freshly opened account add weight.
    """
    risk = 0.0
    risk += 0.35 * min(1.0, _finite(feats.get("payee_fan_in_24h")) / 8.0)
    risk += 0.25 * min(1.0, _finite(feats.get("payee_fan_out_24h")) / 5.0)
    risk += 0.20 * _finite(feats.get("payer_is_first_payee"))
    risk += 0.10 * _finite(feats.get("payee_name_mismatch"))
    risk += 0.10 * _finite(feats.get("payee_links_to_fraud"))
    ratio = feats.get("payee_inflow_outflow_ratio")
    if ratio is not None and math.isfinite(_finite(ratio, float("nan"))):
        if _finite(ratio) >= 0.8:
            risk += 0.10
    age = feats.get("payee_account_age_days")
    if age is not None and math.isfinite(_finite(age, float("nan"))) and _finite(age) < 2:
        risk += 0.10
    return _clamp01(risk)


def _fallback_reasons(feats: dict) -> list[str]:
    """Deterministic reasons from canonical features (used when SHAP is absent)."""
    reasons: list[str] = []
    first_payee = _finite(feats.get("payer_is_first_payee")) >= 1.0
    if _finite(feats.get("is_new_device")) >= 1.0 and first_payee:
        reasons.append("new device and first payment to this payee")
    else:
        if _finite(feats.get("is_new_device")) >= 1.0:
            reasons.append("new / unrecognised device used")
        if first_payee:
            reasons.append("first payment to this payee")

    ratio = feats.get("amount_vs_payer_avg")
    if ratio is not None and math.isfinite(_finite(ratio, float("nan"))) and _finite(ratio) >= 2.0:
        reasons.append(f"amount {_finite(ratio):.1f}x the payer's 30-day average")

    if _finite(feats.get("payer_txn_count_1h")) >= 3:
        reasons.append(f"{int(_finite(feats.get('payer_txn_count_1h')))} transfers in the last hour")
    if _finite(feats.get("sim_change_recent")) >= 1.0 or _finite(feats.get("pin_reset_recent")) >= 1.0:
        reasons.append("recent SIM change or UPI PIN reset")
    if _finite(feats.get("active_call")) >= 1.0:
        reasons.append("long active call during payment")
    if _finite(feats.get("impossible_travel")) >= 1.0:
        reasons.append("impossible travel between payments")
    if _finite(feats.get("payee_name_mismatch")) >= 1.0:
        reasons.append("payee name does not match the registered account")
    if _finite(feats.get("payee_fan_in_24h")) >= 5:
        reasons.append(
            f"{int(_finite(feats.get('payee_fan_in_24h')))} distinct senders paid this account in the last 24h"
        )
    if _finite(feats.get("payee_links_to_fraud")) >= 1:
        reasons.append("linked to a known-fraud account")
    return reasons


def analyze_transaction(
    registry: ModelRegistry,
    settings,
    rules: list,
    data: dict,
    indicators: list[dict] | None = None,
) -> dict:
    """Score a transaction and return a fully-populated analysis result."""
    started = time.perf_counter()

    # Legacy engineered features drive the configurable rules engine + heuristic.
    engineered = engineer_features(data)

    # Canonical features drive the models -- identical to training.
    feats = build_features(data)
    vector = to_vector(feats).reshape(1, -1)

    preprocessing = registry.preprocessing() or {}
    imputer = preprocessing.get("imputer")

    # --- supervised ensemble + anomaly detector
    model_scores: dict[str, float] = {}
    supervised_probs: dict[str, float] = {}
    anomaly_prob: float | None = None
    for entry in registry.scoring_models():
        matrix = vector
        try:
            if entry.name == _ANOMALY_MODEL and imputer is not None and not np.all(np.isfinite(vector)):
                matrix = np.asarray(imputer.transform(vector))
            prob = _model_probability(entry, matrix)
        except Exception as exc:  # noqa: BLE001 - model unavailable for this call
            logger.warning("Model %s unavailable for this call: %s", entry.name, exc)
            continue
        model_scores[entry.name] = round(prob, 6)
        if entry.name == _ANOMALY_MODEL:
            anomaly_prob = prob
        else:
            supervised_probs[entry.name] = prob

    weights = settings.model_weights
    if supervised_probs:
        total_weight = sum(weights.get(name, 1.0) for name in supervised_probs)
        if total_weight <= 0:
            total_weight = float(len(supervised_probs))
            weights = {name: 1.0 for name in supervised_probs}
        supervised = sum(
            weights.get(name, 1.0) * prob for name, prob in supervised_probs.items()
        ) / total_weight
    else:
        supervised = heuristic_score(engineered)

    anomaly = anomaly_prob if anomaly_prob is not None else supervised

    # --- graph risk from the canonical graph features
    graph = _graph_risk(feats)

    # --- rules-engine severity
    from ..services.rules import evaluate_rules  # local import avoids cycle

    rule_reasons, forced_raw = evaluate_rules(rules, engineered, data)
    forced = _normalize_decision(forced_raw)
    rules_score = _RULES_SCORE.get(forced, 0.0)
    if rule_reasons:
        rules_score = _clamp01(rules_score + 0.05 * max(0, len(rule_reasons) - 1))

    components = {
        "supervised": _clamp01(supervised),
        "anomaly": _clamp01(anomaly),
        "graph": _clamp01(graph),
        "rules": _clamp01(rules_score),
    }
    score_weights = settings.score_weights
    total_weight = sum(float(score_weights.get(name, 0.0)) for name in components.keys())
    if total_weight <= 0:
        total_weight = float(len(components))
        score_weights = {name: 1.0 for name in components}
    risk_score = sum(
        float(score_weights.get(name, 0.0)) * value for name, value in components.items()
    ) / total_weight
    risk_score = _clamp01(round(risk_score, 6))

    # --- threat intelligence: an active feed match raises the risk floor
    from ..services.threats import match_indicators  # local import avoids cycle

    threat_reasons, threat_floor = match_indicators(indicators or [], data)
    if threat_floor > 0:
        risk_score = _clamp01(max(risk_score, round(threat_floor, 6)))

    decision = decide_action(risk_score, settings)
    # Rules may raise the floor (e.g. a critical indicator) but never lower it.
    decision = most_severe(decision, forced)

    model_scores.update({name: round(value, 6) for name, value in components.items()})

    # --- explanations: rule hits first, then SHAP drivers of this payment
    reasons = list(threat_reasons) + list(rule_reasons)
    contributions: list[dict] = []
    lgbm_entry = registry.get("lightgbm")
    if lgbm_entry is not None and lgbm_entry.loaded:
        explainer = _explainer_for(lgbm_entry)
        contributions, shap_reasons = explainer.explain(feats, contrib_top=12, reason_top=5)
        for reason in shap_reasons:
            if reason not in reasons:
                reasons.append(reason)
    if not reasons:
        reasons = _fallback_reasons(feats)
    if not reasons:
        reasons = ["no elevated risk signals detected"]
    if not contributions:
        # Deterministic waterfall fallback (legacy weights) when SHAP is absent.
        contributions = legacy_contributions(engineered)

    latency_ms = round((time.perf_counter() - started) * 1000.0, 3)

    return {
        "risk_score": risk_score,
        "decision": decision,
        "confidence": _confidence(model_scores, risk_score),
        "is_fraud": _resolve_fraud_label(data, risk_score, settings),
        "reasons": reasons[:8],
        "model_scores": model_scores,
        "contributions": contributions,
        "features": {name: feats.get(name) for name in FEATURE_NAMES},
        "latency_ms": latency_ms,
    }


def _resolve_fraud_label(data: dict, risk_score: float, settings) -> bool:
    """Return the fraud label for a scored transaction.

    When the simulator supplies a ground-truth ``fraud_label`` we trust it, so the
    persisted ``is_fraud`` is *independent* of the model's own risk score (using
    ``risk_score`` here would be circular and would inflate every metric). Only
    for ad-hoc ingest without a label do we fall back to a hard-block proxy.
    """
    label = data.get("fraud_label")
    if label is not None and str(label).strip() not in {"", "None", "nan"}:
        try:
            return bool(int(float(label)))
        except (TypeError, ValueError):
            return False
    return risk_score >= settings.block_threshold


def _confidence(model_scores: dict[str, float], risk_score: float) -> float:
    probs = list(model_scores.values())
    if len(probs) >= 2:
        dispersion = float(np.std(probs))
        agreement = max(0.0, 1.0 - min(1.0, dispersion * 2.0))
    elif len(probs) == 1:
        agreement = 0.6
    else:
        agreement = 0.4  # heuristic only
    decisiveness = min(1.0, abs(risk_score - 0.5) * 2.0)
    return _clamp01(round(0.5 * agreement + 0.5 * decisiveness, 4))


# A representative payload used to warm the pipeline at startup. Values are
# deliberately mid-range so the throwaway pass touches every code path (models,
# anomaly imputer, rules engine and the SHAP explainer) without persisting.
_WARMUP_PAYLOAD: dict = {
    "amount": 4200.0,
    "hour": 13,
    "merchant": "GroceryMart",
    "merchant_category": "grocery",
    "location": "Mumbai",
    "device_id": "warmup-device",
    "channel": "UPI",
    "device_risk_score": 0.3,
    "location_risk_score": 0.2,
    "user_behavior_score": 0.6,
    "velocity_1h": 1.0,
}


def warmup(registry: ModelRegistry, settings) -> None:
    """Pre-build the SHAP explainer and warm the scoring pipeline once.

    Without this the *first* scored payment pays a one-off cost while
    ``shap.TreeExplainer`` is constructed (several seconds on a cold process),
    which made the live feed and the first API call feel sluggish. Running one
    throwaway scoring pass here moves that cost to startup. Failures are logged
    and swallowed -- warming is an optimisation, never a hard requirement.
    """
    try:
        analyze_transaction(registry, settings, [], dict(_WARMUP_PAYLOAD), [])
        logger.info("Scoring pipeline warmed (SHAP explainer ready)")
    except Exception:  # noqa: BLE001 - warmup must never block startup
        logger.exception("Scoring warmup failed (continuing without it)")
