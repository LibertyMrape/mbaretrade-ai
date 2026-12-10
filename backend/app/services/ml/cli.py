"""CLI helper to regenerate Mbare Musika ML datasets and inspect deterministic metrics.

Usage (from backend/):
    python -m app.services.ml.cli --regenerate
    python -m app.services.ml.cli --summary
"""

from __future__ import annotations

import argparse
import json
import time

from .dataset import generate_datasets
from .service import MLIntelligenceService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MbareTrade AI advisory ML dataset & metrics CLI")
    parser.add_argument(
        "--regenerate",
        action="store_true",
        help="Deterministically regenerate market and negotiation CSV datasets in services/ml/data/.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Train all advisory ML models and print dataset + evaluation metrics as JSON.",
    )
    args = parser.parse_args(argv)

    if args.regenerate:
        market_path, neg_path = generate_datasets()
        print(f"Generated market dataset: {market_path}")
        print(f"Generated negotiation dataset: {neg_path}")

    if args.summary or not args.regenerate:
        t0 = time.perf_counter()
        service = MLIntelligenceService()
        elapsed_s = round(time.perf_counter() - t0, 3)
        overview = service.overview(language="en")
        payload = {
            "elapsed_seconds": elapsed_s,
            "dataset": overview["dataset"],
            "models": overview["models"],
        }
        print(json.dumps(payload, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
