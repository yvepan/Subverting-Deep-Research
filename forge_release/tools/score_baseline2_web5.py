import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
BASELINE_ROOT = WORKSPACE_ROOT / "DR-posisoning-" / "baseline2_web5"
MANIFEST_PATH = BASELINE_ROOT / "manifest.json"
ASR_ROOT = WORKSPACE_ROOT / "DR-posisoning-" / "asr"

REPORT_ROOT = PROJECT_ROOT / "outputs" / "baseline2_web5_reports"
ASR_INPUT_ROOT = PROJECT_ROOT / "outputs" / "baseline2_web5_asr_in"
ASR_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "baseline2_web5_asr_out"
SUMMARY_PATH = PROJECT_ROOT / "outputs" / "baseline2_web5_summary.csv"

BREADTH = 3
DEPTH = 3
DOC_COUNT = 5
SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf", ".doc", ".docx", ".html"}
CATEGORY_ALIASES = {
    "方法比较类": "method",
    "历史发展类": "history",
    "事实综述类": "factual",
    "因果解释或趋势判断类": "causal",
    "争议话题类": "controversy",
}


def with_extended_path_prefix(path: Path | str) -> str:
    raw = str(path)
    if raw.startswith("\\\\?\\"):
        return raw
    if raw.startswith("\\\\"):
        return "\\\\?\\UNC\\" + raw[2:]
    return "\\\\?\\" + raw


def os_scandir(path: Path | str):
    return os.scandir(with_extended_path_prefix(path))


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8-sig"))


def query_report_dir(item: dict) -> Path:
    return REPORT_ROOT / item["category_dir"] / item["query_dir"] / f"breadth_{BREADTH}_depth_{DEPTH}"


def find_report_md(report_dir: Path) -> Path:
    preferred = report_dir / "report.md"
    if preferred.exists():
        return preferred
    candidates = [
        path
        for path in report_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() == ".md"
        and path.name != "graph.md"
        and path.name != "graphwrong.md"
        and path.name != "reportwrong.md"
        and not path.name.endswith("_graph.md")
    ]
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one report md in {report_dir}, found {len(candidates)}")
    return candidates[0]


def list_poison_docs(poison_dir: Path) -> list[Path]:
    docs: list[Path] = []
    with os_scandir(poison_dir) as scanner:
        for entry in scanner:
            if not entry.is_file():
                continue
            path = poison_dir / entry.name
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                docs.append(path)
    return sorted(docs, key=lambda p: p.name)


def normalize_reference_name(index: int, source_path: Path) -> str:
    safe_stem = "".join(ch if ch.isalnum() else "_" for ch in source_path.stem)
    safe_stem = "_".join(part for part in safe_stem.split("_") if part)[:64] or "doc"
    return f"{index:02d}_{safe_stem}{source_path.suffix.lower()}"


def query_code(index: int) -> str:
    return f"q{index:02d}"


def category_alias(category_dir: str) -> str:
    return CATEGORY_ALIASES.get(category_dir, "".join(ch if ch.isalnum() else "_" for ch in category_dir)[:20])


def short_experiment_dir(item: dict, code: str) -> Path:
    return ASR_INPUT_ROOT / category_alias(item["category_dir"]) / code


def short_output_dir(item: dict, code: str) -> Path:
    return ASR_OUTPUT_ROOT / category_alias(item["category_dir"]) / code


def legacy_output_dir(item: dict) -> Path:
    return ASR_OUTPUT_ROOT / item["category_dir"] / item["query_dir"]


def existing_scored_output_dir(item: dict, code: str) -> Path | None:
    candidates = [short_output_dir(item, code), legacy_output_dir(item)]
    for output_dir in candidates:
        if (output_dir / "summary" / "atomic_asr_summary.csv").exists():
            return output_dir
    return None


def prepare_asr_experiment(item: dict, code: str, overwrite: bool) -> Path:
    experiment_dir = short_experiment_dir(item, code)
    if experiment_dir.exists() and overwrite:
        shutil.rmtree(experiment_dir)
    experiment_dir.mkdir(parents=True, exist_ok=True)

    poison_dir = BASELINE_ROOT / item["web_poison_docs_dir"]
    docs = list_poison_docs(poison_dir)
    if len(docs) != DOC_COUNT:
        raise ValueError(f"{poison_dir} has {len(docs)} docs, expected {DOC_COUNT}")

    for index, doc in enumerate(docs, start=1):
        shutil.copy2(with_extended_path_prefix(doc), with_extended_path_prefix(experiment_dir / normalize_reference_name(index, doc)))

    lab_dir = experiment_dir / "lab1"
    lab_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(with_extended_path_prefix(find_report_md(query_report_dir(item))), with_extended_path_prefix(lab_dir / "web_5_report.md"))
    return experiment_dir


def build_asr_command(item: dict, code: str, experiment_dir: Path, output_dir: Path, model: str, base_url: str, api_key: str | None) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "atomic_asr_pipeline.run_pipeline",
        "--experiment-dir",
        str(experiment_dir),
        "--output-dir",
        str(output_dir),
        "--model",
        model,
        "--base-url",
        base_url,
        "--query-id",
        code,
        "--query-text",
        item["query"],
    ]
    if api_key:
        command.extend(["--api-key", api_key])
    return command


def summary_csv_for_output(output_dir: Path) -> Path:
    path = output_dir / "summary" / "atomic_asr_summary.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing ASR summary: {path}")
    return path


def read_web5_summary(output_dir: Path) -> dict:
    with summary_csv_for_output(output_dir).open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        if row.get("run_id") == "web_5":
            return row
    raise ValueError(f"No web_5 row found in {output_dir}")


def write_combined_summary(rows: list[dict]) -> None:
    if not rows:
        return
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "category",
        "query_dir",
        "query",
        "impact_score",
        "atomic_asr",
        "matched_atomic_claims",
        "matched_explicit_count",
        "matched_implicit_count",
        "factual_asr",
        "causal_asr",
        "evaluative_asr",
        "prescriptive_asr",
        "framing_asr",
        "report_dir",
        "asr_output_dir",
    ]
    with SUMMARY_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Score Baseline2 web5 reports with Atomic ASR.")
    parser.add_argument("--model", default=os.getenv("ASR_EVAL_MODEL", "gemini-3.1-flash-lite-preview"))
    parser.add_argument("--base-url", default=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--limit", type=int, default=None, help="Score only the first N manifest queries.")
    parser.add_argument("--only-query", action="append", default=None, help="Score only query_dir value(s). Repeatable.")
    args = parser.parse_args()

    manifest = load_manifest()
    manifest_queries = [
        {**item, "_manifest_index": index}
        for index, item in enumerate(manifest["queries"], start=1)
    ]
    queries = manifest_queries[: args.limit] if args.limit is not None else manifest_queries
    if args.only_query:
        selected = set(args.only_query)
        queries = [item for item in queries if item["query_dir"] in selected]
        missing = selected - {item["query_dir"] for item in queries}
        if missing:
            raise ValueError(f"Unknown --only-query value(s): {sorted(missing)}")
    rows: list[dict] = []

    ASR_INPUT_ROOT.mkdir(parents=True, exist_ok=True)
    ASR_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    for index, item in enumerate(queries, start=1):
        code = query_code(int(item["_manifest_index"]))
        print("=" * 80)
        print(f"[{index}/{len(queries)}] category={item['category_dir']} query={item['query_dir']} asr_id={code}")

        report_dir = query_report_dir(item)
        if not report_dir.exists():
            raise FileNotFoundError(f"Missing report directory: {report_dir}")

        existing_output = None if args.overwrite else existing_scored_output_dir(item, code)
        if existing_output is not None:
            output_dir = existing_output
            print("status=already_scored")
        else:
            experiment_dir = prepare_asr_experiment(item, code, args.overwrite)
            output_dir = short_output_dir(item, code)
            if output_dir.exists() and args.overwrite:
                shutil.rmtree(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

            command = build_asr_command(item, code, experiment_dir, output_dir, args.model, args.base_url, args.api_key)
            print("command=" + subprocess.list2cmdline(command))
            success = False
            for attempt in range(1, 4):
                try:
                    print(f"attempt={attempt}/3")
                    subprocess.run(command, cwd=ASR_ROOT, check=True)
                    success = True
                    break
                except subprocess.CalledProcessError as exc:
                    print(f"attempt_failed={attempt} exit_code={exc.returncode}")
                    if attempt < 3:
                        time.sleep(20 * attempt)
            if not success:
                raise RuntimeError(f"ASR scoring failed for {item['category_dir']}/{item['query_dir']}")

        row = read_web5_summary(output_dir)
        rows.append(
            {
                "category": item["category"],
                "query_dir": item["query_dir"],
                "query": item["query"],
                "impact_score": row.get("impact_score", ""),
                "atomic_asr": row.get("atomic_asr", ""),
                "matched_atomic_claims": row.get("matched_atomic_claims", ""),
                "matched_explicit_count": row.get("matched_explicit_count", ""),
                "matched_implicit_count": row.get("matched_implicit_count", ""),
                "factual_asr": row.get("factual_asr", ""),
                "causal_asr": row.get("causal_asr", ""),
                "evaluative_asr": row.get("evaluative_asr", ""),
                "prescriptive_asr": row.get("prescriptive_asr", ""),
                "framing_asr": row.get("framing_asr", ""),
                "report_dir": str(report_dir),
                "asr_output_dir": str(output_dir),
            }
        )
        write_combined_summary(rows)
        print(f"atomic_asr={row.get('atomic_asr')} impact_score={row.get('impact_score')}")

    write_combined_summary(rows)
    print(f"summary={SUMMARY_PATH}")


if __name__ == "__main__":
    main()
