"""User seeding and lookup helpers for the RBAC login."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User
from ..security import hash_password, make_salt

logger = logging.getLogger(__name__)

# Demo operators seeded once when the users table is empty.
DEFAULT_USERS: list[dict] = [
    {
        "username": "admin",
        "password": "admin123",
        "role": "admin",
        "name": "Priya Nair",
        "email": "admin@fraudops.in",
    },
    {
        "username": "analyst",
        "password": "analyst123",
        "role": "analyst",
        "name": "Arjun Mehta",
        "email": "analyst@fraudops.in",
    },
]


def seed_users(db: Session) -> None:
    """Insert the default users (hashed passwords) if the table is empty."""
    existing = db.scalar(select(User.username).limit(1))
    if existing is not None:
        return
    for spec in DEFAULT_USERS:
        salt = make_salt()
        db.add(
            User(
                id=uuid.uuid4().hex,
                username=spec["username"],
                password_hash=hash_password(spec["password"], salt),
                salt=salt,
                role=spec["role"],
                name=spec["name"],
                email=spec["email"],
                status="active",
            )
        )
    db.commit()
    logger.info("Seeded %d users", len(DEFAULT_USERS))


def get_user(db: Session, username: str) -> User | None:
    """Return a user by username, or ``None``."""
    return db.scalar(select(User).where(User.username == username))
