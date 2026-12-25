"""Team & RBAC endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, Case, TeamMember, utcnow
from ..schemas import RoleInfo, TeamMemberOut, TeamMemberUpdate, TeamOut
from ..security import require_admin
from ..services.audit import record
from ..services.team import ROLE_CATALOG, ROLE_KEYS, STATUS_KEYS

router = APIRouter(tags=["team"])


def _member_out(db: Session, member: TeamMember) -> TeamMemberOut:
    """Serialize a member with their workload counters."""
    cases_open = int(
        db.scalar(
            select(func.count())
            .select_from(Case)
            .where(Case.assignee == member.name, Case.status == "open")
        )
        or 0
    )
    cases_total = int(
        db.scalar(select(func.count()).select_from(Case).where(Case.assignee == member.name)) or 0
    )
    alerts_acked = int(
        db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "acknowledge", AuditLog.actor == member.name)
        )
        or 0
    )
    return TeamMemberOut(
        id=member.id,
        name=member.name,
        email=member.email,
        role=member.role,
        status=member.status,
        last_active=member.last_active,
        cases_open=cases_open,
        cases_total=cases_total,
        alerts_acked=alerts_acked,
    )


@router.get("/team", response_model=TeamOut)
def list_team(db: Session = Depends(get_db)) -> TeamOut:
    """List team members with workload counters and the role catalog."""
    members = list(db.scalars(select(TeamMember).order_by(TeamMember.name)).all())
    role_counts: dict[str, int] = {}
    for member in members:
        role_counts[member.role] = role_counts.get(member.role, 0) + 1

    roles = [
        RoleInfo(
            key=spec["key"],
            name=spec["name"],
            description=spec["description"],
            permissions=list(spec["permissions"]),
            members=role_counts.get(spec["key"], 0),
        )
        for spec in ROLE_CATALOG
    ]
    return TeamOut(members=[_member_out(db, member) for member in members], roles=roles)


@router.patch(
    "/team/{member_id}",
    response_model=TeamMemberOut,
    dependencies=[Depends(require_admin)],
)
def update_member(
    member_id: str,
    payload: TeamMemberUpdate,
    actor: str = Query(default="analyst"),
    db: Session = Depends(get_db),
) -> TeamMemberOut:
    """Change a member's role and/or status, recording an audit entry."""
    member = db.get(TeamMember, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Team member not found")

    if payload.role is not None and payload.role not in ROLE_KEYS:
        raise HTTPException(status_code=422, detail=f"role must be one of {sorted(ROLE_KEYS)}")
    if payload.status is not None and payload.status not in STATUS_KEYS:
        raise HTTPException(
            status_code=422, detail=f"status must be one of {sorted(STATUS_KEYS)}"
        )

    changes: dict = {}
    if payload.role is not None:
        member.role = payload.role
        changes["role"] = payload.role
    if payload.status is not None:
        member.status = payload.status
        changes["status"] = payload.status
    member.last_active = utcnow()

    record(
        db,
        entity_type="team",
        entity_id=member.id,
        action="update",
        actor=actor,
        detail=changes,
    )
    db.commit()
    db.refresh(member)
    return _member_out(db, member)
