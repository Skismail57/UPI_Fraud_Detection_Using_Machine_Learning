"""Explainability helpers: signed per-feature contributions and reasons.

The contributions are computed from the same deterministic feature weights used
by the heuristic fallback scorer, giving the UI a SHAP-style waterfall with an
explicit neutral baseline (0.5). Positive contributions push risk up, negative
contributions push it down.
"""

from __future__ import annotations

from .loader import ModelEntry

# --------------------------------------------------------------------------- #
# Feature weights (deterministic, transparent). They sum to 1.0 so the weighted
# heuristic score is naturally bounded to [0, 1].
# --------------------------------------------------------------------------- #
WEIGHTS: dict[str, float] = {
    "device_risk_score": 0.17,
    "amount_norm": 0.16,
    "location_risk_score": 0.13,
    "behavior_risk": 0.11,
    "velocity_risk": 0.11,
    "merchant_risk": 0.08,
    "is_high_value": 0.06,
    "amount_zscore_risk": 0.06,
    "is_new_device": 0.05,
    "is_night": 0.04,
    "is_foreign_geo": 0.03,
}

# Stable order used for the waterfall chart.
CONTRIBUTION_ORDER: list[str] = [
    "amount_norm",
    "is_high_value",
    "amount_zscore_risk",
    "device_risk_score",
    "location_risk_score",
    "is_new_device",
    "is_foreign_geo",
    "behavior_risk",
    "velocity_risk",
    "merchant_risk",
    "is_night",
]

# Neutral baseline for every normalized feature in [0, 1].
BASELINE = 0.5

# Merchant category -> intrinsic risk (0..1) used by the heuristic.
MERCHANT_RISK: dict[str, float] = {
    "grocery": 0.05,
    "restaurant": 0.08,
    "food": 0.08,
    "fuel": 0.10,
    "utilities": 0.10,
    "retail": 0.12,
    "travel": 0.30,
    "electronics": 0.35,
    "gaming": 0.45,
    "crypto": 0.70,
    "gambling": 0.80,
    "unknown": 0.30,
}

# Stable ordinal (0..9) mapping for the model feature vector.
MERCHANT_ORDINAL: dict[str, int] = {
    "grocery": 0,
    "restaurant": 1,
    "food": 1,
    "fuel": 2,
    "retail": 3,
    "utilities": 4,
    "travel": 5,
    "electronics": 6,
    "gaming": 7,
    "crypto": 8,
    "gambling": 9,
}


def merchant_risk(category: str | None) -> float:
    """Return intrinsic risk for a merchant category."""
    key = (category or "unknown").strip().lower()
    return MERCHANT_RISK.get(key, MERCHANT_RISK["unknown"])


def merchant_ordinal(category: str | None) -> int:
    """Return a deterministic ordinal (0..9) for a merchant category."""
    key = (category or "unknown").strip().lower()
    if key in MERCHANT_ORDINAL:
        return MERCHANT_ORDINAL[key]
    # Deterministic fallback so unseen categories still map stably.
    return sum(ord(ch) for ch in key) % 10


def heuristic_score(engineered: dict) -> float:
    """Deterministic weighted heuristic over engineered features -> [0, 1]."""
    score = sum(weight * float(engineered[key]) for key, weight in WEIGHTS.items())
    return max(0.0, min(1.0, score))


def build_contributions(engineered: dict) -> list[dict]:
    """Signed contribution per feature relative to the neutral baseline."""
    contributions: list[dict] = []
    for feature in CONTRIBUTION_ORDER:
        value = float(engineered.get(feature, 0.0))
        contributions.append(
            {
                "feature": feature,
                "value": round(value, 6),
                "contribution": round(WEIGHTS.get(feature, 0.0) * (value - BASELINE), 6),
            }
        )
    # Display largest absolute impact first for the waterfall chart.
    contributions.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return contributions


def model_feature_weights(entry: ModelEntry, feature_names: list[str]) -> dict[str, float] | None:
    """Derive normalized weights from a model's ``feature_importances_``."""
    obj = entry.obj
    importances = getattr(obj, "feature_importances_", None)
    if importances is None:
        return None
    try:
        importances = [float(v) for v in importances]
    except (TypeError, ValueError):
        return None
    if len(importances) != len(feature_names):
        return None
    total = sum(importances)
    if total <= 0:
        return None
    return {name: value / total for name, value in zip(feature_names, importances)}

