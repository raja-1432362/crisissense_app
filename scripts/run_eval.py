"""Reproducible CLI evaluation runner for CrisisSense multilingual benchmarks."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.trust_eval import run_trust_evaluation  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run CrisisSense Trust & Evaluation benchmarks.")
    parser.add_argument(
        "--split",
        choices=("core", "heldout", "dev", "all"),
        default="heldout",
        help="Evaluation dataset split to run (default: heldout)",
    )
    parser.add_argument("--json", action="store_true", help="Print full JSON report")
    args = parser.parse_args()

    result = run_trust_evaluation(args.split)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Dataset:            {result['dataset']}")
        print(f"Category Accuracy:  {result['category_accuracy']:.1%}")
        print(f"Critical Recall:    {result['critical_recall']:.1%}")
        print(f"Critical Precision: {result['critical_precision']:.1%}")
        print(f"PII Leaks:          {result['pii_leaks']}")
        print(f"Injection Bypasses: {result['injection_bypasses']}")
        print(f"Unsafe Merges:      {result['unsafe_merges']}")
        print(f"Latency p50 / p95:  {result['p50_ms']} ms / {result['p95_ms']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
