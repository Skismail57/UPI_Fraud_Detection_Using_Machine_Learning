"""Team seeding and role-catalog helpers."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Case, TeamMember, utcnow

logger = logging.getLogger(__name__)

# Role catalog: key -> (display name, description, permissions).
ROLE_CATALOG: list[dict] = [
    {
        "key": "admin",
        "name": "Administrator",
        "description": "Full platform access including configuration and team management.",
        "permissions": [
            "view",
            "ingest",
            "investigate",
            "decide",
            "open_case",
            "approve_case",
            "close_case",
            "manage_rules",
            "manage_threats",
            "manage_team",
            "view_audit",
        ],
    },
    {
        "key": "analyst",
        "name": "Fraud Analyst",
        "description": "Investigate alerts and transactions, decide outcomes and open cases.",
        "permissions": ["view", "investigate", "decide", "open_case", "view_audit"],
    },
    {
        "key": "reviewer",
        "name": "Case Reviewer",
        "description": "Second-line review: approve and close cases.",
        "permissions": ["view", "approve_case", "close_case", "view_audit"],
    },
    {
        "key": "auditor",
        "name": "Compliance Auditor",
        "description": "Read-only access to data plus the full audit trail.",
        "permissions": ["view", "view_audit"],
    },
]

ROLE_KEYS: set[str] = {role["key"] for role in ROLE_CATALOG}
STATUS_KEYS: set[str] = {"active", "away", "offline"}

# Default operators seeded once when the table is empty.
DEFAULT_MEMBERS: list[dict] = [
    {"name": "Priya Nair", "email": "priya.nair@fraudops.in", "role": "admin", "status": "active"},
    {"name": "Arjun Mehta", "email": "arjun.mehta@fraudops.in", "role": "analyst", "status": "active"},
    {"name": "Sana Kapoor", "email": "sana.kapoor@fraudops.in", "role": "analyst", "status": "away"},
    {"name": "Rahul Verma", "email": "rahul.verma@fraudops.in", "role": "reviewer", "status": "active"},
    {"name": "Deepa Iyer", "email": "deepa.iyer@fraudops.in", "role": "auditor", "status": "offline"},
]


def seed_team_members(db: Session) -> None:
    """Insert the default team members if the table is empty."""
    existing = db.scalar(select(TeamMember.id).limit(1))
    if existing is not None:
        return
    now = utcnow()
    for spec in DEFAULT_MEMBERS:
        db.add(
            TeamMember(
                id=uuid.uuid4().hex,
                name=spec["name"],
                email=spec["email"],
                role=spec["role"],
                status=spec["status"],
                last_active=now,
            )
        )
    db.commit()
    logger.info("Seeded %d team members", len(DEFAULT_MEMBERS))


def resolve_assignee(db: Session, requested: str | None = None) -> str | None:
    """Map a requested assignee onto a *real* team member name.

    Workload counters key off ``Case.assignee`` matching a member's name, so a
    free-text value like a role key ("analyst") would leave every member showing
    zero cases. When the request is a role key (or missing/unknown) we route the
    case to the least-loaded member of that role instead.
    """
    members = list(db.scalars(select(TeamMember).order_by(TeamMember.name)).all())
    if not members:
        return requested
    if requested and any(m.name == requested for m in members):
        return requested

    role_keys = {m.role for m in members}
    candidates = members
    if requested and requested in role_keys:
        candidates = [m for m in members if m.role == requested]
    # Prefer roles that actually work cases when no hint was supplied.
    if not requested:
        workers = [m for m in candidates if m.role in {"analyst", "reviewer"}]
        candidates = workers or candidates

    def _open_load(member: TeamMember) -> int:
        return int(
            db.scalar(
                select(func.count())
                .select_from(Case)
                .where(Case.assignee == member.name, Case.status == "open")
            )
            or 0
        )

    return min(candidates, key=_open_load).name
