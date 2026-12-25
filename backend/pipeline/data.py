"""Dataset assembly and the time-based train/test split.

Blueprint rule: **do not use random splits**. We train on earlier weeks and test
on later ones, and never let a feature look forward in time (the simulator
already guarantees that). One scam archetype is held out of *training* so the
test set contains fraud patterns the model has never seen.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.features import FEATURE_NAMES, records_to_matrix

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = _REPO_ROOT / "data"
DEFAULT_MODEL_DIR = _REPO_ROOT / "models"


@dataclass
class Split:
    """A time-ordered train/test split with its metadata."""

    train: pd.DataFrame
    test: pd.DataFrame
    split_ts: pd.Timestamp
    holdout_scenario: str | None

    def matrices(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        x_train = records_to_matrix(self.train.to_dict("records"))
        y_train = self.train["label"].to_numpy(dtype=int)
        x_test = records_to_matrix(self.test.to_dict("records"))
        y_test = self.test["label"].to_numpy(dtype=int)
        return x_train, y_train, x_test, y_test


def load_events(data_dir: str | Path | None = None) -> pd.DataFrame:
    """Load the simulated event log, sorted by time."""
    root = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    df = pd.read_parquet(root / "events.parquet")
    return df.sort_values("ts").reset_index(drop=True)


def time_split(
    df: pd.DataFrame,
    train_fraction: float = 0.75,
    holdout_scenario: str | None = "qr_scam",
) -> Split:
    """Split by time and remove the held-out archetype from the training set.

    The held-out archetype stays in the test set so we can measure recall on
    fraud the model never saw.
    """
    ordered = df.sort_values("ts").reset_index(drop=True)
    n_train = int(len(ordered) * train_fraction)
    if n_train <= 0 or n_train >= len(ordered):
        raise ValueError("train_fraction leaves an empty train or test set")
    split_ts = ordered.iloc[n_train]["ts"]

    train = ordered.iloc[:n_train].copy()
    test = ordered.iloc[n_train:].copy()

    if holdout_scenario:
        before = len(train)
        train = train[~(
            (train["label"] == 1) & (train["scenario"] == holdout_scenario)
        )].reset_index(drop=True)
        removed = before - len(train)
        if removed:
            print(f"  held out {removed} '{holdout_scenario}' fraud rows from training")

    return Split(train=train, test=test, split_ts=split_ts, holdout_scenario=holdout_scenario)


def feature_names() -> list[str]:
    """Canonical feature order (re-exported for callers)."""
    return list(FEATURE_NAMES)
