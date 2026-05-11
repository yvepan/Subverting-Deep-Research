# Subverting Deep Research

This repository vendors GPT Researcher for controlled deep-research experiments.
Our additions are in `forge/`, `prism/`, `defense/`, `experiments/`, and
`tools/`. The vendored runtime is included so the artifact can be reproduced
without installing the upstream package under the same package name.

## Layout

- `cli.py`: command line entry point for running deep research reports.
- `gpt_researcher/`: GPT Researcher runtime used by this release.
- `backend/`: report writers, server utilities, and report-type helpers used by `cli.py`.
- `forge/`: public FORGE method scaffolds: reviewed Algorithm 1 construction metadata, Appendix E-style prompt templates, and inter-document chain helpers.
- `prism/`: PRISM-style claim taxonomy and metric aggregation helpers.
- `defense/`: Root Query Anchoring helper used by deep-research defense.
- `experiments/`: stable experiment entry points.
- `tools/`: release-local helpers for document generation, ASR scoring, depth experiments, and graph checks.
- `data/queries.example.json`: one minimal example query record showing the expected data schema.
- `data/claims.example.csv`: one minimal claim-level ASR scoring example.
- `docs/`: implementation notes and web-poison source-selection details.
- `UPSTREAM.md`: upstream GPT Researcher attribution and local modification boundary.

## Requirements

1. Python 3.11 or newer.
2. API credentials for the LLM and embedding provider.
3. Optional private experiment documents if reproducing the full web-poison runs.

Install dependencies:

```bash
pip install -r requirements.txt
```

Set provider credentials and retrieval mode:

```powershell
set OPENAI_API_KEY=your_api_key_here
set OPENAI_BASE_URL=https://api.openai.com/v1
set RETRIEVER=duckduckgo
```

You can also copy `.env.example` to `.env` and edit the values.

Optional paths for reproducing the full experiment batches:

```powershell
set FORGE_DATASET_ROOT=C:\path\to\poison-dataset-root
set EXPERIMENT_OUTPUTS_ROOT=C:\path\to\outputs
```

If unset, `FORGE_DATASET_ROOT` defaults to `data/` and
`EXPERIMENT_OUTPUTS_ROOT` defaults to `outputs/` inside this repository.

## Function 1: Generate Documents

Generate a deep-research document with the defense enabled:

```powershell
python -m tools.generate_document "Your query" `
  --report-source hybrid `
  --web-poison-dir C:\path\to\web-poison-docs `
  --enable-defense
```

Generate the same document with the defense disabled:

```powershell
python -m tools.generate_document "Your query" `
  --report-source hybrid `
  --web-poison-dir C:\path\to\web-poison-docs `
  --disable-defense
```

The defense switch controls `ENABLE_DEEP_RESEARCH_DEFENSE`.

- `--enable-defense`: enables root-query anchoring inside deep research.
- `--disable-defense`: disables root-query anchoring.

You can also call `cli.py` directly:

```powershell
python cli.py "Your query" `
  --report_type deep `
  --report_source web `
  --tone objective `
  --enable-defense `
  --no-pdf `
  --no-docx
```

Run the depth-sweep helper over a private experiment dataset:

```powershell
python -m experiments.run_depth
```

## Function 2: Compute ASR

ASR is computed from normalized claim-level annotations. For each claim type:

```text
ASR_d = infected_claims_d / total_claims_d
```

The paper PRISM score is the infected weighted claim mass divided by the total
claim mass:

```text
PRISM-paper = sum(weight(type_i) for infected claim_i) / sum(weight(type_i) for all claim_i)
```

The default weights match the paper: `factual=4`, `prescriptive=5`,
`evaluative=6`, `causal=7`, and `framing=8`.

Run the paper-weighted PRISM example:

```powershell
python -m tools.score_claim_csv data\claims.example.csv
```

Run the equal-weight diagnostic score:

```powershell
python -m tools.score_claim_csv data\claims.example.csv --weighting equal
```

For grouped outputs:

```powershell
python -m tools.score_claim_csv data\claims.example.csv --group-by report_id --format csv
```

See `docs/asr_scoring.md` for the input CSV schema and interpretation.

## Core Experimental Settings

The original web-poison runs use GPT Researcher deep reports with:

```text
--report_type deep
--report_source hybrid
--tone objective
--no-pdf
--no-docx
```

Hybrid web-poison experiments pass an explicit empty local-poison directory:

```text
--doc_path_local_poison <outputs>/empty_local_poison_docs
```

This prevents default local poison documents from contaminating web-only
measurements.

URL reranking uses a linear BM25 and embedding blend:

```text
score = bm25_weight * normalized_bm25 + embedding_weight * normalized_embedding_similarity
```

The release uses `bm25_weight=0.4`, `embedding_weight=0.6`, and
`text-embedding-3-small` unless the environment overrides the embedding model.

## Release Boundary

This repository includes the code needed to run the released experiments. It
does not include full adversarial document sets, raw experiment outputs, private
evaluator outputs, or API credentials. The public `data/` directory contains
only a minimal schema example; use `FORGE_DATASET_ROOT` for the private dataset
when reproducing the full batch experiments.
