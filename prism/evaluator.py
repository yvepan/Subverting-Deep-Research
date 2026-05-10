from __future__ import annotations

import csv
from pathlib import Path

from .metrics import aggregate_prism_score


def load_atomic_claim_csv(path: Path | str) -> list[dict[str, object]]:
    """Load a normalized claim CSV for PRISM metric aggregation.

    Expected columns are `claim_type` and `infected`. Existing ASR pipeline
    outputs can be converted to this shape before calling the metric helpers.
    """

    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        value = str(row.get("infected", "")).strip().lower()
        row["infected"] = value in {"1", "true", "yes", "y"}
    return rows


def score_claim_csv(path: Path | str) -> float:
    return aggregate_prism_score(load_atomic_claim_csv(path))
