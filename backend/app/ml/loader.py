"""Load trained model artifacts with graceful degradation.

Every artifact is loaded independently and wrapped in ``try/except`` so that a
missing third-party dependency (e.g. ``xgboost``/``lightgbm``) or an
incompatible pickle never prevents the service from starting.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np

logger = logging.getLogger(__name__)

# (name, filename, type) -- the order also defines the natural model order.
# These are the artifacts written by ``pipeline.train`` (canonical 47-feature
# contract): the LightGBM main model, the logistic-regression benchmark, the
# IsolationForest anomaly detector, and the shared preprocessing bundle.
MODEL_FILES: list[tuple[str, str, str]] = [
    ("lightgbm", "lightgbm_model.pkl", "supervised"),
    ("logreg", "logreg_model.pkl", "supervised"),
    ("isolation_forest", "isolation_forest_model.pkl", "anomaly"),
    ("preprocessing", "preprocessing.pkl", "preprocessor"),
]

_PREPROCESSOR_TYPES = {"preprocessor"}


@dataclass
class ModelEntry:
    """A single artifact in the registry."""

    name: str
    version: str
    type: str
    status: str
    path: str
    metrics: dict | None = None
    error: str | None = None
    obj: Any = field(default=None, repr=False)

    @property
    def loaded(self) -> bool:
        return self.status == "loaded"

    @property
    def is_preprocessor(self) -> bool:
        return self.type in _PREPROCESSOR_TYPES

    def public(self) -> dict:
        """Serializable representation exposed through the API.

        Only the artifact *filename* is exposed -- never the absolute server
        path (which would leak the host's directory layout to visitors).
        """
        return {
            "name": self.name,
            "version": self.version,
            "type": self.type,
            "status": self.status,
            "loaded": self.loaded,
            "path": Path(self.path).name,
            "metrics": self.metrics,
        }


def _smoke_test(obj: Any) -> None:
    """Raise if an artifact loads but cannot actually run a prediction.

    Catches pickles trained with an incompatible library version that
    deserialize successfully yet fail at inference time.
    """
    n_features = int(getattr(obj, "n_features_in_", 20) or 20)
    probe = np.zeros((1, n_features), dtype=float)
    if hasattr(obj, "predict_proba"):
        obj.predict_proba(probe)
    elif hasattr(obj, "decision_function"):
        obj.decision_function(probe)


def _metric_value(data: dict, key: str) -> float | None:
    """Pull a numeric metric from a sidecar, tolerating the nested shapes.

    Sidecars produced by ``pipeline.train`` store metrics either flat
    (``{"auc": 0.998}``) or nested under ``classification`` /
    ``operating_points.at_0_5``. ``p95_latency_ms`` lives under
    ``latency_ms.p95_ms``. Read whichever form is present.
    """
    containers: list[dict] = [data]
    for key_name in ("classification",):
        section = data.get(key_name)
        if isinstance(section, dict):
            containers.append(section)
    ops = data.get("operating_points")
    if isinstance(ops, dict):
        containers.append(ops)
        at05 = ops.get("at_0_5")
        if isinstance(at05, dict):
            containers.append(at05)
    latency = data.get("latency_ms")
    if isinstance(latency, dict) and key == "p95_latency_ms":
        containers.append({"p95_latency_ms": latency.get("p95_ms")})
    for container in containers:
        value = container.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _read_metrics(model_dir: Path, name: str, filename: str) -> dict | None:
    """Load an optional sidecar metrics JSON for the artifact."""
    stem = Path(filename).stem
    candidates = [
        f"{name}_metrics.json",
        f"{stem}_metrics.json",
        f"{name}.json",
    ]
    for candidate in candidates:
        path = model_dir / candidate
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    metrics = {
                        key: _metric_value(data, key)
                        for key in ("auc", "precision", "recall", "p95_latency_ms")
                    }
                    if any(value is not None for value in metrics.values()):
                        return metrics
            except Exception:  # noqa: BLE001 - metrics are best-effort only
                logger.warning("Failed to parse metrics sidecar %s", path)
    return None


class ModelRegistry:
    """Holds every discovered artifact and its load status."""

    def __init__(self, model_dir: str | Path) -> None:
        self.model_dir = Path(model_dir)
        self._entries: dict[str, ModelEntry] = {}

    # ------------------------------------------------------------------ #
    def load_all(self) -> None:
        """Attempt to load every known artifact, recording failures."""
        logger.info("Loading model artifacts from %s", self.model_dir)
        for name, filename, type_ in MODEL_FILES:
            self._entries[name] = self._load_one(name, filename, type_)
        loaded = sum(1 for e in self._entries.values() if e.loaded)
        logger.info("Loaded %d/%d artifacts", loaded, len(self._entries))

    def _load_one(self, name: str, filename: str, type_: str) -> ModelEntry:
        path = self.model_dir / filename
        entry = ModelEntry(
            name=name,
            version="1.0",
            type=type_,
            status="unavailable",
            path=str(path),
        )
        if not path.is_file():
            entry.error = "file not found"
            logger.warning("Artifact %s unavailable: %s", name, entry.error)
            return entry
        try:
            entry.obj = joblib.load(path)
        except Exception as exc:  # noqa: BLE001 - any load failure degrades gracefully
            entry.error = f"{type(exc).__name__}: {exc}"
            logger.warning("Artifact %s unavailable: %s", name, entry.error)
            return entry

        # Inference smoke test for predictive models (incompatible pickles may
        # deserialize but fail at predict time).
        if type_ not in _PREPROCESSOR_TYPES:
            try:
                _smoke_test(entry.obj)
            except Exception as exc:  # noqa: BLE001 - mark unusable artifact
                entry.obj = None
                entry.error = f"{type(exc).__name__}: {exc}"
                logger.warning("Artifact %s unusable: %s", name, entry.error)
                return entry

        entry.status = "loaded"
        entry.metrics = _read_metrics(self.model_dir, name, filename)
        logger.info("Artifact %s loaded (%s)", name, type_)
        return entry

    # ------------------------------------------------------------------ #
    def entries(self) -> list[ModelEntry]:
        return list(self._entries.values())

    def get(self, name: str) -> ModelEntry | None:
        return self._entries.get(name)

    def list(self) -> list[dict]:
        """Return public metadata for all artifacts."""
        return [entry.public() for entry in self._entries.values()]

    def loaded_count(self) -> int:
        return sum(1 for entry in self._entries.values() if entry.loaded)

    def total_count(self) -> int:
        return len(self._entries)

    def scoring_models(self) -> list[ModelEntry]:
        """Loaded, non-preprocessor artifacts usable for prediction."""
        return [
            entry
            for entry in self._entries.values()
            if entry.loaded and not entry.is_preprocessor
        ]

    def preprocessing(self) -> dict | None:
        """Return the shared preprocessing bundle (feature contract + imputer)."""
        entry = self._entries.get("preprocessing")
        if entry is not None and entry.loaded and isinstance(entry.obj, dict):
            return entry.obj
        return None
