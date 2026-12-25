"""FastAPI application entrypoint.

Wires together configuration, database bootstrap, model loading, the rules
engine, the live-stream simulator and all HTTP/WebSocket routes.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import get_settings
from .db import init_db, session_scope
from .ml.loader import ModelRegistry
from .ml.scorer import warmup
from .routers import (
    alerts,
    audit,
    auth,
    cases,
    demo,
    feedback,
    health,
    metrics,
    models,
    network,
    payees,
    reports,
    rules,
    scam,
    simulate,
    team,
    threats,
    transactions,
)
from .security import PermissionMiddleware, RateLimitMiddleware
from .services.audit import backfill_chain
from .services.auth import seed_users
from .services.mldata import seed_model_versions
from .services.rules import seed_default_rules
from .services.team import seed_team_members
from .services.threats import seed_threat_indicators
from .stream import ConnectionManager, simulation_loop

logger = logging.getLogger(__name__)


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize resources on startup and tear them down on shutdown."""
    settings = get_settings()
    _configure_logging(settings.log_level)

    # Database + reference data.
    init_db()
    with session_scope() as db:
        seeded_chain = backfill_chain(db)
        seed_default_rules(db)
        seed_threat_indicators(db)
        seed_team_members(db)
        seed_users(db)
        seed_model_versions(db, settings)
    if seeded_chain:
        logger.info("Backfilled %d audit-log entries into the hash chain", seeded_chain)

    if settings.auth_enabled and settings.jwt_secret == "dev-insecure-change-me":
        logger.warning(
            "AUTH_ENABLED is on but JWT_SECRET is still the insecure default - set JWT_SECRET before going live"
        )

    # Model registry (never raises; failed artifacts are marked unavailable).
    registry = ModelRegistry(settings.model_dir)
    registry.load_all()

    # Pre-build the SHAP explainer + warm numpy/BLAS so the first live payment
    # (and the first API call) does not pay a multi-second cold-start cost. Run
    # off the event loop so a slow warmup cannot delay the startup handshake.
    await asyncio.to_thread(warmup, registry, settings)

    app.state.settings = settings
    app.state.registry = registry
    app.state.started_at = time.time()
    app.state.manager = ConnectionManager()

    sim_task: asyncio.Task | None = None
    if settings.simulate:
        sim_task = asyncio.create_task(simulation_loop(app))

    logger.info(
        "%s v%s ready (models %d/%d, simulate=%s)",
        settings.app_name,
        __version__,
        registry.loaded_count(),
        registry.total_count(),
        settings.simulate,
    )
    try:
        yield
    finally:
        if sim_task is not None:
            sim_task.cancel()
            with suppress(asyncio.CancelledError):
                await sim_task
        logger.info("Shutdown complete")


app = FastAPI(title=get_settings().app_name, version=__version__, lifespan=lifespan)

# Rate limiting is added first so CORS (added next) wraps it and 429 responses
# still receive CORS headers.
app.add_middleware(
    RateLimitMiddleware,
    per_minute=get_settings().rate_limit_per_min,
)

# Enforce configuration-write permissions in the backend (never rely on the UI
# alone). Added after the rate limiter so CORS still wraps the 401/403 responses.
app.add_middleware(PermissionMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    health.router,
    metrics.router,
    models.router,
    transactions.router,
    cases.router,
    alerts.router,
    rules.router,
    audit.router,
    threats.router,
    network.router,
    team.router,
    auth.router,
    demo.router,
    feedback.router,
    payees.router,
    reports.router,
    scam.router,
    simulate.router,
):
    app.include_router(router, prefix="/api")


@app.get("/")
def root() -> dict:
    """Basic service banner."""
    settings = get_settings()
    return {
        "name": settings.app_name,
        "version": __version__,
        "docs": "/docs",
        "api": "/api",
    }


@app.websocket("/api/stream")
async def stream_endpoint(websocket: WebSocket) -> None:
    """WebSocket fan-out of live transactions and metrics snapshots."""
    manager: ConnectionManager = websocket.app.state.manager
    await manager.connect(websocket)
    try:
        while True:
            # Clients may send keep-alive pings; we simply drain the socket.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - any transport error tears the client down
        pass
    finally:
        await manager.disconnect(websocket)
