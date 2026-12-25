"""Training orchestrator -- the blueprint's model build order, end to end.

    python -m pipeline.train                 # full run (default 28-day dataset)
    python -m pipeline.train --quick         # tiny run to smoke-test the wiring

Order (exactly as the blueprint specifies):

1. **Rules baseline** -- the transparent hand-written scorer, so we can quantify
   how much the ML models actually add.
2. **Logistic regression** -- a simple, calibrated benchmark.
3. **LightGBM** -- the main model (gradient-boosted trees, fast to serve).
4. **Isolation Forest** -- an unsupervised anomaly detector for unseen patterns.

Discipline enforced here, not just documented:

* **Time-based split only** (``pipeline.data.time_split``); never a random split.
* The held-out scam archetype is *removed from training* and only scored at test
  time, so we measure recall on fraud the model has never seen.
* The rare class is handled with **class weights**; a **SMOTE** variant (applied
  to the *training set only*) is trained alongside for comparison.
* Metrics are the honest ones for a rare-class problem: precision, recall, F1,
  PR-AUC, ROC-AUC, false-positive rate, rupee impact and p95 latency.

Artifacts and ``*_metrics.json`` sidecars are written to ``<repo>/models/`` so the
serving layer can pick them up without retraining.
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.ml.features import FEATURE_NAMES, records_to_matrix
from pipeline import rules_baseline
from pipeline.data import DEFAULT_MODEL_DIR, Split, load_events, time_split
from pipeline.evaluate import (
    binary_metrics,
    latency_stats,
    rupee_impact,
    threshold_for_fpr,
)

# Operating point the blueprint targets: <1% of genuine payments flagged.
TARGET_FPR = 0.01

ARTIFACTS = {
    "lightgbm": "lightgbm_model.pkl",
    "logreg": "logreg_model.pkl",
    "isolation_forest": "isolation_forest_model.pkl",
    "preprocessing": "preprocessing.pkl",
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _imputer():
    """Median imputer (fit on training data only)."""
    from sklearn.impute import SimpleImputer

    return SimpleImputer(strategy="median", keep_empty_features=True)


def _impute_fit(mat: np.ndarray):
    imp = _imputer()
    imp.fit(mat)
    return imp, imp.transform(mat)


def _version() -> dict:
    versions = {"python": platform.python_version()}
    for name in ("numpy", "pandas", "sklearn", "lightgbm", "xgboost", "shap", "imblearn"):
        try:
            mod = __import__(name)
            versions[name] = getattr(mod, "__version__", "unknown")
        except Exception:  # noqa: BLE001 - version reporting is best-effort
            versions[name] = None
    return versions


def _score_latency(model, matrix: np.ndarray, sample: int = 500) -> dict:
    """Per-request serve latency, measured one row at a time."""
    take = matrix[: min(sample, len(matrix))]
    if len(take) == 0:
        return {}
    if hasattr(model, "predict_proba"):
        call = lambda row: model.predict_proba(row.reshape(1, -1))  # noqa: E731
    elif hasattr(model, "decision_function"):
        call = lambda row: model.decision_function(row.reshape(1, -1))  # noqa: E731
    else:
        return {}
    latencies: list[float] = []
    for row in take:
        started = time.perf_counter()
        call(row)
        latencies.append((time.perf_counter() - started) * 1000.0)
    return latency_stats(latencies)


def _operating_point(y_true, y_score) -> dict:
    """Metrics at the 0.5 threshold and at the <1% FPR operating point."""
    y_score = np.asarray(y_score, dtype=float)
    at_half = binary_metrics(y_true, (y_score >= 0.5).astype(int), y_score)
    thr = threshold_for_fpr(y_true, y_score, TARGET_FPR)
    at_fpr = binary_metrics(y_true, (y_score >= thr).astype(int), y_score)
    return {"threshold": round(float(thr), 6), "at_0_5": at_half, "at_target_fpr": at_fpr}


def _save_metrics(model_dir: Path, name: str, payload: dict) -> None:
    """Write the full payload and a compact sidecar the loader can read."""
    (model_dir / f"{name}_metrics.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )


_ALGORITHM_NAMES = {
    "rules_baseline": "Rules baseline",
    "logreg": "Logistic Regression",
    "lightgbm": "LightGBM",
    "lightgbm_smote": "LightGBM (SMOTE)",
    "isolation_forest": "Isolation Forest",
}


def _baseline_amounts(train: pd.DataFrame, sample: int = 200) -> list[float]:
    """A deterministic sample of training amounts for the drift baseline."""
    values = train["amount"].to_numpy(dtype=float)
    if len(values) == 0:
        return []
    step = max(1, len(values) // sample)
    return [round(float(v), 2) for v in values[::step][:sample]]


def write_metrics_bundle(
    out_dir: Path, report: dict, train_amounts: list[float] | None = None
) -> None:
    """Write ``metrics.json`` -- the aggregate bundle the console reads.

    The shape matches ``app.services.mldata.model_metrics_rows`` so the Model
    Health page lists the models we actually ship (LightGBM, logistic regression
    and the anomaly detector) rather than stale legacy artifact names, and it
    carries the drift baseline the monitoring endpoint compares against.
    """
    models: dict[str, dict] = {}
    for name, payload in report.get("models", {}).items():
        cls = payload.get("classification") or {}
        models[name] = {
            "algorithm": _ALGORITHM_NAMES.get(name, name),
            "auc": cls.get("roc_auc"),
            "pr_auc": cls.get("pr_auc"),
            "precision": cls.get("precision"),
            "recall": cls.get("recall"),
            "f1": cls.get("f1"),
            "fpr": cls.get("false_positive_rate"),
            "p95_latency_ms": (payload.get("latency_ms") or {}).get("p95_ms"),
        }
    bundle = {
        "version": "1.0",
        "trained_at": report.get("generated_at"),
        "dataset": report.get("dataset", {}),
        "target_fpr": report.get("target_fpr"),
        "comparison": report.get("comparison", {}),
        "models": models,
        "baselines": {"amount": list(train_amounts)} if train_amounts else {},
    }
    (out_dir / "metrics.json").write_text(
        json.dumps(bundle, indent=2, default=str), encoding="utf-8"
    )


# --------------------------------------------------------------------------- #
# Individual models
# --------------------------------------------------------------------------- #
def train_rules_baseline(split: Split) -> dict:
    """Model 1 -- the transparent rules baseline (no learning)."""
    print("[1/4] rules baseline")
    x_test_df = split.test
    scores, flagged = rules_baseline.predict(x_test_df)
    y_true = x_test_df["label"].to_numpy(dtype=int)
    amounts = x_test_df["amount"].to_numpy(dtype=float)

    payload = {
        "model": "rules_baseline",
        "kind": "rules",
        "flag_threshold": rules_baseline.FLAG_THRESHOLD,
        "classification": binary_metrics(y_true, flagged, scores),
        "rupee_impact": rupee_impact(amounts, y_true, flagged),
    }
    payload["classification"].update(
        {"auc": None, "precision": payload["classification"]["precision"], "recall": payload["classification"]["recall"]}
    )
    print(
        f"      precision={payload['classification']['precision']} "
        f"recall={payload['classification']['recall']} "
        f"fpr={payload['classification']['false_positive_rate']}"
    )
    return payload


def train_logreg(split: Split) -> tuple[dict, dict]:
    """Model 2 -- logistic regression benchmark."""
    print("[2/4] logistic regression")
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    x_train, y_train, x_test, y_test = split.matrices()
    pipe = Pipeline(
        [
            ("impute", _imputer()),
            ("scale", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    max_iter=2_000, class_weight="balanced", solver="lbfgs"
                ),
            ),
        ]
    )
    pipe.fit(x_train, y_train)
    scores = pipe.predict_proba(x_test)[:, 1]

    payload = {
        "model": "logreg",
        "kind": "supervised",
        "class_weight": "balanced",
        "operating_points": _operating_point(y_test, scores),
        "rupee_impact": rupee_impact(
            split.test["amount"].to_numpy(dtype=float), y_test, (scores >= 0.5).astype(int)
        ),
        "latency_ms": _score_latency(pipe, x_test),
    }
    half = payload["operating_points"]["at_0_5"]
    payload["classification"] = dict(half, auc=half.get("roc_auc"), precision=half["precision"], recall=half["recall"])
    print(f"      precision={half['precision']} recall={half['recall']} pr_auc={half.get('pr_auc')}")
    return payload, {"model": pipe, "raw_scores": scores}


def train_lightgbm(split: Split, use_smote: bool = False) -> tuple[dict, dict]:
    """Model 3 -- LightGBM. ``use_smote`` trains the SMOTE comparison variant."""
    tag = " (SMOTE)" if use_smote else ""
    print(f"[3/4] LightGBM{tag}")
    from lightgbm import LGBMClassifier

    x_train, y_train, x_test, y_test = split.matrices()

    x_fit, y_fit = x_train, y_train
    if use_smote:
        from imblearn.over_sampling import SMOTE

        imp, x_fit_imp = _impute_fit(x_train)
        # SMOTE needs a finite matrix; the median imputer is fit on train only.
        sampler = SMOTE(random_state=42, k_neighbors=5)
        x_fit, y_fit = sampler.fit_resample(x_fit_imp, y_train)
        x_test_in = imp.transform(x_test)
    else:
        x_test_in = x_test

    clf = LGBMClassifier(
        n_estimators=400,
        learning_rate=0.05,
        num_leaves=48,
        min_child_samples=30,
        subsample=0.9,
        subsample_freq=1,
        colsample_bytree=0.9,
        reg_lambda=1.0,
        class_weight=None if use_smote else "balanced",
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    clf.fit(x_fit, y_fit)
    scores = clf.predict_proba(x_test_in)[:, 1]

    name = "lightgbm_smote" if use_smote else "lightgbm"
    payload = {
        "model": name,
        "kind": "supervised",
        "class_balance": "smote" if use_smote else "class_weight=balanced",
        "n_estimators": 400,
        "operating_points": _operating_point(y_test, scores),
        "rupee_impact": rupee_impact(
            split.test["amount"].to_numpy(dtype=float), y_test, (scores >= 0.5).astype(int)
        ),
        "latency_ms": _score_latency(clf, x_test_in),
        "feature_importance": _feature_importance(clf),
    }
    half = payload["operating_points"]["at_0_5"]
    payload["classification"] = dict(half, auc=half.get("roc_auc"), precision=half["precision"], recall=half["recall"])
    print(f"      precision={half['precision']} recall={half['recall']} pr_auc={half.get('pr_auc')}")
    return payload, {"model": clf, "raw_scores": scores, "x_test_in": x_test_in}


def _feature_importance(clf) -> list[dict]:
    importances = getattr(clf, "feature_importances_", None)
    if importances is None:
        return []
    total = float(np.sum(importances)) or 1.0
    pairs = sorted(
        zip(FEATURE_NAMES, importances), key=lambda kv: kv[1], reverse=True
    )
    return [
        {"feature": name, "importance": round(float(value) / total, 5)}
        for name, value in pairs[:20]
    ]


def train_isolation_forest(split: Split) -> tuple[dict, dict]:
    """Model 4 -- Isolation Forest anomaly detector (unsupervised)."""
    print("[4/4] isolation forest")
    from sklearn.ensemble import IsolationForest

    x_train, _, x_test, y_test = split.matrices()
    imp, x_train_imp = _impute_fit(x_train)
    x_test_imp = imp.transform(x_test)

    model = IsolationForest(
        n_estimators=200, contamination=0.01, random_state=42, n_jobs=-1
    )
    model.fit(x_train_imp)

    # decision_function: higher == more normal. Map to a 0..1 anomaly score.
    raw = model.decision_function(x_test_imp)
    scores = 1.0 / (1.0 + np.exp(2.0 * raw))

    payload = {
        "model": "isolation_forest",
        "kind": "anomaly",
        "contamination": 0.01,
        "operating_points": _operating_point(y_test, scores),
        "rupee_impact": rupee_impact(
            split.test["amount"].to_numpy(dtype=float), y_test, (scores >= 0.5).astype(int)
        ),
        "latency_ms": _score_latency(model, x_test_imp),
    }
    half = payload["operating_points"]["at_0_5"]
    payload["classification"] = dict(half, auc=half.get("roc_auc"), precision=half["precision"], recall=half["recall"])
    print(f"      precision={half['precision']} recall={half['recall']} pr_auc={half.get('pr_auc')}")
    return payload, {"model": model, "raw_scores": scores, "imputer": imp}


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def run(data_dir: Path | None = None, model_dir: Path | None = None, quick: bool = False) -> dict:
    out_dir = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    df = load_events(data_dir)
    print(
        f"Loaded {len(df):,} events "
        f"({int(df['label'].sum()):,} fraud, rate={df['label'].mean():.4%})"
    )

    split = time_split(df)
    print(
        f"Time split at {split.split_ts} -- "
        f"train={len(split.train):,} test={len(split.test):,} "
        f"(held out archetype: {split.holdout_scenario})"
    )

    report: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "events": int(len(df)),
            "fraud_events": int(df["label"].sum()),
            "fraud_rate": round(float(df["label"].mean()), 6),
            "train_events": int(len(split.train)),
            "test_events": int(len(split.test)),
            "split_ts": str(split.split_ts),
            "holdout_scenario": split.holdout_scenario,
            "n_features": len(FEATURE_NAMES),
        },
        "target_fpr": TARGET_FPR,
        "versions": _version(),
        "models": {},
    }

    # --- model 1: rules
    report["models"]["rules_baseline"] = train_rules_baseline(split)

    # --- model 2: logistic regression
    logreg_payload, logreg_state = train_logreg(split)
    report["models"]["logreg"] = logreg_payload

    # --- model 3: LightGBM (main) + SMOTE comparison
    lgbm_payload, lgbm_state = train_lightgbm(split, use_smote=False)
    report["models"]["lightgbm"] = lgbm_payload
    lgbm_smote_payload, _ = train_lightgbm(split, use_smote=True)
    report["models"]["lightgbm_smote"] = lgbm_smote_payload

    # --- model 4: isolation forest
    iso_payload, iso_state = train_isolation_forest(split)
    report["models"]["isolation_forest"] = iso_payload

    # --- comparison summary
    report["comparison"] = _comparison(report["models"])
    report["class_balance_comparison"] = _compare_class_balance(
        report["models"]["lightgbm"], report["models"]["lightgbm_smote"]
    )

    # --- persist artifacts
    _persist(out_dir, lgbm_state, logreg_state, iso_state, split, report)

    print("\nSaved artifacts to", out_dir)
    return report


def _comparison(models: dict) -> dict:
    """Side-by-side headline metrics for every model."""
    rows = {}
    for name, payload in models.items():
        cls = payload.get("classification", {})
        rows[name] = {
            "precision": cls.get("precision"),
            "recall": cls.get("recall"),
            "f1": cls.get("f1"),
            "pr_auc": cls.get("pr_auc"),
            "roc_auc": cls.get("roc_auc"),
            "false_positive_rate": cls.get("false_positive_rate"),
            "p95_latency_ms": (payload.get("latency_ms") or {}).get("p95_ms"),
        }
    return rows


def _compare_class_balance(cw_payload: dict, smote_payload: dict) -> dict:
    """Which rare-class strategy wins on PR-AUC and recall."""
    cw = cw_payload["classification"]
    sm = smote_payload["classification"]
    winner = "smote" if (sm.get("pr_auc") or 0) > (cw.get("pr_auc") or 0) else "class_weight"
    return {
        "class_weight": {"pr_auc": cw.get("pr_auc"), "recall": cw.get("recall"), "precision": cw.get("precision")},
        "smote": {"pr_auc": sm.get("pr_auc"), "recall": sm.get("recall"), "precision": sm.get("precision")},
        "better_pr_auc": winner,
    }


def _persist(out_dir: Path, lgbm_state, logreg_state, iso_state, split: Split, report: dict) -> None:
    joblib.dump(lgbm_state["model"], out_dir / ARTIFACTS["lightgbm"])
    joblib.dump(logreg_state["model"], out_dir / ARTIFACTS["logreg"])
    joblib.dump(iso_state["model"], out_dir / ARTIFACTS["isolation_forest"])

    # Preprocessing shared at serve time: the feature contract plus the median
    # imputer the anomaly detector needs (tree models handle NaN natively).
    preprocessing = {
        "feature_names": list(FEATURE_NAMES),
        "target_fpr": TARGET_FPR,
        "holdout_scenario": split.holdout_scenario,
        "operating_threshold": report["models"]["lightgbm"]["operating_points"]["threshold"],
        "imputer": iso_state.get("imputer"),
    }
    joblib.dump(preprocessing, out_dir / ARTIFACTS["preprocessing"])

    (out_dir / "feature_meta.json").write_text(
        json.dumps(
            {"feature_names": list(FEATURE_NAMES), "count": len(FEATURE_NAMES)},
            indent=2,
        ),
        encoding="utf-8",
    )
    (out_dir / "training_report.json").write_text(
        json.dumps(report, indent=2, default=str), encoding="utf-8"
    )

    for name in ("logreg", "lightgbm", "lightgbm_smote", "isolation_forest", "rules_baseline"):
        if name in report["models"]:
            _save_metrics(out_dir, name, report["models"][name])

    # Aggregate bundle the console (Model Health / drift) reads.
    write_metrics_bundle(out_dir, report, _baseline_amounts(split.train))


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the UPI fraud models.")
    parser.add_argument("--data-dir", type=str, default=None)
    parser.add_argument("--model-dir", type=str, default=None)
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Print the report summary only (dataset size is controlled by --data-dir).",
    )
    args = parser.parse_args()

    report = run(
        data_dir=args.data_dir,
        model_dir=args.model_dir,
        quick=args.quick,
    )
    print("\nComparison (precision / recall / F1 / PR-AUC / FPR / p95 ms):")
    for name, row in report["comparison"].items():
        print(
            f"  {name:<18} "
            f"{row['precision']} / {row['recall']} / {row['f1']} / "
            f"{row['pr_auc']} / {row['false_positive_rate']} / {row['p95_latency_ms']}"
        )
    print("\nRare-class strategy:", report["class_balance_comparison"]["better_pr_auc"])


if __name__ == "__main__":
    main()
