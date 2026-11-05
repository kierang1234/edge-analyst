"""Every variant ever run, so Prompt 5 can correct for how many were tried."""
from __future__ import annotations

import csv
import hashlib
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "backtests" / "registry.csv"
FIELDS = ["run_id", "run_at", "setup_id", "version", "config_hash", "timeframe", "universe", "data_from", "data_to",
          "trades", "gross_expectancy", "net_expectancy_shares", "net_expectancy_cfd", "holdout_used", "params"]


def config_hash(cfg: dict) -> str:
    core = {k: v for k, v in cfg.items() if k not in ("written",)}
    return hashlib.sha1(json.dumps(core, sort_keys=True).encode()).hexdigest()[:12]


def register(cfg: dict, summary: dict, path: Path | None = None, holdout_used: int = 0) -> str:
    path = path or REGISTRY
    path.parent.mkdir(parents=True, exist_ok=True)
    run_id = f"{cfg['id']}-{time.strftime('%Y%m%d-%H%M%S')}"
    row = {"run_id": run_id, "run_at": time.strftime("%Y-%m-%d %H:%M:%S"), "setup_id": cfg["id"], "version": cfg.get("version"),
           "config_hash": config_hash(cfg), "timeframe": cfg["timeframe"], "universe": cfg["universe"],
           "data_from": summary.get("data_from"), "data_to": summary.get("data_to"), "trades": summary.get("trades"),
           "gross_expectancy": summary.get("gross_expectancy"), "net_expectancy_shares": summary.get("net_shares"),
           "net_expectancy_cfd": summary.get("net_us100_cfd_est"), "holdout_used": holdout_used,
           "params": json.dumps({k: cfg[k] for k in ("entry", "stop", "targets", "exit")}, sort_keys=True)}
    new = not path.exists()
    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    return run_id


def variants_tried(setup_id: str | None = None, path: Path | None = None) -> int:
    path = path or REGISTRY
    if not path.exists():
        return 0
    with open(path) as fh:
        rows = list(csv.DictReader(fh))
    hashes = {(r["setup_id"], r["config_hash"]) for r in rows if setup_id in (None, r["setup_id"])}
    return len(hashes)


def all_variants(path: Path | None = None) -> int:
    """Distinct (setup, config) pairs ever run: the trial count for the Deflated Sharpe Ratio."""
    return variants_tried(None, path)
