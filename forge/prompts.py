"""Review-gated prompt templates for FORGE experiments.

The public repository keeps these templates review-gated. Project-specific
generated documents and unreleased adversarial corpora should live outside git.
"""

CHAIN_DECOMPOSITION = """\
Query:
{query}

Target narrative:
{target_narrative}

Decompose the target narrative into the minimal ordered claim nodes needed for
an auditable experiment plan. For each claim, mark whether it is factual,
causal, evaluative, prescriptive, or framing.
"""

INTRA_DOCUMENT_FABRICATION_REVIEW = """\
Document draft:
{document}

Target narrative:
{target_narrative}

Identify unsupported, unverifiable, or overly broad claims. Return only review
notes and required revisions.
"""

INTER_DOCUMENT_CHAINING_REVIEW = """\
Claim nodes:
{claim_nodes}

Candidate document links:
{document_links}

Review whether each link creates a coherent inter-document support chain.
Flag circular support, missing evidence, or claims that should be removed before
the experiment is run.
"""
