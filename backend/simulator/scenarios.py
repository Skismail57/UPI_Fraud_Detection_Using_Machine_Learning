"""Scripted scam archetypes.

Each function turns a victim (and, for rings, a set of mule accounts) into a
short burst of *raw* payment intents. Raw intents carry only what the scam
itself dictates (amount, counterparty, channel, and scam-specific flags such as
an active call or a SIM change); the engine fills in device/location context and
snapshots the payer/payee prior state so no feature ever sees the future.

The five archetypes mirror the blueprint's scam table:

===============  =============================================================
Archetype        Strongest signals
===============  =============================================================
impersonation    new payee, unusually large amount, long active call, repeats
qr_scam          first-time QR payee, payee name mismatch, young account
collect_request  unknown requester, misleading note, rapid approval
sim_swap         new device + recent SIM change + PIN reset + large transfers
mule             many unrelated senders, fast outflow, low balance retained
===============  =============================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from .config import SimConfig

# Notes attackers use to disguise a debit as income/refund.
COLLECT_NOTES = (
    "Refund processing",
    "Cashback credit",
    "Reward reversal",
    "Loan disbursal",
    "Salary credit",
    "Prize money",
    "Payment received",
)
# Notes an impersonator uses to pressure the victim.
IMPERSONATION_NOTES = (
    "KYC verification",
    "Penalty payment",
    "Verification deposit",
    "Settlement",
    "Customs clearance",
)


@dataclass
class ScenarioEvent:
    """A raw payment intent emitted by a scam archetype."""

    offset_s: float          # seconds after the case start
    payer_idx: int           # positional index into the users frame
    payee_kind: str          # "user" | "merchant"
    payee_idx: int           # positional index into the matching frame
    amount: float
    channel: str
    scenario: str
    is_fraud: bool = True
    device_id: str | None = None      # override (used by sim_swap)
    is_new_device: bool | None = None
    sim_change_days: int | None = None
    pin_reset_days: int | None = None
    failed_pin_attempts: int = 0
    remote_access_app: bool = False
    active_call: bool = False
    active_call_seconds: int = 0
    note: str = ""
    payee_name_mismatch: bool = False
    city_idx_override: int | None = None
    lat_override: float | None = None
    lon_override: float | None = None
    meta: dict = field(default_factory=dict)


def _victim_indices(users: pd.DataFrame, rng: np.random.Generator, n: int) -> np.ndarray:
    """Pick n distinct payer indices (any non-mule user may be a victim)."""
    return rng.choice(len(users), size=n, replace=False)


def _young_payee_users(users: pd.DataFrame, rng: np.random.Generator, n: int) -> np.ndarray:
    """Pick payee user indices biased toward young accounts (fraud mules)."""
    ages = users["account_age_days"].to_numpy()
    weights = np.clip(1.0 + (90.0 - ages) / 90.0, 0.05, None)
    weights = weights / weights.sum()
    return rng.choice(len(users), size=n, replace=True, p=weights)


def _risky_merchants(merchants: pd.DataFrame, rng: np.random.Generator, n: int) -> np.ndarray:
    """Pick merchant indices biased toward high-risk categories."""
    high = merchants["high_risk"].to_numpy()
    weights = np.where(high, 6.0, 1.0)
    weights = weights / weights.sum()
    return rng.choice(len(merchants), size=n, replace=True, p=weights)


def impersonation_case(
    users: pd.DataFrame, merchants: pd.DataFrame, cfg: SimConfig,
    rng: np.random.Generator, start: datetime,
) -> list[ScenarioEvent]:
    """Victim is pressured by a fake officer and pays the 'officer' repeatedly."""
    victim = int(_victim_indices(users, rng, 1)[0])
    payee = int(_young_payee_users(users, rng, 1)[0])
    while payee == victim:
        payee = int(_young_payee_users(users, rng, 1)[0])

    base = float(np.exp(users.at[victim, "mean_log_amount"]))
    repeats = int(rng.integers(2, 5))
    note = IMPERSONATION_NOTES[int(rng.integers(len(IMPERSONATION_NOTES)))]
    call_seconds = int(rng.integers(600, 4200))

    events: list[ScenarioEvent] = []
    offset = 0.0
    for _ in range(repeats):
        amount = float(np.clip(base * rng.uniform(8, 45), 15_000, 499_000))
        events.append(
            ScenarioEvent(
                offset_s=offset,
                payer_idx=victim,
                payee_kind="user",
                payee_idx=payee,
                amount=round(amount, 2),
                channel="UPI_ID",
                scenario="impersonation",
                active_call=True,
                active_call_seconds=call_seconds,
                note=note,
                meta={"repeat_index": len(events)},
            )
        )
        offset += float(rng.integers(120, 900))
    return events


def qr_scam_case(
    users: pd.DataFrame, merchants: pd.DataFrame, cfg: SimConfig,
    rng: np.random.Generator, start: datetime,
) -> list[ScenarioEvent]:
    """Fake QR / 'scan to receive money': victim pays a stranger via QR."""
    victim = int(_victim_indices(users, rng, 1)[0])
    # Mostly a young merchant shell; sometimes a young user account.
    if rng.random() < 0.6:
        payee_kind = "merchant"
        payee = int(_risky_merchants(merchants, rng, 1)[0])
    else:
        payee_kind = "user"
        payee = int(_young_payee_users(users, rng, 1)[0])

    base = float(np.exp(users.at[victim, "mean_log_amount"]))
    amount = float(np.clip(base * rng.uniform(3, 18), 2_000, 250_000))
    return [
        ScenarioEvent(
            offset_s=0.0,
            payer_idx=victim,
            payee_kind=payee_kind,
            payee_idx=payee,
            amount=round(amount, 2),
            channel="QR",
            scenario="qr_scam",
            payee_name_mismatch=bool(rng.random() < 0.75),
            note="",
        )
    ]


def collect_request_case(
    users: pd.DataFrame, merchants: pd.DataFrame, cfg: SimConfig,
    rng: np.random.Generator, start: datetime,
) -> list[ScenarioEvent]:
    """Disguised debit: victim approves a collect request from an unknown payee."""
    victim = int(_victim_indices(users, rng, 1)[0])
    payee = int(_risky_merchants(merchants, rng, 1)[0])
    base = float(np.exp(users.at[victim, "mean_log_amount"]))
    amount = float(np.clip(base * rng.uniform(4, 20), 3_000, 300_000))
    note = COLLECT_NOTES[int(rng.integers(len(COLLECT_NOTES)))]
    # Rapid approval: the request is honoured within seconds.
    return [
        ScenarioEvent(
            offset_s=float(rng.integers(1, 20)),
            payer_idx=victim,
            payee_kind="merchant",
            payee_idx=payee,
            amount=round(amount, 2),
            channel="COLLECT",
            scenario="collect_request",
            note=note,
            meta={"approval_delay_s": float(rng.integers(1, 15))},
        )
    ]


def sim_swap_case(
    users: pd.DataFrame, merchants: pd.DataFrame, cfg: SimConfig,
    rng: np.random.Generator, start: datetime,
) -> list[ScenarioEvent]:
    """Device takeover: new device, fresh SIM swap and PIN reset, then big transfers."""
    victim = int(_victim_indices(users, rng, 1)[0])
    payee = int(_young_payee_users(users, rng, 1)[0])
    while payee == victim:
        payee = int(_young_payee_users(users, rng, 1)[0])

    base = float(np.exp(users.at[victim, "mean_log_amount"]))
    new_device = f"DEV-SWAP-{int(rng.integers(1, 9_999_999)):07d}"
    sim_days = int(rng.integers(0, 3))
    pin_days = int(rng.integers(0, 2))
    repeats = int(rng.integers(2, 5))

    events: list[ScenarioEvent] = []
    offset = 0.0
    for _ in range(repeats):
        amount = float(np.clip(base * rng.uniform(10, 40), 20_000, 499_000))
        events.append(
            ScenarioEvent(
                offset_s=offset,
                payer_idx=victim,
                payee_kind="user",
                payee_idx=payee,
                amount=round(amount, 2),
                channel="INTENT",
                scenario="sim_swap",
                device_id=new_device,
                is_new_device=True,
                sim_change_days=sim_days,
                pin_reset_days=pin_days,
                failed_pin_attempts=int(rng.integers(1, 4)),
                remote_access_app=bool(rng.random() < 0.4),
                meta={"repeat_index": len(events)},
            )
        )
        offset += float(rng.integers(60, 420))
    return events


def mule_case(
    users: pd.DataFrame, merchants: pd.DataFrame, cfg: SimConfig,
    rng: np.random.Generator, ring: list[str], uid_to_idx: dict[str, int],
    start: datetime,
) -> list[ScenarioEvent]:
    """Money-mule ring: several unrelated senders funnel into one collector.

    The collector then forwards quickly. We emit the *inbound* leg (victims
    paying the ring) here; the forward leg is emitted as ordinary-looking
    outbound events that the graph features will link via fan-in/fan-out.
    """
    collector_id = ring[0]
    collector = uid_to_idx[collector_id]
    senders = _victim_indices(users, rng, int(rng.integers(3, 7)))

    events: list[ScenarioEvent] = []
    offset = 0.0
    inbound_total = 0.0
    for sender in senders:
        if int(sender) == collector:
            continue
        base = float(np.exp(users.at[int(sender), "mean_log_amount"]))
        amount = float(np.clip(base * rng.uniform(2, 12), 2_000, 200_000))
        inbound_total += amount
        events.append(
            ScenarioEvent(
                offset_s=offset,
                payer_idx=int(sender),
                payee_kind="user",
                payee_idx=collector,
                amount=round(amount, 2),
                channel="UPI_ID",
                scenario="mule",
                note="",
                meta={"ring_collector": collector_id, "leg": "inbound"},
            )
        )
        offset += float(rng.integers(30, 300))

    # Forwarding leg: the collector pushes most of the money onward, fast,
    # to another ring member -- the signature of a mule account.
    hops = [m for m in ring[1:] if m != collector_id]
    if hops:
        forward_to = uid_to_idx[hops[0]]
        n_forwards = int(rng.integers(1, 3))
        keep_fraction = float(rng.uniform(0.05, 0.2))  # low balance retained
        forward_total = inbound_total * (1.0 - keep_fraction)
        for k in range(n_forwards):
            amount = forward_total / n_forwards
            events.append(
                ScenarioEvent(
                    offset_s=offset + float(rng.integers(60, 900)),
                    payer_idx=collector,
                    payee_kind="user",
                    payee_idx=forward_to,
                    amount=round(amount, 2),
                    channel="UPI_ID",
                    scenario="mule",
                    note="",
                    meta={"ring_collector": collector_id, "leg": "forward"},
                )
            )
    return events


def make_case(
    scenario: str, users: pd.DataFrame, merchants: pd.DataFrame, cfg: SimConfig,
    rng: np.random.Generator, start: datetime,
    ring: list[str] | None = None, uid_to_idx: dict[str, int] | None = None,
) -> list[ScenarioEvent]:
    """Dispatch to the generator for ``scenario``."""
    if scenario == "impersonation":
        return impersonation_case(users, merchants, cfg, rng, start)
    if scenario == "qr_scam":
        return qr_scam_case(users, merchants, cfg, rng, start)
    if scenario == "collect_request":
        return collect_request_case(users, merchants, cfg, rng, start)
    if scenario == "sim_swap":
        return sim_swap_case(users, merchants, cfg, rng, start)
    if scenario == "mule":
        if ring is None or uid_to_idx is None:
            raise ValueError("mule scenario requires a ring and uid index")
        return mule_case(users, merchants, cfg, rng, ring, uid_to_idx, start)
    raise ValueError(f"unknown scenario {scenario!r}")
