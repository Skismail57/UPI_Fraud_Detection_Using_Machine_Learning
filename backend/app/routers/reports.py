"""Fraud-report endpoints: filing, account freezing and money-trace."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AccountFreeze, Case, FraudReport, Transaction, utcnow
from ..schemas import ReportCreate, ReportOut, TraceHop
from ..services.audit import record
from ..services.team import resolve_assignee

router = APIRouter(tags=["reports"])

_TRACE_DEPTH = 3


def _trace(
    transaction: Transaction | None, payee_upi: str | None, db: Session
) -> list[TraceHop]:
    """Follow the money: the reported payment then up to N downstream hops."""
    hops: list[TraceHop] = []
    hop_index = 0

    if transaction is not None:
        hops.append(
            TraceHop(
                hop=hop_index,
                account=payee_upi
                or transaction.merchant
                or transaction.upi_id
                or "unknown",
                amount=float(transaction.amount),
                ts=transaction.ts,
            )
        )
        hop_index += 1

    if payee_upi:
        downstream = list(
            db.scalars(
                select(Transaction)
                .where(Transaction.upi_id == payee_upi)
                .order_by(Transaction.ts.asc())
                .limit(_TRACE_DEPTH)
            ).all()
        )
        for row in downstream:
            hops.append(
                TraceHop(
                    hop=hop_index,
                    account=row.merchant or row.upi_id or "unknown",
                    amount=float(row.amount),
                    ts=row.ts,
                )
            )
            hop_index += 1
    return hops


def _to_out(db: Session, report: FraudReport) -> ReportOut:
    """Serialize a report including its frozen accounts and stored trace."""
    frozen = list(
        db.scalars(
            select(AccountFreeze.identifier).where(AccountFreeze.report_id == report.id)
        ).all()
    )
    trace = [TraceHop(**hop) for hop in (report.trace or [])]
    return ReportOut(
        id=report.id,
        ts=report.ts,
        status=report.status,
        transaction_id=report.transaction_id,
        identifier=report.identifier,
        reason=report.reason,
        note=report.note,
        reporter=report.reporter,
        case_id=report.case_id,
        frozen_accounts=frozen,
        trace=trace,
    )


@router.get("/reports", response_model=list[ReportOut])
def list_reports(
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[ReportOut]:
    """List fraud reports, newest first."""
    reports = list(
        db.scalars(
            select(FraudReport).order_by(FraudReport.ts.desc()).limit(limit)
        ).all()
    )
    return [_to_out(db, report) for report in reports]


@router.post("/reports", response_model=ReportOut, status_code=201)
def create_report(payload: ReportCreate, db: Session = Depends(get_db)) -> ReportOut:
    """File a fraud report, freeze the linked account(s), open a case and trace funds."""
    transaction = (
        db.get(Transaction, payload.transaction_id) if payload.transaction_id else None
    )

    # Resolve the reported payee and the accounts to freeze.
    payee_upi = transaction.merchant if transaction is not None else None
    freeze_targets: list[str] = []
    for candidate in (payee_upi, payload.identifier):
        if candidate and candidate not in freeze_targets:
            freeze_targets.append(candidate)

    report = FraudReport(
        id=uuid.uuid4().hex,
        ts=utcnow(),
        transaction_id=payload.transaction_id,
        identifier=payload.identifier or payee_upi,
        reason=payload.reason,
        note=payload.note or "",
        reporter=payload.reporter,
        status="under_review",
        trace=[],
    )
    trace = _trace(transaction, payee_upi or payload.identifier, db)
    report.trace = [hop.model_dump(mode="json") for hop in trace]
    db.add(report)

    # Freeze every linked account.
    for target in freeze_targets:
        db.add(
            AccountFreeze(
                id=uuid.uuid4().hex,
                identifier=target,
                report_id=report.id,
                reason=payload.reason,
                active=True,
            )
        )

    # Auto-open a case linked to the report.
    title = f"Fraud report: {payload.reason[:80]}" if payload.reason else "Fraud report"
    case = Case(
        id=uuid.uuid4().hex,
        transaction_id=payload.transaction_id or "",
        title=title,
        status="open",
        priority="high",
        assignee=resolve_assignee(db),
        notes=[],
    )
    db.add(case)
    report.case_id = case.id

    record(
        db,
        entity_type="report",
        entity_id=report.id,
        action="create",
        actor=payload.reporter,
        detail={
            "reason": payload.reason,
            "transaction_id": payload.transaction_id,
            "frozen_accounts": freeze_targets,
            "case_id": case.id,
        },
    )
    db.commit()
    db.refresh(report)
    return _to_out(db, report)
