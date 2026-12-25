"""Pydantic request/response schemas for the HTTP API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# --------------------------------------------------------------------------- #
# Health / models
# --------------------------------------------------------------------------- #
class HealthOut(BaseModel):
    status: str
    uptime_s: float
    models_loaded: int
    models_total: int
    db: str
    simulated: bool


class ModelMetrics(BaseModel):
    auc: float | None = None
    precision: float | None = None
    recall: float | None = None


class ModelOut(BaseModel):
    name: str
    version: str
    type: str
    status: str
    loaded: bool
    path: str
    metrics: ModelMetrics | None = None


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
class DecisionCounts(BaseModel):
    """Per-decision counts keyed by the canonical graded decision strings
    (uppercase) so the console can index them directly by ``Decision``."""

    APPROVE: int
    WARN: int
    STEP_UP: int
    HOLD: int
    BLOCK: int


class OverviewOut(BaseModel):
    total_transactions: int
    fraud_count: int
    fraud_rate: float
    blocked_count: int
    actions_required: int
    avg_risk: float
    avg_latency_ms: float
    pending_alerts: int
    open_cases: int
    window_minutes: int
    decisions: DecisionCounts


class TimeseriesPoint(BaseModel):
    ts: datetime
    total: int
    fraud: int
    blocked: int
    avg_risk: float


class MerchantStat(BaseModel):
    merchant: str
    count: int
    fraud_count: int
    avg_amount: float


class RiskBucket(BaseModel):
    bucket: str
    count: int


# --------------------------------------------------------------------------- #
# Transactions
# --------------------------------------------------------------------------- #
class IngestRequest(BaseModel):
    """Input payload for scoring a transaction."""

    upi_id: str | None = None
    merchant: str | None = None
    merchant_category: str | None = None
    amount: float = Field(..., ge=0)
    currency: str = "INR"
    location: str | None = None
    device_id: str | None = None
    channel: str | None = None
    hour: int | None = Field(default=None, ge=0, le=23)
    device_risk_score: float | None = Field(default=None, ge=0, le=1)
    location_risk_score: float | None = Field(default=None, ge=0, le=1)
    user_behavior_score: float | None = Field(default=None, ge=0, le=1)
    velocity_1h: float | None = Field(default=None, ge=0)


class Contribution(BaseModel):
    feature: str
    value: float
    contribution: float


class TransactionSummary(BaseModel):
    """Scored transaction without the explanation waterfall."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    ts: datetime
    upi_id: str | None
    merchant: str | None
    merchant_category: str | None
    amount: float
    currency: str
    location: str | None
    device_id: str | None
    channel: str | None
    hour: int
    device_risk_score: float
    location_risk_score: float
    user_behavior_score: float
    velocity_1h: float
    risk_score: float
    decision: str
    confidence: float
    reasons: list[str]
    model_scores: dict[str, float]
    latency_ms: float


class TransactionDetail(TransactionSummary):
    """Scored transaction including per-feature contributions."""

    contributions: list[Contribution]


# --------------------------------------------------------------------------- #
# Cases
# --------------------------------------------------------------------------- #
class CaseNote(BaseModel):
    ts: datetime
    author: str | None = None
    text: str


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    transaction_id: str
    title: str
    status: str
    priority: str
    assignee: str | None
    notes: list[CaseNote]
    created_at: datetime
    updated_at: datetime


class CaseCreate(BaseModel):
    transaction_id: str
    title: str
    priority: str = "medium"
    assignee: str | None = None


class CaseUpdate(BaseModel):
    status: str | None = None
    priority: str | None = None
    assignee: str | None = None
    note: str | None = None


# --------------------------------------------------------------------------- #
# Alerts
# --------------------------------------------------------------------------- #
class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ts: datetime
    severity: str
    title: str
    message: str
    transaction_id: str | None
    acknowledged: bool


# --------------------------------------------------------------------------- #
# Rules
# --------------------------------------------------------------------------- #
class RuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    type: str
    threshold: float
    enabled: bool
    severity: str


class RuleUpdate(BaseModel):
    enabled: bool | None = None
    threshold: float | None = None


# --------------------------------------------------------------------------- #
# Audit trail
# --------------------------------------------------------------------------- #
class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ts: datetime
    entity_type: str
    entity_id: str
    action: str
    actor: str | None
    detail: dict
    prev_hash: str | None = None
    entry_hash: str | None = None


class AuditVerifyOut(BaseModel):
    ok: bool
    total: int
    broken: int
    broken_ids: list[str]


# --------------------------------------------------------------------------- #
# Threat intelligence
# --------------------------------------------------------------------------- #
class ThreatOut(BaseModel):
    id: str
    type: str
    value: str
    risk: float
    source: str
    first_seen: datetime
    last_seen: datetime
    hits: int
    active: bool


class ThreatSummary(BaseModel):
    total: int
    active: int
    high_risk: int
    total_hits: int
    types: dict[str, int]


class ThreatListOut(BaseModel):
    indicators: list[ThreatOut]
    summary: ThreatSummary


class ThreatCreate(BaseModel):
    type: str
    value: str
    risk: float = Field(default=0.5, ge=0, le=1)
    source: str = "internal"


class ThreatUpdate(BaseModel):
    active: bool | None = None
    risk: float | None = Field(default=None, ge=0, le=1)


# --------------------------------------------------------------------------- #
# Network graph
# --------------------------------------------------------------------------- #
class GraphNode(BaseModel):
    id: str
    type: str
    risk: float
    count: int
    amount: float


class GraphEdge(BaseModel):
    source: str
    target: str
    weight: int
    amount: float
    risk: float


class GraphSummary(BaseModel):
    nodes: int
    edges: int
    flagged_nodes: int
    flagged_edges: int


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    summary: GraphSummary


# --------------------------------------------------------------------------- #
# Team & RBAC
# --------------------------------------------------------------------------- #
class TeamMemberOut(BaseModel):
    id: str
    name: str
    email: str
    role: str
    status: str
    last_active: datetime
    cases_open: int
    cases_total: int
    alerts_acked: int


class RoleInfo(BaseModel):
    key: str
    name: str
    description: str
    permissions: list[str]
    members: int


class TeamOut(BaseModel):
    members: list[TeamMemberOut]
    roles: list[RoleInfo]


class TeamMemberUpdate(BaseModel):
    role: str | None = None
    status: str | None = None


# --------------------------------------------------------------------------- #
# Auth / RBAC
# --------------------------------------------------------------------------- #
class LoginRequest(BaseModel):
    username: str
    password: str


class LoginOut(BaseModel):
    token: str
    role: str
    name: str
    expires_in: int


class MeOut(BaseModel):
    name: str
    role: str
    permissions: list[str]


class AuthUserOut(BaseModel):
    id: str
    username: str
    name: str
    email: str
    role: str
    status: str


# --------------------------------------------------------------------------- #
# Realtime / geo / hourly / payees / drift
# --------------------------------------------------------------------------- #
class RealtimeOut(BaseModel):
    payments_per_sec: float
    fraud_rate: float
    value_blocked_inr: float
    false_alarm_rate: float
    p95_latency_ms: float
    total_payments: int
    window_minutes: int


class GeoStat(BaseModel):
    state: str
    total: int
    fraud: int
    fraud_rate: float


class HourStat(BaseModel):
    hour: int
    total: int
    fraud: int
    fraud_rate: float


class TopPayee(BaseModel):
    identifier: str
    type: str
    total: int
    fraud: int
    avg_risk: float
    risk: float


class DriftFeature(BaseModel):
    feature: str
    train_mean: float
    live_mean: float
    psi: float


class DriftOut(BaseModel):
    status: str
    psi: float
    window_hours: int
    features: list[DriftFeature]


# --------------------------------------------------------------------------- #
# Feedback
# --------------------------------------------------------------------------- #
class FeedbackRequest(BaseModel):
    label: str = Field(..., pattern="^(fraud|genuine)$")
    actor: str | None = None


class FeedbackOut(BaseModel):
    ok: bool
    transaction_id: str
    label: str
    label_count: int


class FeedbackStats(BaseModel):
    fraud_labels: int
    genuine_labels: int
    total_labels: int
    last_retrain: datetime | None = None


# --------------------------------------------------------------------------- #
# Case detail
# --------------------------------------------------------------------------- #
class CaseDetailOut(CaseOut):
    transaction: TransactionSummary | None = None


# --------------------------------------------------------------------------- #
# Rules create / test
# --------------------------------------------------------------------------- #
class RuleCreate(BaseModel):
    name: str
    description: str = ""
    type: str
    threshold: float = 0.0
    enabled: bool = True
    severity: str = "medium"


class RuleTestRequest(BaseModel):
    type: str
    threshold: float
    params: dict | None = None


class RuleTestSample(BaseModel):
    id: str
    amount: float
    risk_score: float
    decision: str
    is_fraud: bool


class RuleTestOut(BaseModel):
    matched: int
    total: int
    precision: float
    recall: float
    fpr: float
    sample: list[RuleTestSample]


# --------------------------------------------------------------------------- #
# Model metrics / versions
# --------------------------------------------------------------------------- #
class ModelMetricsRow(BaseModel):
    name: str
    algorithm: str
    auc: float | None = None
    pr_auc: float | None = None
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    fpr: float | None = None
    trained_at: datetime | None = None


class ModelVersionOut(BaseModel):
    version: str
    algorithm: str
    trained_at: datetime
    auc: float | None = None
    pr_auc: float | None = None
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    fpr: float | None = None
    p95_latency_ms: float | None = None
    active: bool
    notes: str = ""


# --------------------------------------------------------------------------- #
# Payee profile
# --------------------------------------------------------------------------- #
class PayeeRecent(BaseModel):
    id: str
    amount: float
    decision: str
    risk_score: float
    ts: datetime


class PayeeProfileOut(BaseModel):
    identifier: str
    type: str
    account_age_days: int
    payer_count: int
    unique_payers_24h: int
    complaint_count: int
    report_count: int
    fan_in: int
    fan_out: int
    dwell_time_min: float
    risk: float
    decision_mix: dict[str, int]
    recent: list[PayeeRecent]
    raw_id: str


# --------------------------------------------------------------------------- #
# Fraud reports
# --------------------------------------------------------------------------- #
class ReportCreate(BaseModel):
    reason: str
    transaction_id: str | None = None
    identifier: str | None = None
    note: str | None = None
    reporter: str | None = None


class TraceHop(BaseModel):
    hop: int
    account: str
    amount: float
    ts: datetime


class ReportOut(BaseModel):
    id: str
    ts: datetime
    status: str
    transaction_id: str | None
    identifier: str | None
    reason: str
    note: str
    reporter: str | None
    case_id: str | None
    frozen_accounts: list[str]
    trace: list[TraceHop]


# --------------------------------------------------------------------------- #
# Scam detector
# --------------------------------------------------------------------------- #
class ScamCheckRequest(BaseModel):
    text: str


class ScamSignal(BaseModel):
    code: str
    label: str


class ScamCheckOut(BaseModel):
    risk: float
    verdict: str
    signals: list[ScamSignal]
    matched: list[str]
    language: str


# --------------------------------------------------------------------------- #
# Simulator
# --------------------------------------------------------------------------- #
class ScenarioInfo(BaseModel):
    key: str
    name: str
    description: str
    severity: str


class SimulateRequest(BaseModel):
    scenario: str
    count: int = Field(default=1, ge=1, le=50)


class SimulateOut(BaseModel):
    scenario: str
    created: list[str]
    summary: str
