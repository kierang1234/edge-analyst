"""python -m quantscreen.news run [--dry-run]   (fetch, classify, store, reactions, alerts)."""
import argparse
import warnings

warnings.filterwarnings("ignore")

from .pipeline import run  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["run"])
ap.add_argument("--dry-run", action="store_true", help="fetch and classify only: nothing stored or sent")
a = ap.parse_args()
run(dry_run=a.dry_run)
