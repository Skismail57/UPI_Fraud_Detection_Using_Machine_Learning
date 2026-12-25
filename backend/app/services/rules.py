"""DB-backed rules engine.

Rules are stored in the ``rules`` table, seeded once on first startup (only
when the table is empty), and evaluated on every transaction. A triggered rule
appends a human-readable reason and can force a minimum decision level based on
its severity.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..decision import APPROVE, BLOCK, HOLD, STEP_UP, rank
from ..models import Alert, Rule, Transaction

logger = logging.getLogger(__name__)

# severity -> minimum decision the rule forces
SEVERITY_MIN_DECISION: dict[str, str] = {
    "low": APPROVE,
    "medium": STEP_UP,
    "high": HOLD,
    "critical": BLOCK,
}

# Default rule set seeded when the rules table is empty.
DEFAULT_RULES: list[dict] = [
    {
        "name": "High value transaction",
        "description": "Amount at or above \u20b950,000 is treated as high value.",
        "type": "amount_threshold",
        "threshold": 50000.0,
        "severity": "high",
    },
    {
        "name": "Velocity burst",
        "description": "More than 8 transactions in the last hour for the same user.",
        "type": "velocity_threshold",
        "threshold": 8.0,
        "severity": "medium",
    },
    {
        "name": "Suspicious device",
        "description": "Device risk score at or above 0.75.",
        "type": "device_risk_threshold",
        "threshold": 0.75,
        "severity": "high",
    },
    {
        "name": "Geo mismatch",
        "description": "Location risk at or above 0.85 (likely foreign geolocation).",
        "type": "geo_mismatch",
        "threshold": 0.85,
        "severity": "critical",
    },
    {
        "name": "Night-time high value",
        "description": "Night-time transaction (22:00-06:00 IST) at or above \u20b925,000.",
        "type": "night_high_value",
        "threshold": 25000.0,
        "severity": "medium",
    },
]

# Rule types whose threshold is a bounded 0..1 risk score. Out-of-range values
# are rejected by the API so a rule can never be configured such that it can
# never fire (e.g. a location-risk threshold of 9.0 on a 0..1 scale).
RISK_RULE_TYPES: frozenset[str] = frozenset({"device_risk_threshold", "geo_mismatch"})
RISK_RULE_BOUNDS: tuple[float, float] = (0.0, 1.0)


def threshold_bounds(rule_type: str) -> tuple[float, float] | None:
    """Return the inclusive ``(low, high)`` bounds for a rule type, else ``None``."""
    if rule_type in RISK_RULE_TYPES:
        return RISK_RULE_BOUNDS
    return None


def validate_threshold(rule_type: str, threshold: float) -> None:
    """Raise :class:`ValueError` when a bounded-risk threshold is out of range."""
    bounds = threshold_bounds(rule_type)
    if bounds is None:
        return
    low, high = bounds
    if not (low <= threshold <= high):
        raise ValueError(
            f"threshold for '{rule_type}' must be between {low:g} and {high:g}; got {threshold:g}"
        )


def seed_default_rules(db: Session) -> None:
    """Seed the default rules and repair any out-of-range thresholds.

    Runs on every startup: it inserts missing defaults *and* clamps legacy
    bounded-risk thresholds (e.g. a persisted ``geo_mismatch`` threshold of 9.0)
    back inside their valid 0..1 range so the rule can actually fire.
    """
    existing = {rule.name: rule for rule in db.scalars(select(Rule)).all()}
    seeded = repaired = 0
    for spec in DEFAULT_RULES:
        rule = existing.get(spec["name"])
        if rule is None:
            db.add(
                Rule(
                    id=uuid.uuid4().hex,
                    name=spec["name"],
                    description=spec["description"],
                    type=spec["type"],
                    threshold=float(spec["threshold"]),
                    enabled=True,
                    severity=spec["severity"],
                )
            )
            seeded += 1
            continue
        bounds = threshold_bounds(rule.type)
        if bounds is not None:
            low, high = bounds
            if not (low <= float(rule.threshold) <= high):
                logger.warning(
                    "Repairing rule '%s' threshold %.4g -> %.4g (must be within 0..1)",
                    rule.name,
                    rule.threshold,
                    spec["threshold"],
                )
                rule.threshold = float(spec["threshold"])
                rule.description = spec["description"]
                repaired += 1
    db.commit()
    if seeded or repaired:
        logger.info("Rules synced (seeded=%d, repaired=%d)", seeded, repaired)


def get_enabled_rules(db: Session) -> list[Rule]:
    """Return all enabled rules."""
    return list(db.scalars(select(Rule).where(Rule.enabled.is_(True))).all())


def _rule_hits(rule: Rule, engineered: dict) -> tuple[bool, str]:
    """Return (triggered, detail) for a single rule."""
    threshold = float(rule.threshold)
    if rule.type == "amount_threshold":
        value = float(engineered.get("amount", 0.0))
        return value >= threshold, f"amount \u20b9{value:,.0f} \u2265 \u20b9{threshold:,.0f}"
    if rule.type == "velocity_threshold":
        value = float(engineered.get("velocity_1h", 0.0))
        return value >= threshold, f"velocity {value:.0f} \u2265 {threshold:.0f}/hour"
    if rule.type == "device_risk_threshold":
        value = float(engineered.get("device_risk_score", 0.0))
        return value >= threshold, f"device risk {value:.2f} \u2265 {threshold:.2f}"
    if rule.type == "geo_mismatch":
        value = float(engineered.get("location_risk_score", 0.0))
        hit = value >= threshold or float(engineered.get("is_foreign_geo", 0.0)) >= 1.0
        return hit, f"location risk {value:.2f} \u2265 {threshold:.2f}"
    if rule.type == "night_high_value":
        hit = (
            float(engineered.get("is_night", 0.0)) >= 1.0
            and float(engineered.get("amount", 0.0)) >= threshold
        )
        return hit, f"night-time amount \u20b9{float(engineered.get('amount', 0.0)):,.0f} \u2265 \u20b9{threshold:,.0f}"
    return False, ""


def evaluate_rules(
    rules: list[Rule], engineered: dict, data: dict
) -> tuple[list[str], str]:
    """Evaluate rules and return (reasons, forced_minimum_decision)."""
    reasons: list[str] = []
    forced = APPROVE
    for rule in rules:
        try:
            hit, detail = _rule_hits(rule, engineered)
        except Exception:  # noqa: BLE001 - a malformed rule must not break scoring
            logger.warning("Rule %s evaluation failed", rule.name)
            continue
        if not hit:
            continue
        reasons.append(f"Rule '{rule.name}' triggered ({detail})")
        candidate = SEVERITY_MIN_DECISION.get(rule.severity, APPROVE)
        if rank(candidate) > rank(forced):
            forced = candidate
    return reasons, forced


def _candidate_match(txn: Transaction, rule_type: str, threshold: float) -> bool:
    """Return True when a persisted transaction would trigger a candidate rule."""
    if rule_type in ("amount_threshold", "high_value"):
        return float(txn.amount) >= threshold
    if rule_type == "velocity_threshold":
        return float(txn.velocity_1h) >= threshold
    if rule_type == "device_risk_threshold":
        return float(txn.device_risk_score) >= threshold
    if rule_type == "geo_mismatch":
        return float(txn.location_risk_score) >= threshold
    if rule_type == "night_high_value":
        return (int(txn.hour) < 6 or int(txn.hour) >= 22) and float(txn.amount) >= threshold
    return False


def evaluate_candidate(
    db: Session, rule_type: str, threshold: float, limit: int = 2000
) -> dict:
    """Evaluate a candidate rule against recent transactions (real metrics)."""
    threshold = float(threshold)
    rows = list(
        db.scalars(select(Transaction).order_by(Transaction.ts.desc()).limit(limit)).all()
    )
    tp = fp = fn = tn = 0
    matched_rows: list[Transaction] = []
    for txn in rows:
        hit = _candidate_match(txn, rule_type, threshold)
        fraud = bool(txn.is_fraud)
        if hit:
            matched_rows.append(txn)
        if hit and fraud:
            tp += 1
        elif hit and not fraud:
            fp += 1
        elif not hit and fraud:
            fn += 1
        else:
            tn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    sample_source = matched_rows[:20] if matched_rows else rows[:20]
    sample = [
        {
            "id": txn.id,
            "amount": float(txn.amount),
            "risk_score": float(txn.risk_score),
            "decision": txn.decision,
            "is_fraud": bool(txn.is_fraud),
        }
        for txn in sample_source
    ]

    return {
        "matched": tp + fp,
        "total": len(rows),
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "fpr": round(fpr, 6),
        "sample": sample,
    }


def alert_severity(decision: str, risk_score: float) -> str | None:
    """Map a decision to an *analyst* alert severity (None means no alert).

    Only decisions that need a fraud-desk human -- a cooling-off hold or a hard
    block -- raise an alert. ``STEP_UP`` is a customer-side challenge, so it must
    not flood the alert queue (which is why the queue stays proportionate to the
    fraud rate).
    """
    if decision == BLOCK:
        return "critical" if risk_score >= 0.9 else "high"
    if decision == HOLD:
        return "high"
    return None


def build_alert_for_transaction(transaction: Transaction) -> Alert | None:
    """Create an :class:`Alert` for a flagged transaction, or ``None``."""
    severity = alert_severity(transaction.decision, transaction.risk_score)
    if severity is None:
        return None
    title = f"{transaction.decision} \u2013 risk {transaction.risk_score:.2f}"
    message = (
        f"Transaction {transaction.id} for \u20b9{transaction.amount:,.0f}"
        f" with {transaction.merchant or 'unknown merchant'} was flagged "
        f"({transaction.decision})."
    )
    return Alert(
        id=uuid.uuid4().hex,
        severity=severity,
        title=title,
        message=message,
        transaction_id=transaction.id,
        acknowledged=False,
    )
