"""CLI: generate a labelled UPI dataset.

    python -m simulator --days 28 --users 10000 --merchants 1000

Writes ``data/events.parquet`` plus population tables and a manifest, and prints
an exploration summary.
"""

from __future__ import annotations

import argparse
import json
import time

from .config import HELD_OUT_DEFAULT, SimConfig
from .dataset import explore, save_result
from .engine import SimulationEngine


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a labelled UPI fraud dataset.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--users", type=int, default=10_000)
    parser.add_argument("--merchants", type=int, default=1_000)
    parser.add_argument("--days", type=int, default=28)
    parser.add_argument("--fraud-rate", type=float, default=0.008)
    parser.add_argument("--holdout", type=str, default=HELD_OUT_DEFAULT)
    parser.add_argument("--data-dir", type=str, default=None)
    args = parser.parse_args()

    cfg = SimConfig(
        seed=args.seed,
        n_users=args.users,
        n_merchants=args.merchants,
        days=args.days,
        fraud_rate=args.fraud_rate,
        holdout_scenario=args.holdout,
    )

    print(f"Simulating {cfg.n_users:,} users / {cfg.n_merchants:,} merchants "
          f"over {cfg.days} days (fraud target {cfg.fraud_rate:.3%}, "
          f"held out: {cfg.holdout_scenario}) …")
    started = time.perf_counter()
    result = SimulationEngine(cfg).run()
    elapsed = time.perf_counter() - started

    paths = save_result(result, args.data_dir)
    summary = explore(result.events)
    print(f"Generated {len(result.events):,} events in {elapsed:.1f}s")
    print(json.dumps(summary, indent=2, default=str))
    print("Files:")
    for key, path in paths.items():
        print(f"  {key}: {path}")


if __name__ == "__main__":
    main()
