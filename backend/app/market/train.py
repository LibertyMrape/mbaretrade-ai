"""Train, evaluate and persist the fair-price band model.

    cd backend && python -m app.market.train [--data PATH] [--out PATH] [--cutoff YYYY-MM-DD]

Reads the raw WFP CSV (untrusted data, parsed as text by pandas), runs a time-based holdout
evaluation, fits the final model on all rows and writes the artifact, its sha256 sidecar and
an evaluation JSON next to it. Deterministic: same input gives the same numbers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from app.market.data import load_prices
from app.market.model import DEFAULT_MODEL_VERSION, evaluate, fit, save_model

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA = REPO_ROOT / "data" / "wfp" / "raw" / "wfp_food_prices_zwe.csv"
DEFAULT_OUT = REPO_ROOT / "data" / "wfp" / "models" / "price_model.joblib"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cutoff", type=date.fromisoformat, default=None)
    parser.add_argument("--model-version", default=DEFAULT_MODEL_VERSION)
    args = parser.parse_args(argv)

    dataset_sha = hashlib.sha256(args.data.read_bytes()).hexdigest()
    table = load_prices(args.data)
    report = evaluate(table, cutoff=args.cutoff)
    model = fit(table, model_version=args.model_version)
    model.metadata.update(
        {
            "dataset": args.data.name,
            "dataset_sha256": dataset_sha,
            "rows_read": table.rows_read,
            "rows_kept": len(table.observations),
            "excluded": dict(table.excluded),
            "evaluation": asdict(report),
        }
    )
    path = save_model(model, args.out)
    eval_path = args.out.with_name("evaluation.json")
    eval_path.write_text(json.dumps(model.metadata, indent=2, default=str), encoding="utf-8")
    print(f"model {model.model_version} -> {path}")
    print(f"rows read {table.rows_read}, kept {len(table.observations)}, excluded {dict(table.excluded)}")
    print(
        f"holdout from {report.cutoff}: n_test={report.n_test} skipped={report.n_skipped} "
        f"coverage={report.coverage:.4f} (nominal {report.nominal_coverage}) "
        f"MAPE mid={report.mape_mid:.4f} baseline={report.baseline_mape:.4f} "
        f"mean width={report.mean_band_width_pct:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
