"""Configuration for the synthetic UPI simulator.

All values are deliberately conservative and documented so a reviewer can see
exactly which assumptions drive the generated data.
"""

from __future__ import annotations

from dataclasses import dataclass

# Fictional payment service provider / app. Blueprint requires fictional names
# and made-up IDs such as ``user123@demo`` -- never real bank identifiers.
APP_NAME = "BharatPay"

# The five scam archetypes described in the blueprint.
SCENARIOS: tuple[str, ...] = (
    "impersonation",  # "digital arrest"/fake officer/KYC: new payee, large amount, long call
    "qr_scam",        # fake QR / "scan to receive": first-time QR payee, name mismatch
    "collect_request",  # disguised debit via collect request / payment link
    "sim_swap",       # device takeover: new device + SIM change + PIN reset
    "mule",           # money-mule receiving account: fan-in then fast fan-out
)

# Archetype held out of *training* to test detection of unseen fraud patterns.
HELD_OUT_DEFAULT = "qr_scam"


@dataclass(frozen=True)
class SimConfig:
    """Parameters controlling a simulation run.

    The defaults match the blueprint's target population (~10k users, ~1k
    merchants, sub-1% fraud) while staying small enough to train on a laptop.
    """

    seed: int = 42
    n_users: int = 10_000
    n_merchants: int = 1_000
    days: int = 28
    start: str = "2026-10-01T00:00:00+00:00"

    # Fraud injection: total fraction of events that are fraudulent. The
    # blueprint pins this below 1%; the split across archetypes is weighted.
    fraud_rate: float = 0.008

    # One archetype is withheld from training.
    holdout_scenario: str = HELD_OUT_DEFAULT

    # Fraud rings: mule accounts and their funnel size.
    n_mule_rings: int = 25
    mules_per_ring: int = 6

    # Population shape.
    p_new_device: float = 0.004      # chance a genuine payment uses a new device
    p_young_account: float = 0.18    # share of accounts younger than 90 days

    # Relative weight of each archetype among fraud events (user-facing share).
    scenario_weights: dict[str, float] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.scenario_weights is None:
            object.__setattr__(
                self,
                "scenario_weights",
                {
                    "impersonation": 0.30,
                    "qr_scam": 0.20,
                    "collect_request": 0.18,
                    "sim_swap": 0.17,
                    "mule": 0.15,
                },
            )
        if self.holdout_scenario not in SCENARIOS:
            raise ValueError(
                f"holdout_scenario must be one of {SCENARIOS}, got {self.holdout_scenario!r}"
            )

    @property
    def events_per_day(self) -> int:
        """Rough expected events per day (used for progress logging only)."""
        return int(self.n_users * 1.5)
