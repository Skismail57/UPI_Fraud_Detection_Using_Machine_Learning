"""Live transaction stream: WebSocket fan-out + background simulator.

* :class:`ConnectionManager` tracks connected WebSocket clients and broadcasts
  JSON payloads with graceful disconnect handling.
* When ``SIMULATE=true`` (default) an asyncio background task replays the
  labelled simulator log (``data/events.parquet``) one event at a time -- and
  falls back to a built-in synthetic generator when no dataset is present --
  runs each event through the *same* scoring + rules + persistence pipeline as
  the HTTP ingest endpoint, and broadcasts the result. Real ingested
  transactions are broadcast through the same manager.
* A rolling metrics snapshot is broadcast periodically.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import random
from datetime import datetime, timezone
from pathlib import Path

from fastapi import WebSocket

from .db import session_scope
from .ml.scorer import analyze_transaction
from .models import Transaction
from .schemas import TransactionDetail
from .services.rules import build_alert_for_transaction, get_enabled_rules
from .services.threats import active_indicators
from .timeutil import ist_hour

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Fan-out manager for WebSocket clients."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
        logger.info("WebSocket connected (%d active)", len(self._connections))

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)
        logger.info("WebSocket disconnected (%d active)", len(self._connections))

    @property
    def active(self) -> int:
        return len(self._connections)

    async def broadcast(self, message: dict) -> None:
        """Send a JSON payload to every connected client."""
        payload = json.dumps(message, default=str)
        async with self._lock:
            targets = list(self._connections)
        dead: list[WebSocket] = []
        for websocket in targets:
            try:
                await websocket.send_text(payload)
            except Exception:  # noqa: BLE001 - client went away mid-send
                dead.append(websocket)
        if dead:
            async with self._lock:
                for websocket in dead:
                    self._connections.discard(websocket)


# --------------------------------------------------------------------------- #
# Synthetic transaction generator (simulation data only; analytics are computed
# from the persisted rows, never random).
# --------------------------------------------------------------------------- #
_MERCHANTS = [
    ("GroceryMart", "grocery"),
    ("CafeBrew", "food"),
    ("FuelStop", "fuel"),
    ("MegaRetail", "retail"),
    ("PowerBills", "utilities"),
    ("SkyTravels", "travel"),
    ("GadgetHub", "electronics"),
    ("PlayZone", "gaming"),
    ("CoinXchange", "crypto"),
    ("LuckyBet", "gambling"),
]
_LOCATIONS = ["Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune"]
_CHANNELS = ["UPI", "QR", "POS", "WEB", "NEFT"]

# Weighted merchant selection: everyday categories dominate real UPI traffic.
_MERCHANT_WEIGHTS = [
    0.20,  # GroceryMart
    0.14,  # CafeBrew
    0.11,  # FuelStop
    0.13,  # MegaRetail
    0.11,  # PowerBills
    0.08,  # SkyTravels
    0.09,  # GadgetHub
    0.06,  # PlayZone
    0.04,  # CoinXchange
    0.04,  # LuckyBet
]
# Amount/risk profiles for high-risk categories (index into _MERCHANTS).
_HIGH_RISK_INDEX = {8, 9}  # crypto, gambling


def generate_synthetic_transaction() -> dict:
    """Create a realistic synthetic transaction for the simulator.

    The stream mirrors real UPI traffic: a large benign majority plus a small
    elevated-risk cohort (new devices, foreign geolocation, velocity bursts and
    high-risk merchants). This keeps the persisted analytics meaningful rather
    than uniformly noisy.
    """
    risky = random.random() < 0.12

    if risky:
        # Elevated-risk cohort: bias toward high-risk merchants.
        weights = _MERCHANT_WEIGHTS[:]
        for i in _HIGH_RISK_INDEX:
            weights[i] *= 4.0
        total = sum(weights)
        weights = [w / total for w in weights]
        merchant, category = random.choices(_MERCHANTS, weights=weights, k=1)[0]

        base_amount = random.lognormvariate(8.6, 1.1)
        if random.random() < 0.25:
            base_amount *= 3.0
        amount = round(min(base_amount, 900000.0), 2)

        device_risk = round(random.betavariate(5, 2), 4)
        location_risk = round(random.betavariate(5, 2), 4)
        behavior = round(random.betavariate(2, 3), 4)
        velocity = float(random.randint(4, 14))
    else:
        # Benign majority: low-risk devices, ordinary amounts, low velocity.
        merchant, category = random.choices(
            _MERCHANTS, weights=_MERCHANT_WEIGHTS, k=1
        )[0]
        base_amount = random.lognormvariate(7.2, 1.05)
        if random.random() < 0.06:
            base_amount *= 4.0
        amount = round(min(base_amount, 500000.0), 2)

        device_risk = round(random.betavariate(2, 6), 4)
        location_risk = round(random.betavariate(2, 6), 4)
        behavior = round(random.betavariate(3, 2), 4)
        velocity = float(random.randint(0, 3))

    now = datetime.now(timezone.utc)
    return {
        "ts": now,
        "upi_id": f"user{random.randint(1000, 9999)}@upi",
        "merchant": merchant,
        "merchant_category": category,
        "amount": amount,
        "currency": "INR",
        "location": random.choice(_LOCATIONS),
        "device_id": f"dev-{random.randint(100000, 999999)}",
        "channel": random.choice(_CHANNELS),
        # Hour-of-day is recorded in IST -- the fraud desk's operating timezone.
        "hour": ist_hour(now),
        "device_risk_score": device_risk,
        "location_risk_score": location_risk,
        "user_behavior_score": behavior,
        "velocity_1h": velocity,
    }


# --------------------------------------------------------------------------- #
# Dataset-backed live replay.
#
# The blueprint is explicit that live UPI data is unavailable and the stream is
# *our own* simulation. So the background loop replays the labelled simulator
# log (``data/events.parquet``) instead of inventing fresh numbers: every event
# already carries the canonical prior-state feature contract, so the live feed
# is scored with exactly the vector the models were trained on.
# --------------------------------------------------------------------------- #
_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _f(value, default: float = 0.0) -> float:
    """Coerce a possibly-missing value to a finite float."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _row_to_payload(row: dict) -> dict:
    """Map a simulated event row onto the analysis/ingest payload shape.

    Canonical feature keys are passed through untouched so ``build_features``
    reproduces the training vector exactly; the legacy display keys
    (``upi_id`` / ``merchant`` / ``location`` / risk scores) are derived so the
    persisted row, the live feed and the SQL analytics all stay meaningful.
    """
    payload = dict(row)

    event_ts = row.get("ts")
    # Hour-of-day is stored in IST (the operator timezone) while timestamps stay
    # UTC, so the hour-of-day chart and the night-time rule align with the desk.
    event_hour = ist_hour(event_ts) if hasattr(event_ts, "hour") else None

    is_new_device = bool(row.get("is_new_device"))
    remote_access = bool(row.get("remote_access_app"))
    impossible = bool(row.get("impossible_travel"))
    ip_risk = _f(row.get("ip_risk"), 0.0)
    velocity = _f(row.get("payer_txn_count_1h"), 0.0)

    device_risk = min(1.0, 0.15 + 0.60 * float(is_new_device) + 0.25 * float(remote_access))
    location_risk = min(1.0, 0.40 * ip_risk + (0.60 if impossible else 0.0))
    behavior = max(0.0, 1.0 - min(1.0, velocity / 10.0))

    payload.update(
        {
            # "now" keeps the live feed and the rolling-window analytics live;
            # the original event hour is preserved for the hour-of-day chart.
            "ts": datetime.now(timezone.utc),
            "upi_id": row.get("payer_upi"),
            "merchant": row.get("payee_upi"),
            "merchant_category": row.get("payee_type"),
            "currency": "INR",
            "location": str(row.get("state") or "Unknown"),
            "device_id": row.get("device_id"),
            "channel": row.get("channel"),
            "hour": event_hour,
            # Ground-truth simulator label (1 = fraud). Carried through so the
            # persisted ``is_fraud`` reflects the real label rather than being
            # derived from the model's own risk score (which would be circular).
            "fraud_label": int(row.get("label") or 0),
            "device_risk_score": round(device_risk, 4),
            "location_risk_score": round(location_risk, 4),
            "user_behavior_score": round(behavior, 4),
            "velocity_1h": round(velocity, 4),
        }
    )
    return payload


class DatasetReplayer:
    """Samples the simulated event log uniformly at random.

    The Parquet frame is kept in memory once and rows are materialised lazily,
    so a half-million-event log does not balloon into a list of dicts.

    Sampling *uniformly* (rather than walking the log in time order) matters for
    the analytics: the log is fraud- and new-device-clustered over time, so a
    contiguous slice made any short rolling window wildly unrepresentative (a
    60-minute window could show a 4% fraud rate and a 15% hold rate against a
    true 0.8% base rate). A uniform draw makes every window reflect the true
    population, which keeps the summary cards, alert queue and drift honest.
    """

    def __init__(self) -> None:
        self._frame = self._load()
        self._size = 0 if self._frame is None else len(self._frame)

    @staticmethod
    def _load():
        path = _DATA_DIR / "events.parquet"
        if not path.exists():
            logger.warning("No simulator dataset at %s; using synthetic fallback", path)
            return None
        try:
            import pandas as pd

            frame = pd.read_parquet(path)
        except Exception:  # noqa: BLE001 - replay is best-effort
            logger.exception("Could not read %s; using synthetic fallback", path)
            return None
        return frame.reset_index(drop=True)

    def available(self) -> bool:
        return self._size > 0

    def next_payload(self) -> dict | None:
        """Return a uniformly-sampled event mapped to an analysis payload."""
        if not self._size:
            return None
        row = self._frame.iloc[random.randrange(self._size)].to_dict()
        return _row_to_payload(row)


def process_transaction(app, data: dict) -> dict:
    """Score + persist a transaction through the shared pipeline.

    Returns the serialized transaction payload ready for broadcasting.
    """
    settings = app.state.settings
    registry = app.state.registry
    with session_scope() as db:
        rules = get_enabled_rules(db)
        indicators = active_indicators(db)
        analysis = analyze_transaction(registry, settings, rules, data, indicators)
        row = Transaction.from_analysis(data, analysis)
        db.add(row)
        alert = build_alert_for_transaction(row)
        if alert is not None:
            db.add(alert)
        db.flush()
        payload = TransactionDetail.model_validate(row).model_dump(mode="json")
    return payload


def _compute_overview_snapshot(app) -> dict:
    """Compute a rolling metrics snapshot (runs in a worker thread)."""
    from .routers.metrics import compute_overview  # local import avoids cycle

    with session_scope() as db:
        return compute_overview(db, app.state.settings)


async def simulation_loop(app) -> None:
    """Background task: emit synthetic transactions and metrics snapshots."""
    manager: ConnectionManager = app.state.manager
    interval = app.state.settings.sim_interval_s
    replayer = DatasetReplayer()
    source = "dataset replay" if replayer.available() else "synthetic generator"
    tick = 0
    logger.info("Simulation loop started (source=%s, interval=%.2fs)", source, interval)
    while True:
        try:
            data = replayer.next_payload() if replayer.available() else None
            if data is None:
                data = generate_synthetic_transaction()
            # Scoring is CPU-bound (model inference + SHAP). Run it in a worker
            # thread so it never blocks the event loop -- otherwise every tick
            # stalls all HTTP requests and WebSocket broadcasts, which is what
            # made switching between sections feel sluggish.
            payload = await asyncio.to_thread(process_transaction, app, data)
            await manager.broadcast({"type": "transaction", "data": payload})

            tick += 1
            if tick % 4 == 0:
                overview = await asyncio.to_thread(_compute_overview_snapshot, app)
                await manager.broadcast({"type": "metrics", "data": overview})
        except asyncio.CancelledError:
            logger.info("Simulation loop cancelled")
            raise
        except Exception:  # noqa: BLE001 - keep the loop alive
            logger.exception("Simulation tick failed")
        await asyncio.sleep(interval)
