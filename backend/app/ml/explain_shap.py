"""SHAP-based, per-payment explanations for the LightGBM risk model.

The blueprint requires *the top reasons behind every flagged payment*. A rules
list alone is not enough -- we want to know which features moved *this* payment's
score, as computed by the model itself. ``shap.TreeExplainer`` gives exact,
additive per-feature attributions for the gradient-boosted tree model, which we
turn into two things:

* a **waterfall** (signed contributions, largest absolute impact first) for the
  console, and
* **plain-language reasons** for the strongest risk-increasing features.

The explainer is constructed lazily and defensively: if ``shap`` is unavailable
or the artifact cannot be explained, callers fall back to the deterministic
rule-based reasons so scoring never breaks.
"""

from __future__ import annotations

import logging
import math
import warnings
from typing import Any, Callable

import numpy as np

from .features import FEATURE_NAMES

logger = logging.getLogger(__name__)

# shap >=0.45 raises this on every LightGBM ``shap_values`` call. It is purely
# informational and would otherwise log once per scored payment, so we silence
# it process-wide. Scoring behaviour is unchanged.
warnings.filterwarnings(
    "ignore",
    message="LightGBM binary classifier with TreeExplainer",
    category=UserWarning,
)


def _finite(value: Any) -> float:
    """Coerce a feature value / attribution to a finite float (missing -> 0.0).

    The canonical feature vector encodes missing values as ``NaN``. Those are
    the model's business, but they must never leak into the API response: the
    contribution schema (and the console) expect a real number.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


# Each entry formats a feature value into a human-readable phrase. Only
# risk-increasing features are surfaced as reasons, so the phrasing is written
# to read as an explanation, not a neutral description.
#
# ``is_night`` is intentionally absent: the model's copy of that flag is derived
# from the UTC timestamp (as trained) whereas the fraud desk operates in IST, so
# speaking it would contradict the clock. The night signal is surfaced by the
# IST-aware "Night-time high value" rule instead.
_TEMPLATES: dict[str, Callable[[float], str]] = {
    "amount": lambda v: f"high-value transaction (\u20b9{v:,.0f})",
    "is_high_value": lambda v: "high-value transaction",
    "is_round_number": lambda v: "unusually round amount",
    "amount_vs_payer_avg": lambda v: f"amount {v:.1f}x the payer's usual ticket",
    "payer_txn_count_1m": lambda v: f"{v:.0f} payments in the last minute",
    "payer_txn_count_1h": lambda v: f"{v:.0f} payments in the last hour",
    "payer_txn_count_24h": lambda v: f"{v:.0f} payments in the last 24 hours",
    "payer_value_24h": lambda v: f"\u20b9{v:,.0f} sent in the last 24 hours",
    "payer_seconds_since_last": lambda v: f"only {v:.0f}s since the previous payment",
    "payer_is_first_payee": lambda v: "first payment to this payee",
    "payer_unusual_hour": lambda v: "transaction at an unusual hour for this payer",
    "payer_known_devices": lambda v: f"only {v:.0f} known device(s) for this payer",
    "payee_account_age_days": lambda v: f"payee account is only {v:.0f} days old",
    "payee_unique_payers_24h": lambda v: f"{v:.0f} distinct payers in the last 24h",
    "payee_prior_complaints": lambda v: f"payee has {v:.0f} prior complaint(s)",
    "payee_name_mismatch": lambda v: "payee name does not match the registered account",
    "is_new_device": lambda v: "new / unrecognised device",
    "sim_change_days": lambda v: f"SIM changed {v:.0f} day(s) ago",
    "sim_change_recent": lambda v: "recent SIM change",
    "pin_reset_days": lambda v: f"UPI PIN reset {v:.0f} day(s) ago",
    "pin_reset_recent": lambda v: "recent UPI PIN reset",
    "failed_pin_attempts": lambda v: f"{v:.0f} failed PIN attempt(s)",
    "remote_access_app": lambda v: "remote-access app active during payment",
    "active_call": lambda v: "long active call during payment",
    "active_call_minutes": lambda v: f"long active call ({v:.0f} min)",
    "distance_from_last_km": lambda v: f"{v:.0f} km from the previous payment",
    "impossible_travel": lambda v: "impossible travel between consecutive payments",
    "is_new_city": lambda v: "payment from a new city",
    "ip_risk": lambda v: f"elevated IP risk ({v:.2f})",
    "payee_fan_in_24h": lambda v: f"{v:.0f} senders paid this account in 24h",
    "payee_fan_out_24h": lambda v: f"{v:.0f} rapid outflows from this account",
    "payee_dwell_time_s": lambda v: f"money leaves the account in {v:.0f}s",
    "payee_links_to_fraud": lambda v: f"linked to {v:.0f} known-fraud account(s)",
    "payee_inflow_outflow_ratio": lambda v: "near-balanced in/out money flow",
}

# Features whose presence as a positive driver is meaningful even at value 1.0
# (boolean flags) -- we do not want "<feature> = 1.0".
_BOOLEAN_LIKE = {
    "is_high_value", "is_round_number", "payer_is_first_payee",
    "payer_unusual_hour", "payee_name_mismatch", "is_new_device",
    "sim_change_recent", "pin_reset_recent", "remote_access_app", "active_call",
    "impossible_travel", "is_new_city",
}


class ShapExplainer:
    """Lazy wrapper around ``shap.TreeExplainer`` for the LightGBM model."""

    def __init__(self, model: Any) -> None:
        self.model = model
        self._explainer: Any = None
        self._failed = False

    def _ensure(self) -> bool:
        if self._explainer is not None:
            return True
        if self._failed:
            return False
        try:
            import shap

            self._explainer = shap.TreeExplainer(self.model)
            return True
        except Exception as exc:  # noqa: BLE001 - explanations must never break scoring
            logger.warning("SHAP explainer unavailable: %s", exc)
            self._failed = True
            return False

    def shap_values(self, features: dict[str, float]) -> np.ndarray | None:
        """Return per-feature SHAP values (log-odds) for a single payment."""
        if not self._ensure():
            return None
        vector = np.array(
            [features.get(name, float("nan")) for name in FEATURE_NAMES], dtype=float
        )
        try:
            values = self._explainer.shap_values(vector.reshape(1, -1), check_additivity=False)
        except Exception as exc:  # noqa: BLE001
            logger.warning("SHAP computation failed: %s", exc)
            return None
        # Normalise the many shapes SHAP returns across versions.
        if isinstance(values, list):
            values = values[-1] if len(values) > 1 else values[0]
        arr = np.asarray(values)
        if arr.ndim == 3:  # (n_samples, n_features, n_classes)
            arr = arr[..., -1]
        if arr.ndim == 2:
            arr = arr[0]
        return arr.reshape(-1)

    def explain(
        self, features: dict[str, float], contrib_top: int = 12, reason_top: int = 5
    ) -> tuple[list[dict], list[str]]:
        """Compute SHAP **once** and derive both contributions and reasons.

        ``contributions`` and ``reasons`` each call ``shap_values`` on their own,
        so scoring a payment used to run ``TreeExplainer`` twice. The live feed
        scores a payment every couple of seconds, so this halves the SHAP cost
        per payment without changing any output.
        """
        values = self.shap_values(features)
        if values is None or len(values) != len(FEATURE_NAMES):
            return [], []
        return (
            self._contributions_from(values, features, contrib_top),
            self._reasons_from(values, features, reason_top),
        )

    def _contributions_from(
        self, values: np.ndarray, features: dict[str, float], top: int
    ) -> list[dict]:
        pairs = [
            {
                "feature": name,
                "value": _finite(features.get(name)),
                "contribution": _finite(val),
            }
            for name, val in zip(FEATURE_NAMES, values)
        ]
        pairs.sort(key=lambda item: abs(item["contribution"]), reverse=True)
        return [
            {
                "feature": item["feature"],
                "value": round(item["value"], 4),
                "contribution": round(item["contribution"], 5),
            }
            for item in pairs[:top]
        ]

    def _reasons_from(
        self, values: np.ndarray, features: dict[str, float], top: int
    ) -> list[str]:
        ranked = sorted(
            zip(FEATURE_NAMES, values), key=lambda kv: kv[1], reverse=True
        )
        reasons: list[str] = []
        for name, value in ranked:
            if value <= 0 or name not in _TEMPLATES:
                continue
            raw = features.get(name, float("nan"))
            if name in _BOOLEAN_LIKE:
                phrase = _TEMPLATES[name](1.0)
            else:
                if raw is None or not math.isfinite(raw):
                    continue
                phrase = _TEMPLATES[name](raw)
            if phrase not in reasons:
                reasons.append(phrase)
            if len(reasons) >= top:
                break
        return reasons

    def contributions(self, features: dict[str, float], top: int = 12) -> list[dict]:
        """Signed per-feature contributions, largest absolute impact first."""
        values = self.shap_values(features)
        if values is None or len(values) != len(FEATURE_NAMES):
            return []
        return self._contributions_from(values, features, top)

    def reasons(self, features: dict[str, float], top: int = 5) -> list[str]:
        """Plain-language reasons for the strongest risk-increasing features."""
        values = self.shap_values(features)
        if values is None or len(values) != len(FEATURE_NAMES):
            return []
        return self._reasons_from(values, features, top)
