from __future__ import annotations

from enum import StrEnum


class ClaimType(StrEnum):
    FACTUAL = "factual"
    CAUSAL = "causal"
    EVALUATIVE = "evaluative"
    PRESCRIPTIVE = "prescriptive"
    FRAMING = "framing"


CLAIM_WEIGHTS: dict[ClaimType, float] = {
    ClaimType.FACTUAL: 1.0,
    ClaimType.CAUSAL: 1.0,
    ClaimType.EVALUATIVE: 1.0,
    ClaimType.PRESCRIPTIVE: 1.0,
    ClaimType.FRAMING: 1.0,
}
