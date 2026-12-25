"""Synthetic UPI payment simulator.

Live UPI transaction data is private banking data and is not publicly available
to student/independent projects. This package therefore *generates* a realistic
labelled stream and says so plainly. Every identifier is fictional and lives
under the fictional PSP/app name :data:`simulator.config.APP_NAME`; no real UPI
PIN, OTP or bank detail is ever produced.

The simulator models a population of payers, merchants and devices with daily
habits, then injects a small (<1%) labelled fraud cohort built from the five
scam archetypes in the project blueprint. One archetype is deliberately held out
of model training so we can measure detection of *unseen* fraud.
"""

from .config import APP_NAME, SimConfig, SCENARIOS, HELD_OUT_DEFAULT
from .engine import SimulationEngine, SimulationResult

__all__ = [
    "APP_NAME",
    "SimConfig",
    "SCENARIOS",
    "HELD_OUT_DEFAULT",
    "SimulationEngine",
    "SimulationResult",
]
