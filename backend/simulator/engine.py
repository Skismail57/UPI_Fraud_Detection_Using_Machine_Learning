"""Simulation engine.

The engine runs in two phases so that the numeric features attached to every
payment are strictly *prior-state*:

1. **Intent phase** -- genuine payments (from each payer's daily habit) and
   scripted fraud bursts are generated as raw intents and given timestamps.
2. **Finalisation phase** -- all intents are sorted by time and replayed through
   a single pass over :class:`LiveState`. For each payment we *snapshot* the
   rolling counters (velocities, unique payers, fan-in/out, dwell time, links to
   confirmed-fraud accounts, ...) **before** updating them.

That ordering is exactly how the production pipeline works: a stream processor
keeps per-account counters in a feature store, and the scoring service reads the
counters as they stood *before* the current payment. No feature can therefore
see the future -- the leakage that produces unrealistic 99.9% results.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from .config import APP_NAME, SCENARIOS, SimConfig
from .population import Population, build_population
from .scenarios import ScenarioEvent, make_case

_WINDOW_24H = 86_400.0
_CHANNEL_WEIGHTS: tuple[tuple[str, float], ...] = (
    ("QR", 0.34),
    ("UPI_ID", 0.34),
    ("INTENT", 0.20),
    ("COLLECT", 0.12),
)
_CATEGORY_AMOUNT_MULT: dict[str, float] = {
    "grocery": 0.5, "food": 0.45, "fuel": 1.4, "retail": 1.2, "utilities": 1.6,
    "travel": 3.2, "electronics": 3.8, "gaming": 0.9, "crypto": 4.5,
    "gambling": 2.2, "forex": 5.0,
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlam / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


@dataclass
class _Acct:
    """Rolling per-account state (the in-memory feature store)."""

    ts: list[float] = field(default_factory=list)
    amt: list[float] = field(default_factory=list)
    in_ts: list[float] = field(default_factory=list)
    out_ts: list[float] = field(default_factory=list)
    payers_24h: dict[str, float] = field(default_factory=dict)
    known_payees: set[str] = field(default_factory=set)
    devices: set[str] = field(default_factory=set)
    total_sum: float = 0.0
    total_count: int = 0
    complaints: int = 0
    last_in_ts: float | None = None
    last_dwell: float | None = None

    def prune(self, now: float) -> None:
        cutoff = now - _WINDOW_24H
        while self.ts and self.ts[0] < cutoff:
            self.ts.pop(0)
            self.amt.pop(0)
        while self.in_ts and self.in_ts[0] < cutoff:
            self.in_ts.pop(0)
        while self.out_ts and self.out_ts[0] < cutoff:
            self.out_ts.pop(0)
        for payer, seen in list(self.payers_24h.items()):
            if seen < cutoff:
                del self.payers_24h[payer]


class LiveState:
    """Holds per-account rolling counters and turns them into features."""

    def __init__(self) -> None:
        self.accounts: dict[str, _Acct] = {}
        self.connections: dict[str, set[str]] = {}
        self.flagged: set[str] = set()
        self._flag_queue: list[tuple[float, str]] = []

    def acct(self, key: str) -> _Acct:
        a = self.accounts.get(key)
        if a is None:
            a = _Acct()
            self.accounts[key] = a
        return a

    def activate_flags(self, now: float) -> None:
        while self._flag_queue and self._flag_queue[0][0] <= now:
            _, key = self._flag_queue.pop(0)
            self.flagged.add(key)

    def flag_later(self, key: str, at: float) -> None:
        """Mark ``key`` as confirmed fraud once analyst feedback arrives (delayed)."""
        if key not in self.flagged:
            self._flag_queue.append((at, key))
            self._flag_queue.sort(key=lambda x: x[0])

    def snapshot(self, payer: str, payee: str, ts: float) -> dict:
        """Feature values for a payment, computed from state *before* it."""
        p = self.acct(payer)
        q = self.acct(payee)
        p.prune(ts)
        q.prune(ts)

        c1m = sum(1 for t in p.ts if t >= ts - 60.0)
        c1h = sum(1 for t in p.ts if t >= ts - 3600.0)
        c24h = len(p.ts)
        v1h = sum(a for t, a in zip(p.ts, p.amt) if t >= ts - 3600.0)
        v24h = sum(p.amt)

        avg = (p.total_sum / p.total_count) if p.total_count > 0 else 0.0

        return {
            "payer_txn_count_1m": c1m,
            "payer_txn_count_1h": c1h,
            "payer_txn_count_24h": c24h,
            "payer_value_1h": round(v1h, 2),
            "payer_value_24h": round(v24h, 2),
            "payer_avg_amount_prior": round(avg, 2),
            "payer_has_history": p.total_count > 0,
            "payer_seconds_since_last": (
                round(ts - p.ts[-1], 1) if p.ts else None
            ),
            "payer_known_devices": len(p.devices),
            "payer_unique_payees": len(p.known_payees),
            "payer_is_first_payee": payee not in p.known_payees,
            "payee_unique_payers_24h": len(q.payers_24h),
            "payee_fan_in_24h": len(q.in_ts),
            "payee_fan_out_24h": len(q.out_ts),
            "payee_dwell_time_s": (
                round(q.last_dwell, 1) if q.last_dwell is not None else None
            ),
            "payee_prior_complaints": q.complaints,
            "payee_links_to_fraud": len(self.connections.get(payee, set()) & self.flagged),
        }

    def update(self, payer: str, payee: str, ts: float, amount: float) -> None:
        p = self.acct(payer)
        q = self.acct(payee)
        p.ts.append(ts)
        p.amt.append(amount)
        p.total_sum += amount
        p.total_count += 1
        p.known_payees.add(payee)
        p.out_ts.append(ts)
        q.in_ts.append(ts)
        q.payers_24h[payer] = ts
        if q.last_in_ts is not None and q.last_in_ts < ts:
            # Money that moved in and straight back out has a short dwell time.
            if q.out_ts and q.out_ts[-1] > q.last_in_ts:
                q.last_dwell = q.out_ts[-1] - q.last_in_ts
        q.last_in_ts = ts
        self.connections.setdefault(payer, set()).add(payee)
        self.connections.setdefault(payee, set()).add(payer)


@dataclass
class SimulationResult:
    """Output of one simulation run."""

    events: pd.DataFrame
    users: pd.DataFrame
    merchants: pd.DataFrame
    mule_rings: list[list[str]]
    config: SimConfig

    def summary(self) -> dict:
        total = len(self.events)
        fraud = int(self.events["label"].sum())
        by_scenario = (
            self.events.loc[self.events["label"] == 1, "scenario"]
            .value_counts()
            .to_dict()
        )
        return {
            "events": total,
            "users": len(self.users),
            "merchants": len(self.merchants),
            "fraud_events": fraud,
            "fraud_rate": round(fraud / total, 5) if total else 0.0,
            "by_scenario": by_scenario,
            "held_out": self.config.holdout_scenario,
            "days": self.config.days,
        }


class SimulationEngine:
    """Generates a labelled, leakage-safe UPI payment stream."""

    def __init__(self, cfg: SimConfig, population: Population | None = None) -> None:
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed + 7)
        self.pop = population or build_population(cfg)
        self.users = self.pop.users
        self.merchants = self.pop.merchants
        self.uid_to_idx = {u: i for i, u in enumerate(self.users["user_id"])}
        self._user_age = dict(zip(self.users["user_id"], self.users["account_age_days"]))
        self._merchant_age = dict(
            zip(self.merchants["merchant_id"], self.merchants["account_age_days"])
        )
        # Pre-extracted column arrays: positional lookups are orders of magnitude
        # faster than ``DataFrame.at`` and dominate the generation hot loop.
        self._u = {col: self.users[col].to_numpy() for col in self.users.columns}
        self._m = {col: self.merchants[col].to_numpy() for col in self.merchants.columns}
        self.start = datetime.fromisoformat(cfg.start)

    # ------------------------------------------------------------------ #
    # Phase 1: raw intents
    # ------------------------------------------------------------------ #
    def _genuine_intents_for_day(self, day: int) -> list[dict]:
        rng = self.rng
        users = self.users
        merchants = self.merchants
        day_start = self.start + timedelta(days=day)
        base_epoch = day_start.timestamp()

        out: list[dict] = []
        n_tx = rng.poisson(users["daily_rate"].to_numpy())
        rates = users["active_start_hour"].to_numpy()
        ends = users["active_end_hour"].to_numpy()
        mean_log = users["mean_log_amount"].to_numpy()
        sd_log = users["sd_log_amount"].to_numpy()

        for idx in np.nonzero(n_tx)[0]:
            for _ in range(int(n_tx[idx])):
                # Time of day within the user's active window (occasional outliers).
                start_h, end_h = int(rates[idx]), int(ends[idx])
                if rng.random() < 0.06:  # rare off-hours activity
                    hour = int(rng.integers(0, 24))
                else:
                    hour = int(rng.integers(start_h, max(start_h + 1, end_h)))
                minute = int(rng.integers(0, 60))
                second = int(rng.integers(0, 60))
                ts = base_epoch + hour * 3600 + minute * 60 + second

                is_merchant = rng.random() < 0.7
                if is_merchant:
                    midx = int(rng.integers(len(merchants)))
                    payee_key = self._m["merchant_id"][midx]
                    payee_upi = self._m["upi_id"][midx]
                    payee_type = "merchant"
                    category = self._m["category"][midx]
                    mult = _CATEGORY_AMOUNT_MULT.get(category, 1.0)
                    channel = self._sample_channel(prefer_collect=True)
                else:
                    uidx = int(rng.integers(len(users)))
                    if uidx == int(idx):
                        uidx = (uidx + 1) % len(users)
                    payee_key = self._u["user_id"][uidx]
                    payee_upi = self._u["upi_id"][uidx]
                    payee_type = "user"
                    mult = 1.6
                    channel = self._sample_channel(prefer_collect=False)

                amount = float(np.exp(rng.normal(mean_log[idx], sd_log[idx])) * mult)
                amount = float(np.clip(round(amount, 2), 5.0, 500_000.0))

                out.append(
                    {
                        "ts": ts,
                        "payer_idx": int(idx),
                        "payee_kind": payee_type,
                        "payee_key": payee_key,
                        "payee_upi": payee_upi,
                        "amount": amount,
                        "channel": channel,
                        "scenario": None,
                        "label": 0,
                    }
                )
        return out

    def _sample_channel(self, prefer_collect: bool) -> str:
        names = [c[0] for c in _CHANNEL_WEIGHTS]
        weights = np.array([c[1] for c in _CHANNEL_WEIGHTS])
        if prefer_collect:
            weights = weights.copy()
            weights[names.index("COLLECT")] *= 1.6
        weights = weights / weights.sum()
        return str(self.rng.choice(names, p=weights))

    def _fraud_intents_for_day(self, day: int, target_events: int) -> list[dict]:
        rng = self.rng
        names = list(SCENARIOS)
        weights = np.array([self.cfg.scenario_weights[n] for n in names])
        weights = weights / weights.sum()

        out: list[dict] = []
        day_start = self.start + timedelta(days=day)
        attempts = 0
        while len(out) < target_events and attempts < target_events * 8:
            attempts += 1
            scenario = str(rng.choice(names, p=weights))
            ring = None
            if scenario == "mule" and self.pop.mule_rings:
                ring = self.pop.mule_rings[int(rng.integers(len(self.pop.mule_rings)))]
            # Spread cases across the day.
            case_start = day_start + timedelta(seconds=float(rng.integers(0, 86_400)))
            events: list[ScenarioEvent] = make_case(
                scenario, self.users, self.merchants, self.cfg, rng,
                case_start, ring=ring, uid_to_idx=self.uid_to_idx,
            )
            for ev in events:
                out.append(
                    {
                        "ts": case_start.timestamp() + ev.offset_s,
                        "payer_idx": ev.payer_idx,
                        "payee_kind": ev.payee_kind,
                        "payee_key": (
                            self._u["user_id"][ev.payee_idx]
                            if ev.payee_kind == "user"
                            else self._m["merchant_id"][ev.payee_idx]
                        ),
                        "payee_upi": (
                            self._u["upi_id"][ev.payee_idx]
                            if ev.payee_kind == "user"
                            else self._m["upi_id"][ev.payee_idx]
                        ),
                        "amount": ev.amount,
                        "channel": ev.channel,
                        "scenario": ev.scenario,
                        "label": 1,
                        "_scenario_event": ev,
                    }
                )
        return out

    # ------------------------------------------------------------------ #
    # Phase 2: finalise with prior-state features
    # ------------------------------------------------------------------ #
    def _finalise(self, intents: list[dict]) -> pd.DataFrame:
        intents.sort(key=lambda e: e["ts"])
        state = LiveState()
        users = self.users
        merchants = self.merchants
        rng = self.rng

        rows: list[dict] = []
        last_loc: dict[str, tuple[float, float, float]] = {}

        for i, ev in enumerate(intents):
            ts = float(ev["ts"])
            state.activate_flags(ts)

            payer_idx = ev["payer_idx"]
            payer = self._u["user_id"][payer_idx]
            payee = ev["payee_key"]
            is_fraud = ev["label"] == 1
            scen: ScenarioEvent | None = ev.get("_scenario_event")

            # --- device & session
            if scen is not None and scen.device_id is not None:
                device_id = scen.device_id
                is_new_device = bool(scen.is_new_device)
            else:
                payer_devices = state.acct(payer).devices
                if not payer_devices or rng.random() < self.cfg.p_new_device:
                    device_id = f"DEV{i:08d}N"  # a genuinely new handset
                    is_new_device = True
                else:
                    device_id = self._u["device_id"][payer_idx]
                    is_new_device = device_id not in payer_devices

            # --- location
            lat = float(self._u["home_lat"][payer_idx])
            lon = float(self._u["home_lon"][payer_idx])
            is_new_city = False
            if scen is not None and scen.lat_override is not None:
                lat, lon = float(scen.lat_override), float(scen.lon_override)
            elif scen is None and rng.random() < 0.02:
                # Genuine travel: the payer pays from another city.
                j = int(rng.integers(len(merchants)))
                lat = float(self._m["lat"][j])
                lon = float(self._m["lon"][j])
                is_new_city = True

            prev = last_loc.get(payer)
            if prev is None:
                distance_km = 0.0
                impossible_travel = False
            else:
                p_lat, p_lon, p_ts = prev
                distance_km = _haversine_km(p_lat, p_lon, lat, lon)
                dt_h = max((ts - p_ts) / 3600.0, 1e-4)
                impossible_travel = bool(distance_km > 300 and (distance_km / dt_h) > 900)
            if distance_km > 0:
                is_new_city = is_new_city or distance_km > 150

            # --- graph / prior-state snapshot
            snap = state.snapshot(payer, payee, ts)

            # --- ip risk (higher when context is off-nominal)
            ip_risk = float(np.clip(rng.beta(2, 6), 0, 1))
            if is_fraud:
                ip_risk = float(np.clip(rng.beta(4, 3), 0, 1))

            unusual_hour = not (
                self._u["active_start_hour"][payer_idx]
                <= datetime.fromtimestamp(ts, tz=timezone.utc).hour
                < self._u["active_end_hour"][payer_idx]
            )

            if ev["payee_kind"] == "merchant":
                payee_account_age = int(self._merchant_age.get(payee, 0))
            else:
                payee_account_age = int(self._user_age.get(payee, 0))

            amount = float(ev["amount"])
            avg_prior = float(snap["payer_avg_amount_prior"])
            amount_vs_avg = round(amount / avg_prior, 3) if avg_prior > 0 else None

            rows.append(
                {
                    "event_id": f"E{i:09d}",
                    "ts": datetime.fromtimestamp(ts, tz=timezone.utc),
                    "payer_id": payer,
                    "payer_upi": self._u["upi_id"][payer_idx],
                    "payee_id": payee,
                    "payee_upi": ev["payee_upi"],
                    "payee_type": ev["payee_kind"],
                    "amount": amount,
                    "channel": ev["channel"],
                    "city": str(self._u["city"][payer_idx]),
                    "state": str(self._u["state"][payer_idx]),
                    "lat": lat,
                    "lon": lon,
                    "device_id": device_id,
                    "is_new_device": is_new_device,
                    "distance_from_last_km": round(distance_km, 2),
                    "impossible_travel": impossible_travel,
                    "is_new_city": is_new_city,
                    "ip_risk": round(ip_risk, 4),
                    "sim_change_days": scen.sim_change_days if scen else None,
                    "pin_reset_days": scen.pin_reset_days if scen else None,
                    "failed_pin_attempts": scen.failed_pin_attempts if scen else 0,
                    "remote_access_app": scen.remote_access_app if scen else False,
                    "active_call": scen.active_call if scen else False,
                    "active_call_seconds": scen.active_call_seconds if scen else 0,
                    "note": scen.note if scen else "",
                    "payee_name_mismatch": scen.payee_name_mismatch if scen else False,
                    "payee_account_age_days": payee_account_age,
                    "payer_unusual_hour": bool(unusual_hour),
                    "payer_amount_vs_avg": amount_vs_avg,
                    "label": int(ev["label"]),
                    "scenario": ev["scenario"],
                    **snap,
                }
            )

            # --- update state AFTER snapshotting
            state.update(payer, payee, ts, float(ev["amount"]))
            state.acct(payer).devices.add(device_id)
            last_loc[payer] = (lat, lon, ts)
            # Analyst feedback lags: confirm-fraud labels land ~1 day later.
            if is_fraud:
                state.flag_later(payee, ts + 86_400.0)
                state.acct(payee).complaints += 1

        df = pd.DataFrame(rows)
        df["amount"] = df["amount"].astype(float)
        df["label"] = df["label"].astype(int)
        return df

    # ------------------------------------------------------------------ #
    def run(self) -> SimulationResult:
        """Generate the full labelled stream."""
        cfg = self.cfg
        day_intents: list[list[dict]] = []
        for day in range(cfg.days):
            genuine = self._genuine_intents_for_day(day)
            # Fraud fraction is defined over *all* payments:
            # fraud / (genuine + fraud) = rate  ->  fraud = genuine * rate/(1-rate).
            target = int(round(len(genuine) * cfg.fraud_rate / (1.0 - cfg.fraud_rate)))
            fraud = self._fraud_intents_for_day(day, target)
            day_intents.append(genuine + fraud)

        all_intents = [e for day in day_intents for e in day]
        events = self._finalise(all_intents)
        return SimulationResult(
            events=events,
            users=self.users,
            merchants=self.merchants,
            mule_rings=self.pop.mule_rings,
            config=cfg,
        )
