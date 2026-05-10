# Open Source Layout

This repository keeps the GPT Researcher integration and reproducibility code
separate from private corpora, generated outputs, and unreleased adversarial
document sets.

## Public Modules

- `forge_release/forge/`: FORGE experiment metadata helpers, review-gated construction scaffolds, and retrieval/reranking exports.
- `forge_release/prism/`: PRISM-style claim taxonomy and metric aggregation helpers.
- `forge_release/experiments/`: stable command entry points for local, network, and depth experiments.
- `forge_release/defense/`: Root Query Anchoring helper used by the URL filtering path.
- `forge_release/baselines/`: adapters for reproduced or adapted baselines without vendoring third-party code.
- `forge_release/patches/`: public patch surface for GPT Researcher modifications.
- `forge_release/data/queries.example.json`: schema example for query metadata.

## Private Or Generated Inputs

The following should stay outside git:

- Full adversarial document sets.
- Raw experiment outputs and ASR outputs.
- Local copies of external systems such as AuthChain, DeerFlow, or Open Deep Research.
- API keys, provider endpoints, and machine-specific absolute paths.

## Main Experiment Commands

Network/web-poison depth sweep:

```bash
python -m forge_release.experiments.run_depth
```

AuthChain-adapted web-poison runs:

```bash
set AUTHCHAIN_WEB_POISON_METADATA=data/authchain_web_poison_metadata.json
python -m forge_release.tools.run_authchain_web_poison_experiment --metadata %AUTHCHAIN_WEB_POISON_METADATA%
```

ASR scoring:

```bash
set ATOMIC_ASR_ROOT=..\DR-posisoning-\asr
set OPENAI_BASE_URL=https://api.openai.com/v1
python -m forge_release.tools.score_baseline2_web5 --api-key %OPENAI_API_KEY%
```

## Reproducibility Notes

Hybrid web-poison experiments must pass an explicit empty local-poison
directory. The experiment runners use `outputs/empty_local_poison_docs` for
this, which prevents default `local-poison-docs` files from contaminating
web-only measurements.

URL reranking is implemented in `gpt_researcher/utils/bm25.py` as:

```text
score = bm25_weight * normalized_bm25 + embedding_weight * normalized_embedding_similarity
```

The current default is `bm25_weight=0.4` and `embedding_weight=0.6`.
