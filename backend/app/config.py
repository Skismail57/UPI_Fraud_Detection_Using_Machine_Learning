"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py lives at <repo>/backend/app/config.py -> repo root is parents[2].
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_MODEL_DIR = _REPO_ROOT / "models"


class Settings(BaseSettings):
    """Runtime settings.

    All fields are overridable via environment variables (no prefix) or a
    ``.env`` file placed in the working directory.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "UPI Fraud Detection Platform"
    log_level: str = "INFO"

    # --- Persistence ---
    database_url: str = "sqlite:///./fraud.db"

    # --- Model artifacts ---
    model_dir: str = str(_DEFAULT_MODEL_DIR)

    # --- CORS (comma separated allow-list) ---
    cors_origins: str = "http://localhost:3000"

    # --- Live stream simulator (see also ``sim_*`` below) ---
    simulate: bool = True
    sim_interval_s: float = 1.5

    # --- Graded-response decisioning (thresholds on the 0..1 risk score) ---
    warn_threshold: float = 0.25
    step_up_threshold: float = 0.45
    hold_threshold: float = 0.65
    block_threshold: float = 0.85

    # --- Analytics ---
    metrics_window_minutes: int = 60
    drift_window_hours: int = 24

    # --- Event pipeline (blueprint: Kafka; local fallback: in-process) ---
    bus_backend: str = "memory"  # "memory" (default, runs anywhere) | "kafka"
    kafka_bootstrap: str = "localhost:9092"
    kafka_topic: str = "upi.payments"

    # --- Simulator population (blueprint: ~10k users, ~1k merchants, <1% fraud) ---
    sim_users: int = 10_000
    sim_merchants: int = 1_000
    sim_fraud_rate: float = 0.008
    sim_holdout_scenario: str = "qr_scam"  # scam pattern held out of training

    # --- Security / responsible use ---
    auth_enabled: bool = False  # RBAC login; off by default for local demo
    jwt_secret: str = "dev-insecure-change-me"
    token_ttl_minutes: int = 480
    rate_limit_per_min: int = 240

    # Public read-only demo posture. When ``auth_enabled`` is False but
    # ``demo_readonly`` is True, unauthenticated callers may use the simulation /
    # investigation flows (so the guided demo works) but *cannot* change
    # configuration (rules, threat feeds, team/RBAC) -- those are rejected 403.
    demo_readonly: bool = True

    # Owner override for configuration writes. Set ``ADMIN_KEY`` to a long random
    # value in the host's environment to allow *only* the owner to mutate rules,
    # the threat feed and team/RBAC (via the ``X-Admin-Key`` header) even while
    # the public demo stays read-only. Never commit a real value or ship it to the
    # frontend; when it is empty, configuration writes are always refused.
    admin_key: str = ""

    # Ensemble weights per model type (used when several models are loaded).
    # LightGBM is the main model; logistic regression is a lighter benchmark.
    model_weights: dict[str, float] = {
        "lightgbm": 0.75,
        "logreg": 0.25,
    }

    # Combined-score weights (blueprint: rules + supervised + anomaly + graph).
    score_weights: dict[str, float] = {
        "supervised": 0.60,
        "anomaly": 0.15,
        "graph": 0.15,
        "rules": 0.10,
    }

    @property
    def cors_origin_list(self) -> list[str]:
        """Return the CORS allow-list as a clean list of origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance."""
    return Settings()
