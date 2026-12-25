"""Graded-response decision model — the single source of truth.

The blueprint specifies five possible outcomes for every scored payment:

    Approve, warn, step-up check, cooling-off hold, or block.

Everything (scoring, rules, dashboards, analytics, the UI) must agree on these
string values, so they live here and nowhere else.
"""

from __future__ import annotations

APPROVE = "APPROVE"
WARN = "WARN"
STEP_UP = "STEP_UP"
HOLD = "HOLD"
BLOCK = "BLOCK"

# Ordered from least to most severe. Do not reorder without a migration.
DECISIONS: tuple[str, ...] = (APPROVE, WARN, STEP_UP, HOLD, BLOCK)
_RANK: dict[str, int] = {d: i for i, d in enumerate(DECISIONS)}

# Human-readable labels and a coarse severity bucket used by API + UI.
LABELS: dict[str, str] = {
    APPROVE: "Approve",
    WARN: "Warn customer",
    STEP_UP: "Step-up verification",
    HOLD: "Cooling-off hold",
    BLOCK: "Block",
}
SEVERITY: dict[str, str] = {
    APPROVE: "safe",
    WARN: "info",
    STEP_UP: "warning",
    HOLD: "high",
    BLOCK: "critical",
}


def rank(decision: str) -> int:
    """Return the ordinal severity of a decision (higher == more severe)."""
    return _RANK.get(decision, 0)


def most_severe(*decisions: str) -> str:
    """Return the most severe decision from the arguments."""
    return max(decisions, key=rank) if decisions else APPROVE


def decide(risk_score: float, settings) -> str:
    """Map a 0..1 risk score to a graded decision using configured thresholds."""
    if risk_score >= settings.block_threshold:
        return BLOCK
    if risk_score >= settings.hold_threshold:
        return HOLD
    if risk_score >= settings.step_up_threshold:
        return STEP_UP
    if risk_score >= settings.warn_threshold:
        return WARN
    return APPROVE


def is_actionable(decision: str) -> bool:
    """True when the decision needs a human/step-up action before money moves."""
    return rank(decision) >= _RANK[STEP_UP]


def is_blocked(decision: str) -> bool:
    """True only for a hard block."""
    return decision == BLOCK
