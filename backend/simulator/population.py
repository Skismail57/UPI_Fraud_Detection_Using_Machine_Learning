"""Population model: payers, merchants, devices and mule rings.

Everything here is fictional. Names come from small pools, IDs use the
``@demo`` handle, and locations are major Indian cities with published
coordinates (used only to compute travel distance between consecutive
payments).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import APP_NAME, SimConfig

# (city, state, latitude, longitude, weight) -- weights approximate the
# distribution of digital-payment activity, not population.
CITIES: tuple[tuple[str, str, float, float, float], ...] = (
    ("Mumbai", "Maharashtra", 19.0760, 72.8777, 0.115),
    ("Delhi", "Delhi", 28.6139, 77.2090, 0.105),
    ("Bengaluru", "Karnataka", 12.9716, 77.5946, 0.095),
    ("Hyderabad", "Telangana", 17.3850, 78.4867, 0.070),
    ("Chennai", "Tamil Nadu", 13.0827, 80.2707, 0.065),
    ("Kolkata", "West Bengal", 22.5726, 88.3639, 0.062),
    ("Pune", "Maharashtra", 18.5204, 73.8567, 0.058),
    ("Ahmedabad", "Gujarat", 23.0225, 72.5714, 0.052),
    ("Jaipur", "Rajasthan", 26.9124, 75.7873, 0.040),
    ("Surat", "Gujarat", 21.1702, 72.8311, 0.036),
    ("Lucknow", "Uttar Pradesh", 26.8467, 80.9462, 0.034),
    ("Kanpur", "Uttar Pradesh", 26.4499, 80.3319, 0.026),
    ("Nagpur", "Maharashtra", 21.1458, 79.0882, 0.026),
    ("Indore", "Madhya Pradesh", 22.7196, 75.8577, 0.025),
    ("Bhopal", "Madhya Pradesh", 23.2599, 77.4126, 0.021),
    ("Patna", "Bihar", 25.5941, 85.1376, 0.021),
    ("Kochi", "Kerala", 9.9312, 76.2673, 0.020),
    ("Guwahati", "Assam", 26.1445, 91.7362, 0.012),
    ("Bhubaneswar", "Odisha", 20.2961, 85.8245, 0.012),
    ("Raipur", "Chhattisgarh", 21.2514, 81.6296, 0.011),
)

MERCHANT_CATEGORIES: tuple[tuple[str, float, bool], ...] = (
    # (category, activity weight, high-risk)
    ("grocery", 0.20, False),
    ("food", 0.14, False),
    ("fuel", 0.11, False),
    ("retail", 0.13, False),
    ("utilities", 0.10, False),
    ("travel", 0.08, False),
    ("electronics", 0.09, False),
    ("gaming", 0.06, False),
    ("crypto", 0.035, True),
    ("gambling", 0.03, True),
    ("forex", 0.015, True),
)

_MERCHANT_PREFIX = (
    "Sri", "New", "City", "Metro", "Royal", "Star", "Prime", "Global", "Sunrise",
    "Nova", "Unity", "Ashoka", "Vishal", "Krishna", "Blue",
)
_MERCHANT_SUFFIX = {
    "grocery": ("Mart", "Kirana", "Fresh", "Stores"),
    "food": ("Cafe", "Kitchen", "Diner", "Bites"),
    "fuel": ("Fuel", "Petro", "Filling Station"),
    "retail": ("Retail", "Bazaar", "Emporium", "Depot"),
    "utilities": ("Power", "Utilities", "Gas Board", "Water Works"),
    "travel": ("Travels", "Tours", "Holidays", "Getaways"),
    "electronics": ("Electronics", "Gadgets", "Digitals"),
    "gaming": ("Play Zone", "Gaming", "Arena"),
    "crypto": ("Coin Exchange", "Crypto Desk", "BitHub"),
    "gambling": ("Lucky Bet", "Betting Club", "Card Hub"),
    "forex": ("Forex", "Money Change", "Currency Desk"),
}

_FIRST_NAMES = (
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan",
    "Krishna", "Ishaan", "Ananya", "Diya", "Aadhya", "Saanvi", "Anika", "Myra",
    "Riya", "Kavya", "Neha", "Pooja", "Rahul", "Rohit", "Manish", "Suresh",
    "Ramesh", "Lakshmi", "Meena", "Fatima", "Asha", "Deepa", "Nikhil", "Vikram",
    "Sneha", "Priya", "Amit", "Sandeep", "Farhan", "Zoya", "Karthik", "Divya",
)
_LAST_NAMES = (
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Iyer", "Gupta", "Singh",
    "Kumar", "Das", "Mukherjee", "Joshi", "Rao", "Menon", "Chauhan", "Bose",
    "Khan", "Ansari", "Pillai", "Shetty", "Naidu", "Yadav", "Mishra", "Bhat",
)

AGE_BANDS: tuple[str, ...] = ("young", "adult", "senior")
AGE_BAND_WEIGHTS: tuple[float, ...] = (0.34, 0.52, 0.14)
SEGMENTS: tuple[str, ...] = ("metro", "urban", "semi_urban", "rural")
SEGMENT_WEIGHTS: tuple[float, ...] = (0.22, 0.40, 0.26, 0.12)


@dataclass
class Population:
    """Immutable snapshot of the simulated population."""

    users: pd.DataFrame
    merchants: pd.DataFrame
    mule_rings: list[list[str]]

    @property
    def mule_ids(self) -> set[str]:
        return {m for ring in self.mule_rings for m in ring}


def _city_arrays() -> tuple[list[str], list[str], np.ndarray, np.ndarray, np.ndarray]:
    names = [c[0] for c in CITIES]
    states = [c[1] for c in CITIES]
    lat = np.array([c[2] for c in CITIES])
    lon = np.array([c[3] for c in CITIES])
    weights = np.array([c[4] for c in CITIES])
    return names, states, lat, lon, weights / weights.sum()


def build_users(cfg: SimConfig, rng: np.random.Generator) -> pd.DataFrame:
    """Generate the payer population with daily habits and spend profiles."""
    city_names, states, lat, lon, weights = _city_arrays()
    n = cfg.n_users

    city_idx = rng.choice(len(CITIES), size=n, p=weights)
    age_band = rng.choice(AGE_BANDS, size=n, p=AGE_BAND_WEIGHTS)
    segment = rng.choice(SEGMENTS, size=n, p=SEGMENT_WEIGHTS)

    # Account age: mostly mature, with a young-account tail that fraud favours.
    young = rng.random(n) < cfg.p_young_account
    account_age_days = np.where(
        young,
        rng.integers(1, 90, size=n),
        rng.integers(120, 2200, size=n),
    )

    # Spend profile (log-normal): median ~₹450, long right tail.
    mean_log = rng.normal(6.1, 0.55, size=n)          # ~₹450 median
    sd_log = np.clip(rng.normal(0.9, 0.25, size=n), 0.35, 1.8)

    # Active hours: mornings + evenings, later for the young band.
    base_start = rng.choice([7, 8, 9, 10], size=n)
    base_start = np.where(age_band == "young", base_start + 2, base_start)
    active_start = np.clip(base_start, 5, 13)
    active_end = np.clip(active_start + rng.integers(9, 15, size=n), 15, 24)

    # Daily transaction habit (Poisson mean), correlated with segment.
    seg_rate = pd.Series(segment).map(
        {"metro": 2.1, "urban": 1.6, "semi_urban": 1.1, "rural": 0.8}
    ).to_numpy()
    daily_rate = np.clip(rng.poisson(seg_rate).astype(float) + rng.random(n), 0.2, 6.0)

    first = rng.choice(_FIRST_NAMES, size=n)
    last = rng.choice(_LAST_NAMES, size=n)

    return pd.DataFrame(
        {
            "user_id": [f"U{i:06d}" for i in range(1, n + 1)],
            "upi_id": [f"u{i:06d}@{APP_NAME.lower()}" for i in range(1, n + 1)],
            "name": [f"{f} {l}" for f, l in zip(first, last)],
            "age_band": age_band,
            "segment": segment,
            "city_idx": city_idx,
            "city": [city_names[i] for i in city_idx],
            "state": [states[i] for i in city_idx],
            "home_lat": lat[city_idx],
            "home_lon": lon[city_idx],
            "account_age_days": account_age_days,
            "device_id": [f"DEV{i:08d}" for i in range(1, n + 1)],
            "mean_log_amount": mean_log,
            "sd_log_amount": sd_log,
            "active_start_hour": active_start,
            "active_end_hour": active_end,
            "daily_rate": daily_rate,
            "is_mule": False,
        }
    )


def build_merchants(cfg: SimConfig, rng: np.random.Generator) -> pd.DataFrame:
    """Generate the merchant population."""
    _, states, lat, lon, weights = _city_arrays()
    n = cfg.n_merchants

    cat_names = [c[0] for c in MERCHANT_CATEGORIES]
    cat_weights = np.array([c[1] for c in MERCHANT_CATEGORIES])
    cat_weights = cat_weights / cat_weights.sum()
    high_risk = {c[0]: c[2] for c in MERCHANT_CATEGORIES}

    category = rng.choice(cat_names, size=n, p=cat_weights)
    city_idx = rng.choice(len(CITIES), size=n, p=weights)

    names = []
    for cat in category:
        prefix = rng.choice(_MERCHANT_PREFIX)
        suffix = rng.choice(_MERCHANT_SUFFIX[cat])
        names.append(f"{prefix} {suffix}")

    account_age_days = rng.integers(10, 1800, size=n)
    # High-risk categories skew young (recently registered shells).
    young = np.isin(category, ["crypto", "gambling", "forex"]) & (rng.random(n) < 0.5)
    account_age_days = np.where(young, rng.integers(1, 60, size=n), account_age_days)

    return pd.DataFrame(
        {
            "merchant_id": [f"M{i:06d}" for i in range(1, n + 1)],
            "upi_id": [f"m{i:06d}@{APP_NAME.lower()}" for i in range(1, n + 1)],
            "name": names,
            "category": category,
            "high_risk": [high_risk[c] for c in category],
            "city_idx": city_idx,
            "state": [states[i] for i in city_idx],
            "lat": lat[city_idx],
            "lon": lon[city_idx],
            "account_age_days": account_age_days,
        }
    )


def build_mule_rings(cfg: SimConfig, users: pd.DataFrame, rng: np.random.Generator) -> list[list[str]]:
    """Designate mule rings: each ring is a collector plus funnel accounts.

    A ring's accounts receive money from many unrelated senders and forward it
    quickly -- the pattern the mule archetype reproduces at event level.
    """
    user_ids = users["user_id"].to_numpy()
    n_available = len(user_ids)
    need = cfg.n_mule_rings * cfg.mules_per_ring
    if need >= n_available:  # guard against tiny populations
        need = max(cfg.mules_per_ring, n_available // 4)
    chosen = rng.choice(user_ids, size=min(need, n_available), replace=False)

    rings: list[list[str]] = []
    cursor = 0
    for _ in range(cfg.n_mule_rings):
        ring = list(chosen[cursor : cursor + cfg.mules_per_ring])
        cursor += cfg.mules_per_ring
        if len(ring) < 2:
            break
        rings.append(ring)

    mule_ids = {m for ring in rings for m in ring}
    users.loc[users["user_id"].isin(mule_ids), "is_mule"] = True
    return rings


def build_population(cfg: SimConfig) -> Population:
    """Build users, merchants and mule rings with one seeded RNG."""
    rng = np.random.default_rng(cfg.seed)
    users = build_users(cfg, rng)
    merchants = build_merchants(cfg, rng)
    rings = build_mule_rings(cfg, users, rng)
    return Population(users=users, merchants=merchants, mule_rings=rings)
