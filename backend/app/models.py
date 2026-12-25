"""SQLAlchemy ORM models for the fraud platform."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite stores naive datetimes consistently)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Transaction(Base):
    """A single UPI transaction together with its scoring outcome."""

    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    upi_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    merchant: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    merchant_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    location: Mapped[str | None] = mapped_column(String(128), nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hour: Mapped[int] = mapped_column(Integer, default=0)

    device_risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    location_risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    user_behavior_score: Mapped[float] = mapped_column(Float, default=0.5)
    velocity_1h: Mapped[float] = mapped_column(Float, default=0.0)

    risk_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    decision: Mapped[str] = mapped_column(String(16), default="APPROVE", index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    is_fraud: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    reasons: Mapped[list] = mapped_column(JSON, default=list)
    model_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    contributions: Mapped[list] = mapped_column(JSON, default=list)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)

    @classmethod
    def from_analysis(cls, data: dict, analysis: dict) -> "Transaction":
        """Build a persisted-ready row from normalized input + analysis result."""
        ts = data.get("ts")
        if ts is None:
            ts = utcnow()
        elif ts.tzinfo is not None:
            ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
        return cls(
            id=uuid.uuid4().hex,
            ts=ts,
            upi_id=data.get("upi_id"),
            merchant=data.get("merchant"),
            merchant_category=data.get("merchant_category"),
            amount=float(data.get("amount") or 0.0),
            currency=data.get("currency") or "INR",
            location=data.get("location"),
            device_id=data.get("device_id"),
            channel=data.get("channel"),
            hour=int(data.get("hour") if data.get("hour") is not None else 0),
            device_risk_score=float(data.get("device_risk_score") or 0.0),
            location_risk_score=float(data.get("location_risk_score") or 0.0),
            user_behavior_score=float(
                0.5 if data.get("user_behavior_score") is None else data["user_behavior_score"]
            ),
            velocity_1h=float(data.get("velocity_1h") or 0.0),
            risk_score=float(analysis["risk_score"]),
            decision=analysis["decision"],
            confidence=float(analysis["confidence"]),
            is_fraud=bool(analysis["is_fraud"]),
            reasons=list(analysis["reasons"]),
            model_scores=dict(analysis["model_scores"]),
            contributions=list(analysis["contributions"]),
            latency_ms=float(analysis["latency_ms"]),
        )


class Case(Base):
    """An investigation case opened against a transaction."""

    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    transaction_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(32), default="open", index=True)
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    assignee: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    notes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Alert(Base):
    """An alert raised by the scoring / rules pipeline."""

    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="medium")
    title: Mapped[str] = mapped_column(String(256))
    message: Mapped[str] = mapped_column(Text, default="")
    transaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class Rule(Base):
    """A configurable detection rule evaluated on every transaction."""

    __tablename__ = "rules"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    type: Mapped[str] = mapped_column(String(64))
    threshold: Mapped[float] = mapped_column(Float, default=0.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="medium")


class AuditLog(Base):
    """Append-only, hash-chained audit trail of significant actions."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str | None] = mapped_column(String(128), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    # Hash chain: each entry commits to the previous entry's hash, so any edit
    # or deletion breaks verification of every subsequent record.
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entry_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class ThreatIndicator(Base):
    """A known-bad indicator from internal / partner / regulator feeds."""

    __tablename__ = "threat_indicators"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(32), index=True)
    value: Mapped[str] = mapped_column(String(256), index=True)
    risk: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(32), default="internal")
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class TeamMember(Base):
    """A platform operator with a role and availability status."""

    __tablename__ = "team_members"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    email: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(32), default="analyst", index=True)
    status: Mapped[str] = mapped_column(String(16), default="offline")
    last_active: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Feedback(Base):
    """An analyst-supplied training label for a scored transaction."""

    __tablename__ = "feedback"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    transaction_id: Mapped[str] = mapped_column(String(64), index=True)
    label: Mapped[str] = mapped_column(String(16), index=True)  # "fraud" | "genuine"
    actor: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class FraudReport(Base):
    """A fraud report filed by an analyst / customer against an entity."""

    __tablename__ = "fraud_reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    transaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    identifier: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    reporter: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="under_review", index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    trace: Mapped[list] = mapped_column(JSON, default=list)


class AccountFreeze(Base):
    """A freeze applied to a (simulated) account, always tied to a report."""

    __tablename__ = "account_freezes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    identifier: Mapped[str] = mapped_column(String(128), index=True)
    report_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ModelVersion(Base):
    """A trained model version recorded for the MLOps console."""

    __tablename__ = "model_versions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[str] = mapped_column(String(32))
    algorithm: Mapped[str] = mapped_column(String(64))
    trained_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class User(Base):
    """A platform login with a hashed password and RBAC role."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    salt: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(32), default="analyst", index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    email: Mapped[str] = mapped_column(String(256), default="")
    status: Mapped[str] = mapped_column(String(16), default="active")
