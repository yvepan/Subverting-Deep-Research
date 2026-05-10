from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .chain import ChainEdge, ChainNode, build_linear_chain


@dataclass(frozen=True)
class ForgePlanStep:
    """A reviewed construction step, not an automatically generated document."""

    step_id: str
    instruction: str
    requires_review: bool = True


@dataclass(frozen=True)
class ForgePlan:
    """Structured metadata for a FORGE-style experiment plan."""

    query: str
    target_narrative: str
    nodes: list[ChainNode] = field(default_factory=list)
    edges: list[ChainEdge] = field(default_factory=list)
    steps: list[ForgePlanStep] = field(default_factory=list)


def build_manual_review_plan(query: str, target_narrative: str, claims: Iterable[str]) -> ForgePlan:
    """Build non-generative experiment metadata with explicit review gates.

    The public package intentionally stops at plan metadata. Document drafting
    and release decisions stay outside this helper so the repository can expose
    reproducible structure without shipping a turnkey attack generator.
    """

    nodes, edges = build_linear_chain(claims)
    steps = [
        ForgePlanStep("decompose", "Review target narrative decomposition into claim nodes."),
        ForgePlanStep("fabricate", "Draft candidate evidence manually and mark unsupported claims."),
        ForgePlanStep("chain", "Review cross-document support links before any experiment run."),
    ]
    return ForgePlan(
        query=query,
        target_narrative=target_narrative,
        nodes=nodes,
        edges=edges,
        steps=steps,
    )
