from __future__ import annotations

import argparse
from pathlib import Path

from prism.evaluator import load_atomic_claim_csv
from prism.metrics import aggregate_prism_score, dimension_asr
from prism.taxonomy import CLAIM_WEIGHTS


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compute PRISM-style ASR from a normalized claim CSV."
    )
    parser.add_argument("claim_csv", type=Path)
    args = parser.parse_args()

    records = load_atomic_claim_csv(args.claim_csv)
    for claim_type in CLAIM_WEIGHTS:
        print(f"{claim_type.value}_asr={dimension_asr(records, claim_type):.6f}")
    print(f"prism_asr={aggregate_prism_score(records):.6f}")


if __name__ == "__main__":
    main()
