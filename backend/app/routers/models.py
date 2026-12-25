"""Model registry and MLOps endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ModelVersion
from ..schemas import ModelMetricsRow, ModelOut, ModelVersionOut
from ..services.mldata import bundle_version, load_metrics_bundle, model_metrics_rows

router = APIRouter(tags=["models"])


@router.get("/models", response_model=list[ModelOut])
def list_models(request: Request) -> list[dict]:
    """Return metadata for every discovered model artifact."""
    return request.app.state.registry.list()


@router.get("/models/metrics", response_model=list[ModelMetricsRow])
def model_metrics(request: Request) -> list[dict]:
    """Real evaluation metrics per model (bundle, then sidecar fallback)."""
    return model_metrics_rows(request.app.state.settings)


@router.get("/models/versions", response_model=list[ModelVersionOut])
def model_versions(db: Session = Depends(get_db)) -> list[ModelVersionOut]:
    """List recorded model versions for the MLOps console."""
    rows = list(
        db.scalars(
            select(ModelVersion).order_by(ModelVersion.trained_at.desc(), ModelVersion.version)
        ).all()
    )
    out: list[ModelVersionOut] = []
    for row in rows:
        metrics = row.metrics or {}
        out.append(
            ModelVersionOut(
                version=row.version,
                algorithm=row.algorithm,
                trained_at=row.trained_at,
                auc=metrics.get("auc"),
                pr_auc=metrics.get("pr_auc"),
                precision=metrics.get("precision"),
                recall=metrics.get("recall"),
                f1=metrics.get("f1"),
                fpr=metrics.get("fpr"),
                p95_latency_ms=metrics.get("p95_latency_ms"),
                active=row.active,
                notes=row.notes or "",
            )
        )
    return out
