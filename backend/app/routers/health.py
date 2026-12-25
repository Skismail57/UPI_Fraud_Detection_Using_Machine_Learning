"""Health and readiness endpoints."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import HealthOut

router = APIRouter(tags=["health"])


def _probe_state(request: Request, db: Session) -> tuple[str, int, int]:
    """Return (db_status, models_loaded, models_total) for probes."""
    state = request.app.state
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - surface DB problems via status
        db_status = "error"
    return db_status, state.registry.loaded_count(), state.registry.total_count()


@router.get("/health", response_model=HealthOut)
def health(request: Request, db: Session = Depends(get_db)) -> HealthOut:
    """Liveness probe (always 200 while the process is up)."""
    state = request.app.state
    db_status, loaded, total = _probe_state(request, db)
    return HealthOut(
        status="ok",
        uptime_s=round(time.time() - state.started_at, 3),
        models_loaded=loaded,
        models_total=total,
        db=db_status,
        simulated=bool(state.settings.simulate),
    )


@router.get("/ready", response_model=HealthOut)
def ready(request: Request, db: Session = Depends(get_db)) -> HealthOut:
    """Readiness probe: 200 only when the DB is reachable and models are loaded."""
    state = request.app.state
    db_status, loaded, total = _probe_state(request, db)
    out = HealthOut(
        status="ok",
        uptime_s=round(time.time() - state.started_at, 3),
        models_loaded=loaded,
        models_total=total,
        db=db_status,
        simulated=bool(state.settings.simulate),
    )
    if db_status != "ok" or loaded < total:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "db": db_status,
                "models_loaded": loaded,
                "models_total": total,
            },
        )
    return out
