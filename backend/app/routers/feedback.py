"""Transaction feedback (training labels) and label statistics."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Feedback, Transaction
from ..schemas import FeedbackOut, FeedbackRequest, FeedbackStats
from ..services.audit import record
from ..services.mldata import last_retrain

router = APIRouter(tags=["feedback"])


@router.post("/transactions/{transaction_id}/feedback", response_model=FeedbackOut)
def submit_feedback(
    transaction_id: str,
    payload: FeedbackRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> FeedbackOut:
    """Record an analyst label for a transaction (used for retraining)."""
    if db.get(Transaction, transaction_id) is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    db.add(
        Feedback(
            id=uuid.uuid4().hex,
            transaction_id=transaction_id,
            label=payload.label,
            actor=payload.actor,
        )
    )
    record(
        db,
        entity_type="feedback",
        entity_id=transaction_id,
        action="create",
        actor=payload.actor,
        detail={"label": payload.label},
    )
    db.commit()

    label_count = int(
        db.scalar(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.transaction_id == transaction_id)
        )
        or 0
    )
    return FeedbackOut(
        ok=True,
        transaction_id=transaction_id,
        label=payload.label,
        label_count=label_count,
    )


@router.get("/feedback/stats", response_model=FeedbackStats)
def feedback_stats(request: Request, db: Session = Depends(get_db)) -> FeedbackStats:
    """Aggregate label counts and the last retrain timestamp."""
    fraud = int(
        db.scalar(select(func.count()).select_from(Feedback).where(Feedback.label == "fraud"))
        or 0
    )
    genuine = int(
        db.scalar(select(func.count()).select_from(Feedback).where(Feedback.label == "genuine"))
        or 0
    )
    return FeedbackStats(
        fraud_labels=fraud,
        genuine_labels=genuine,
        total_labels=fraud + genuine,
        last_retrain=last_retrain(db, request.app.state.settings),
    )
