"""Scenario simulator endpoints.

Runs scripted high-risk fraud archetypes through the *same* scoring pipeline as
live ingest (:func:`app.stream.process_transaction`) so the console can
demonstrate detection end to end. Each event carries both the display keys the
ingest path exposes and the canonical ML feature keys the models were trained
on, so the persisted row, the live feed and the analytics all stay meaningful.
"""

from __future__ import annotations

import random
from datetime import datetime, timezone

from fastapi import APIRouter, Request

from ..schemas import ScenarioInfo, SimulateOut, SimulateRequest
from ..stream import process_transaction
from ..timeutil import ist_hour

router = APIRouter(tags=["simulate"])

SCENARIOS: list[ScenarioInfo] = [
    ScenarioInfo(
        key="sim_swap",
        name="SIM swap / device takeover",
        description=(
            "Attacker takes over the victim's handset: new device, a fresh SIM "
            "and a UPI PIN reset, then a high-value drain."
        ),
        severity="critical",
    ),
    ScenarioInfo(
        key="mule_ring",
        name="Mule account ring",
        description=(
            "A money-mule collector shows extreme fan-in followed by rapid "
            "fan-out, dispersing stolen funds through a network of accounts."
        ),
        severity="high",
    ),
    ScenarioInfo(
        key="qr_scam",
        name="Fake QR / scan-to-receive",
        description=(
            "A fraudulent QR code claims to receive money but actually debits "
            "the victim; the payee name does not match the registered account."
        ),
        severity="high",
    ),
    ScenarioInfo(
        key="collect_request",
        name="Merchant collect-request scam",
        description=(
            "A disguised debit via a collect request / payment link while the "
            "victim is on a call with a remote-access app installed."
        ),
        severity="high",
    ),
    ScenarioInfo(
        key="impersonation",
        name="Digital arrest / fake officer",
        description=(
            "An impostor posing as police / CBI keeps the victim on a long call "
            "and pressures a large transfer to a freshly opened account."
        ),
        severity="critical",
    ),
]

_SCENARIO_KEYS = {scenario.key for scenario in SCENARIOS}

_LOCATIONS = [
    "Maharashtra",
    "Delhi",
    "Karnataka",
    "Telangana",
    "Tamil Nadu",
    "West Bengal",
    "Gujarat",
    "Rajasthan",
    "Kerala",
    "Uttar Pradesh",
]


def _base_payload() -> dict:
    """A clearly high-risk baseline payload (both display and canonical keys)."""
    now = datetime.now(timezone.utc)
    return {
        # --- display keys expected by the ingest path
        "ts": now,
        "upi_id": f"user{random.randint(1000, 9999)}@demo",
        "merchant": f"payee{random.randint(1000, 9999)}@demo",
        "merchant_category": "retail",
        "amount": 50_000.0,
        "currency": "INR",
        "location": random.choice(_LOCATIONS),
        "device_id": f"dev-{random.randint(100000, 999999)}",
        "channel": "UPI_ID",
        # Hour-of-day is recorded in IST (the fraud desk's timezone); ``ts`` stays UTC.
        "hour": ist_hour(now),
        "device_risk_score": 0.9,
        "location_risk_score": 0.9,
        "user_behavior_score": 0.0,
        "velocity_1h": 9.0,
        # --- canonical ML feature keys
        "is_new_device": 1,
        "sim_change_days": 0,
        "pin_reset_days": 0,
        "failed_pin_attempts": 3,
        "remote_access_app": 0,
        "active_call": 0,
        "active_call_seconds": 0,
        "impossible_travel": 0,
        "is_new_city": 1,
        "distance_from_last_km": 1500.0,
        "ip_risk": 0.9,
        "payee_name_mismatch": 0,
        "payee_account_age_days": 1,
        "payer_unusual_hour": 1,
        "payer_txn_count_1h": 9,
        "payer_txn_count_24h": 20,
        "payer_avg_amount_prior": 800.0,
        "payer_has_history": 1,
        "payer_is_first_payee": 1,
        "payee_unique_payers_24h": 8,
        "payee_fan_in_24h": 8,
        "payee_fan_out_24h": 4,
        "payee_dwell_time_s": 25.0,
        "payee_prior_complaints": 3,
        "payee_links_to_fraud": 1,
    }


def _event_payload(scenario: str) -> dict:
    """Build one high-risk event payload for the requested scenario."""
    data = _base_payload()
    prefix = "mule" if scenario == "mule_ring" else "payee"
    data["merchant"] = f"{prefix}{random.randint(1000, 9999)}@demo"
    data["device_id"] = f"dev-{random.randint(100000, 999999)}"

    if scenario == "sim_swap":
        data.update(
            {
                "merchant_category": "electronics",
                "amount": 75_000.0,
                "device_risk_score": 0.98,
                "location_risk_score": 0.9,
                "velocity_1h": 11.0,
                "is_new_device": 1,
                "sim_change_days": 0,
                "pin_reset_days": 0,
                "failed_pin_attempts": 5,
                "payee_name_mismatch": 0,
                "payee_account_age_days": 1,
                "payer_txn_count_1h": 11,
                "payer_avg_amount_prior": 700.0,
                "payee_fan_in_24h": 6,
            }
        )
    elif scenario == "mule_ring":
        data.update(
            {
                "merchant_category": "crypto",
                "amount": 95_000.0,
                "device_risk_score": 0.9,
                "location_risk_score": 0.9,
                "velocity_1h": 9.0,
                "is_new_device": 1,
                "payee_name_mismatch": 1,
                "payee_account_age_days": 2,
                "payee_unique_payers_24h": 14,
                "payee_fan_in_24h": 14,
                "payee_fan_out_24h": 9,
                "payee_dwell_time_s": 15.0,
                "payee_prior_complaints": 6,
                "payee_links_to_fraud": 1,
            }
        )
    elif scenario == "qr_scam":
        data.update(
            {
                "merchant_category": "retail",
                "amount": 25_000.0,
                "channel": "QR",
                "device_risk_score": 0.85,
                "location_risk_score": 0.9,
                "velocity_1h": 5.0,
                "is_new_device": 1,
                "payee_name_mismatch": 1,
                "payee_account_age_days": 1,
                "payer_is_first_payee": 1,
                "payee_fan_in_24h": 5,
            }
        )
    elif scenario == "collect_request":
        data.update(
            {
                "merchant_category": "utilities",
                "amount": 15_000.0,
                "channel": "COLLECT",
                "device_risk_score": 0.85,
                "location_risk_score": 0.9,
                "velocity_1h": 6.0,
                "is_new_device": 1,
                "remote_access_app": 1,
                "active_call": 1,
                "active_call_seconds": 1500,
                "payee_account_age_days": 4,
                "payee_fan_in_24h": 5,
            }
        )
    elif scenario == "impersonation":
        data.update(
            {
                "merchant_category": "travel",
                "amount": 200_000.0,
                "device_risk_score": 0.9,
                "location_risk_score": 0.9,
                "velocity_1h": 4.0,
                "is_new_device": 1,
                "active_call": 1,
                "active_call_seconds": 2700,
                "remote_access_app": 1,
                "impossible_travel": 1,
                "distance_from_last_km": 1800.0,
                "payee_name_mismatch": 1,
                "payee_account_age_days": 1,
                "payee_fan_in_24h": 7,
            }
        )
    return data


@router.get("/simulate/scenarios", response_model=list[ScenarioInfo])
def list_scenarios() -> list[ScenarioInfo]:
    """List the scripted fraud scenarios available for simulation."""
    return SCENARIOS


@router.post("/simulate/scenario", response_model=SimulateOut)
def run_scenario(payload: SimulateRequest, request: Request) -> SimulateOut:
    """Score + persist ``count`` high-risk events for the chosen scenario."""
    scenario = payload.scenario if payload.scenario in _SCENARIO_KEYS else "impersonation"

    created: list[str] = []
    decisions: dict[str, int] = {}
    for _ in range(payload.count):
        result = process_transaction(request.app, _event_payload(scenario))
        created.append(str(result.get("id", "")))
        decision = str(result.get("decision", "UNKNOWN"))
        decisions[decision] = decisions.get(decision, 0) + 1

    decision_summary = ", ".join(
        f"{name}={count}" for name, count in sorted(decisions.items())
    )
    summary = (
        f"Simulated {len(created)} '{scenario}' event(s); "
        f"decisions: {decision_summary or 'n/a'}."
    )
    return SimulateOut(scenario=scenario, created=created, summary=summary)
