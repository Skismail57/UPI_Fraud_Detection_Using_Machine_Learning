"""Rules endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Rule
from ..schemas import RuleCreate, RuleOut, RuleTestOut, RuleTestRequest, RuleTestSample, RuleUpdate
from ..security import require_admin
from ..services.audit import record
from ..services.rules import evaluate_candidate, validate_threshold

router = APIRouter(tags=["rules"])


def _check_threshold(rule_type: str, threshold: float) -> None:
    """Reject bounded-risk thresholds outside 0..1 with a clear 422."""
    try:
        validate_threshold(rule_type, float(threshold))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/rules", response_model=list[RuleOut])
def list_rules(db: Session = Depends(get_db)) -> list[Rule]:
    """List all detection rules."""
    return list(db.scalars(select(Rule).order_by(Rule.name)).all())


@router.post(
    "/rules",
    response_model=RuleOut,
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def create_rule(
    payload: RuleCreate,
    actor: str = Query(default="analyst"),
    db: Session = Depends(get_db),
) -> Rule:
    """Create a detection rule and record an audit entry."""
    _check_threshold(payload.type, payload.threshold)
    rule = Rule(
        id=uuid.uuid4().hex,
        name=payload.name,
        description=payload.description,
        type=payload.type,
        threshold=float(payload.threshold),
        enabled=payload.enabled,
        severity=payload.severity,
    )
    db.add(rule)
    record(
        db,
        entity_type="rule",
        entity_id=rule.id,
        action="create",
        actor=actor,
        detail={
            "name": rule.name,
            "type": rule.type,
            "threshold": rule.threshold,
            "severity": rule.severity,
        },
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.post("/rules/test", response_model=RuleTestOut)
def test_rule(payload: RuleTestRequest, db: Session = Depends(get_db)) -> RuleTestOut:
    """Evaluate a candidate rule against recent transactions (real metrics)."""
    _check_threshold(payload.type, payload.threshold)
    result = evaluate_candidate(db, payload.type, payload.threshold)
    return RuleTestOut(
        matched=result["matched"],
        total=result["total"],
        precision=result["precision"],
        recall=result["recall"],
        fpr=result["fpr"],
        sample=[RuleTestSample(**sample) for sample in result["sample"]],
    )


@router.patch(
    "/rules/{rule_id}",
    response_model=RuleOut,
    dependencies=[Depends(require_admin)],
)
def update_rule(
    rule_id: str,
    payload: RuleUpdate,
    actor: str = Query(default="analyst"),
    db: Session = Depends(get_db),
) -> Rule:
    """Enable/disable a rule or change its threshold, recording an audit entry."""
    rule = db.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    changes: dict = {}
    if payload.enabled is not None:
        rule.enabled = payload.enabled
        changes["enabled"] = payload.enabled
    if payload.threshold is not None:
        _check_threshold(rule.type, payload.threshold)
        rule.threshold = float(payload.threshold)
        changes["threshold"] = float(payload.threshold)
    if changes:
        record(
            db,
            entity_type="rule",
            entity_id=rule.id,
            action="update",
            actor=actor,
            detail=changes,
        )
    db.commit()
    db.refresh(rule)
    return rule
