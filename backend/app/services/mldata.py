"""Helpers for reading model metrics / versions from artifacts on disk.

Everything degrades gracefully: a missing or malformed ``metrics.json`` never
raises — callers fall back to the per-model ``<name>_metrics.json`` sidecars.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

# backend/app/services/mldata.py -> parents[2] == <repo>/backend
_BACKEND_DIR = Path(__file__).resolve().parents[2]

# Human-friendly algorithm names for the known artifacts.
_ALGORITHM = {
    "lightgbm": "LightGBM",
    "lightgbm_smote": "LightGBM (SMOTE)",
    "logreg": "Logistic Regression",
    "isolation_forest": "Isolation Forest",
    "rules_baseline": "Rules Baseline",
}
_KNOWN_MODELS = ["lightgbm", "logreg", "isolation_forest", "rules_baseline"]


def metrics_file_candidates(settings) -> list[Path]:
    """Return the candidate locations for the aggregate ``metrics.json``."""
    return [
        _BACKEND_DIR / "models" / "metrics.json",
        Path(settings.model_dir) / "metrics.json",
    ]


def load_metrics_bundle(settings) -> dict | None:
    """Load the aggregate metrics bundle, or ``None`` when absent/invalid."""
    for path in metrics_file_candidates(settings):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - never crash on a bad artifact
            logger.warning("Failed to parse metrics bundle %s", path)
            continue
        if isinstance(data, dict):
            return data
    return None


def _trained_at_from_bundle(bundle: dict) -> datetime | None:
    raw = bundle.get("trained_at")
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except Exception:  # noqa: BLE001
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _sidecar_default_date(settings) -> datetime | None:
    for path in metrics_file_candidates(settings):
        if path.is_file():
            return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).replace(tzinfo=None)
    return None


def model_metrics_rows(settings) -> list[dict]:
    """Return one metrics row per model, from the bundle or the sidecars."""
    bundle = load_metrics_bundle(settings)
    rows: list[dict] = []
    if bundle and isinstance(bundle.get("models"), dict):
        trained_at = _trained_at_from_bundle(bundle)
        for name, spec in bundle["models"].items():
            if not isinstance(spec, dict):
                continue
            rows.append(
                {
                    "name": name,
                    "algorithm": spec.get("algorithm") or _ALGORITHM.get(name, name),
                    "auc": spec.get("auc"),
                    "pr_auc": spec.get("pr_auc"),
                    "precision": spec.get("precision"),
                    "recall": spec.get("recall"),
                    "f1": spec.get("f1"),
                    "fpr": spec.get("fpr"),
                    "p95_latency_ms": spec.get("p95_latency_ms"),
                    "trained_at": trained_at,
                }
            )
        if rows:
            return rows

    # Fallback: per-model sidecars in the model directory.
    model_dir = Path(settings.model_dir)
    default_date = _sidecar_default_date(settings)
    for name in _KNOWN_MODELS:
        path = model_dir / f"{name}_metrics.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(data, dict):
            continue
        trained_at = default_date
        try:
            trained_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).replace(
                tzinfo=None
            )
        except Exception:  # noqa: BLE001
            pass
        rows.append(
            {
                "name": name,
                "algorithm": _ALGORITHM.get(name, name),
                "auc": data.get("auc"),
                "pr_auc": data.get("pr_auc"),
                "precision": data.get("precision"),
                "recall": data.get("recall"),
                "f1": data.get("f1"),
                "fpr": data.get("fpr"),
                "p95_latency_ms": data.get("p95_latency_ms"),
                "trained_at": trained_at,
            }
        )
    return rows


def bundle_version(bundle: dict | None) -> str:
    if bundle and bundle.get("version"):
        return str(bundle["version"])
    return "1.0"


def last_retrain(db, settings) -> datetime | None:
    """Return the most recent training timestamp available."""
    bundle = load_metrics_bundle(settings)
    if bundle:
        ts = _trained_at_from_bundle(bundle)
        if ts is not None:
            return ts
    try:
        from ..models import ModelVersion  # local import avoids a cycle

        rows = db.query(ModelVersion).all()
        dates = [row.trained_at for row in rows if row.trained_at]
        if dates:
            return max(dates)
    except Exception:  # noqa: BLE001
        return None
    return None


def baseline_values(settings) -> dict[str, list[float]]:
    """Return per-feature baseline samples from ``metrics.json`` when present.

    Accepts either ``{"baselines": {feature: [..]}}``,
    ``{"features": {feature: {mean, std}}}`` or ``{"baselines": {feature: {mean, std}}}``.
    """
    bundle = load_metrics_bundle(settings)
    out: dict[str, list[float]] = {}
    if not bundle:
        return out
    for key in ("baselines", "features"):
        section = bundle.get(key)
        if not isinstance(section, dict):
            continue
        for feature, spec in section.items():
            if isinstance(spec, list):
                out[feature] = [float(v) for v in spec if isinstance(v, (int, float))]
            elif isinstance(spec, dict) and "mean" in spec and "std" in spec:
                mean = float(spec["mean"])
                std = float(spec.get("std") or 0.0)
                # Synthesize a symmetric sample around the baseline mean.
                out[feature] = [mean - std, mean, mean + std]
    return out


def _available_artifact_names(settings) -> set[str]:
    """Names of models whose ``.pkl`` artifact actually exists on disk.

    The training bundle also records benchmark variants (e.g. ``lightgbm_smote``)
    that are *not* exported as servable artifacts. Those must never be shown as
    the active model, so only names with a real file are eligible.
    """
    from ..ml.loader import MODEL_FILES  # local import avoids a cycle

    model_dir = Path(settings.model_dir)
    return {name for name, filename, _ in MODEL_FILES if (model_dir / filename).is_file()}


def seed_model_versions(db, settings) -> None:
    """Seed one ModelVersion row per servable model and keep the active flag honest."""
    import uuid

    from ..models import ModelVersion, utcnow  # local import avoids a cycle

    rows = model_metrics_rows(settings)
    available = _available_artifact_names(settings)
    # Only consider models we can actually serve; keep the highest-AUC *servable*
    # model active (never an unexported benchmark variant such as SMOTE).
    servable = [row for row in rows if row.get("name") in available] or rows
    if not servable:
        return
    best_name = max(servable, key=lambda r: (r.get("auc") or 0.0)).get("name")

    existing = list(db.query(ModelVersion).all())
    if existing:
        # Refresh metrics from the current artifacts and repair the active flag if
        # a previous run selected an unexported model (e.g. lightgbm_smote).
        by_name = {row.get("name"): row for row in servable}
        servable_names = set(by_name)
        changed = False
        for version in existing:
            metrics = version.metrics or {}
            name = metrics.get("name")
            fresh = by_name.get(name)
            if fresh is not None:
                new_metrics = {
                    "name": name,
                    "auc": fresh.get("auc"),
                    "pr_auc": fresh.get("pr_auc"),
                    "precision": fresh.get("precision"),
                    "recall": fresh.get("recall"),
                    "f1": fresh.get("f1"),
                    "fpr": fresh.get("fpr"),
                    "p95_latency_ms": fresh.get("p95_latency_ms"),
                }
                if new_metrics != metrics:
                    version.metrics = new_metrics
                    changed = True
            should_be_active = name == best_name and name in servable_names
            if version.active != should_be_active:
                version.active = should_be_active
                changed = True
        if changed:
            db.commit()
            logger.info("Synced model versions with training artifacts -> active %s", best_name)
        return

    for row in servable:
        trained_at = row.get("trained_at") or utcnow()
        db.add(
            ModelVersion(
                id=uuid.uuid4().hex,
                version="1.0",
                algorithm=row.get("algorithm") or row.get("name"),
                trained_at=trained_at,
                metrics={
                    "name": row.get("name"),
                    "auc": row.get("auc"),
                    "pr_auc": row.get("pr_auc"),
                    "precision": row.get("precision"),
                    "recall": row.get("recall"),
                    "f1": row.get("f1"),
                    "fpr": row.get("fpr"),
                    "p95_latency_ms": row.get("p95_latency_ms"),
                },
                active=(row.get("name") == best_name),
                notes="Seeded from training artifacts",
            )
        )
    db.commit()
    logger.info("Seeded %d model versions", len(servable))
