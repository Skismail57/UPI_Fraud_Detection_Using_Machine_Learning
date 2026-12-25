"""Persistence and exploration helpers for simulated datasets.

Datasets are written to ``<repo>/data/`` as Parquet (compact, typed, fast to
reload) with a small JSON manifest describing the run so a reviewer can see
exactly what was generated and with which assumptions.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from .config import SimConfig
from .engine import SimulationResult

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = _REPO_ROOT / "data"


def _data_dir(data_dir: str | Path | None) -> Path:
    path = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_result(result: SimulationResult, data_dir: str | Path | None = None) -> dict[str, str]:
    """Persist the events, users, merchants, mule rings and a manifest."""
    root = _data_dir(data_dir)
    paths: dict[str, str] = {}

    events_path = root / "events.parquet"
    result.events.to_parquet(events_path, index=False)
    paths["events"] = str(events_path)

    users_path = root / "users.parquet"
    result.users.to_parquet(users_path, index=False)
    paths["users"] = str(users_path)

    merchants_path = root / "merchants.parquet"
    result.merchants.to_parquet(merchants_path, index=False)
    paths["merchants"] = str(merchants_path)

    rings_path = root / "mule_rings.json"
    rings_path.write_text(json.dumps(result.mule_rings, indent=2), encoding="utf-8")
    paths["mule_rings"] = str(rings_path)

    manifest_path = root / "manifest.json"
    manifest = {
        "config": asdict(result.config),
        "summary": result.summary(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    paths["manifest"] = str(manifest_path)
    return paths


def load_events(data_dir: str | Path | None = None) -> pd.DataFrame:
    """Load the simulated event log."""
    return pd.read_parquet(_data_dir(data_dir) / "events.parquet")


def load_manifest(data_dir: str | Path | None = None) -> dict:
    """Load the run manifest."""
    path = _data_dir(data_dir) / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8"))


def explore(events: pd.DataFrame) -> dict:
    """Return a compact exploration summary of the event log."""
    total = len(events)
    fraud = int(events["label"].sum())
    days = events["ts"].dt.date.nunique()
    return {
        "rows": total,
        "days": int(days),
        "fraud_events": fraud,
        "fraud_rate": round(fraud / total, 5) if total else 0.0,
        "channels": events["channel"].value_counts().to_dict(),
        "payee_types": events["payee_type"].value_counts().to_dict(),
        "scenarios": (
            events.loc[events["label"] == 1, "scenario"].value_counts().to_dict()
        ),
        "amount_p50": round(float(events["amount"].median()), 2),
        "amount_p95": round(float(events["amount"].quantile(0.95)), 2),
    }
