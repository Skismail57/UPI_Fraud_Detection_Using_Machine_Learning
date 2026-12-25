"""Scam-text detector endpoint (SMS / payment-note / message screening)."""

from __future__ import annotations

from fastapi import APIRouter

from .. import scam as scam_engine
from ..schemas import ScamCheckOut, ScamCheckRequest, ScamSignal

router = APIRouter(tags=["scam"])


@router.post("/scam/check", response_model=ScamCheckOut)
def check_scam(payload: ScamCheckRequest) -> ScamCheckOut:
    """Analyse a message for UPI scam playbooks and return risk + signals."""
    result = scam_engine.analyze_text(payload.text)
    return ScamCheckOut(
        risk=float(result.get("risk", 0.0)),
        verdict=str(result.get("verdict", "safe")),
        signals=[ScamSignal(**signal) for signal in result.get("signals", [])],
        matched=list(result.get("matched", [])),
        language=str(result.get("language", "en")),
    )
