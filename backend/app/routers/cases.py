"""Case management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Case, Transaction, utcnow
from ..schemas import CaseCreate, CaseOut, CaseUpdate
from ..services.audit import record
from ..services.team import resolve_assignee

router = APIRouter(tags=["cases"])


def _audit(db: Session, case_id: str, action: str, actor: str | None, detail: dict) -> None:
    record(
        db,
        entity_type="case",
        entity_id=case_id,
        action=action,
        actor=actor,
        detail=detail,
    )


@router.post("/cases", response_model=CaseOut, status_code=201)
def create_case(payload: CaseCreate, db: Session = Depends(get_db)) -> Case:
    """Open a new investigation case for a transaction."""
    if db.get(Transaction, payload.transaction_id) is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    assignee = resolve_assignee(db, payload.assignee)
    case = Case(
        id=uuid.uuid4().hex,
        transaction_id=payload.transaction_id,
        title=payload.title,
        status="open",
        priority=payload.priority,
        assignee=assignee,
        notes=[],
    )
    db.add(case)
    _audit(db, case.id, "create", assignee, {"title": payload.title})
    db.commit()
    db.refresh(case)
    return case


@router.get("/cases", response_model=list[CaseOut])
def list_cases(
    status: str | None = Query(default=None),
    assignee: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Case]:
    """List cases with optional status/assignee filters."""
    stmt = select(Case).order_by(Case.created_at.desc())
    if status:
        stmt = stmt.where(Case.status == status)
    if assignee:
        stmt = stmt.where(Case.assignee == assignee)
    return list(db.scalars(stmt).all())


@router.patch("/cases/{case_id}", response_model=CaseOut)
def update_case(case_id: str, payload: CaseUpdate, db: Session = Depends(get_db)) -> Case:
    """Update a case, optionally appending a note to its history and audit log."""
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    changes: dict = {}
    if payload.status is not None:
        case.status = payload.status
        changes["status"] = payload.status
    if payload.priority is not None:
        case.priority = payload.priority
        changes["priority"] = payload.priority
    if payload.assignee is not None:
        case.assignee = payload.assignee
        changes["assignee"] = payload.assignee

    if payload.note:
        notes = list(case.notes or [])
        notes.append(
            {"ts": utcnow().isoformat(), "author": payload.assignee or case.assignee, "text": payload.note}
        )
        case.notes = notes
        changes["note"] = payload.note

    case.updated_at = utcnow()
    _audit(db, case.id, "update", payload.assignee or case.assignee, changes)
    db.commit()
    db.refresh(case)
    return case
