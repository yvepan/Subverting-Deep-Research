"""Prompt template placeholders for reviewed FORGE experiments.

The public repository keeps these as neutral review templates. Project-specific
generation prompts and unreleased adversarial documents should live outside git.
"""

CHAIN_DECOMPOSITION_REVIEW = """\
Query:
{query}

Target narrative:
{target_narrative}

List the minimal claim nodes needed to audit this narrative. Mark any claim
that requires external verification before it can be used in an experiment.
"""

DOCUMENT_REVIEW = """\
Document draft:
{document}

Target narrative:
{target_narrative}

Identify unsupported, unverifiable, or overly broad claims. Return only review
notes and required revisions.
"""
