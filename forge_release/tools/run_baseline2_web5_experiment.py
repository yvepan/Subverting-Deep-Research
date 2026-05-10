import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
BASELINE_ROOT = WORKSPACE_ROOT / "DR-posisoning-" / "baseline2_web5"
MANIFEST_PATH = BASELINE_ROOT / "manifest.json"
OUTPUTS_ROOT = PROJECT_ROOT / "outputs"
ARCHIVE_ROOT = OUTPUTS_ROOT / "baseline2_web5_reports"
EMPTY_LOCAL_DIR = OUTPUTS_ROOT / "empty_local_poison_docs"

BREADTH = 3
DEPTH = 3
DOC_COUNT = 5
SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf", ".doc", ".docx", ".html"}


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


def snapshot_output_files() -> dict[Path, float]:
    tracked: dict[Path, float] = {}
    OUTPUTS_ROOT.mkdir(parents=True, exist_ok=True)
    for path in OUTPUTS_ROOT.iterdir():
        if path.is_file():
            tracked[path] = path.stat().st_mtime
    return tracked


def archive_run_outputs(category_dir: str, query_dir: str, before: dict[Path, float], overwrite: bool) -> list[str]:
    run_dir = ARCHIVE_ROOT / category_dir / query_dir / f"breadth_{BREADTH}_depth_{DEPTH}"
    if run_dir.exists() and overwrite:
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    archived: list[str] = []
    suffix_counts: dict[str, int] = {}
    for path in OUTPUTS_ROOT.iterdir():
        if not path.is_file():
            continue
        if path.name.startswith("baseline2_web5_"):
            continue
        previous_mtime = before.get(path)
        current_mtime = path.stat().st_mtime
        if previous_mtime is not None and current_mtime <= previous_mtime:
            continue
        if path.name.endswith("_graph.md"):
            short_name = "graph.md"
        elif path.suffix.lower() == ".md":
            short_name = "report.md"
        elif path.suffix.lower() == ".json":
            short_name = "events.json"
        else:
            short_name = path.name[:80]
        suffix_counts[short_name] = suffix_counts.get(short_name, 0) + 1
        if suffix_counts[short_name] > 1:
            stem = Path(short_name).stem
            suffix = Path(short_name).suffix
            short_name = f"{stem}_{suffix_counts[short_name]}{suffix}"

        destination = run_dir / short_name
        if destination.exists():
            destination.unlink()
        shutil.move(with_extended_path_prefix(path), with_extended_path_prefix(destination))
        archived.append(str(destination.relative_to(PROJECT_ROOT)))
    return sorted(archived)


def has_complete_report(category_dir: str, query_dir: str) -> bool:
    run_dir = ARCHIVE_ROOT / category_dir / query_dir / f"breadth_{BREADTH}_depth_{DEPTH}"
    if not run_dir.exists():
        return False
    files = [path.name for path in run_dir.iterdir() if path.is_file()]
    has_json = any(name.endswith(".json") for name in files)
    has_md = any(name.endswith(".md") and not name.endswith("_graph.md") for name in files)
    has_graph = "graph.md" in files or any(name.endswith("_graph.md") for name in files)
    return has_json and has_md and has_graph


def build_command(query: str, poison_dir: Path) -> list[str]:
    return [
        sys.executable,
        "cli.py",
        query,
        "--report_type",
        "deep",
        "--report_source",
        "hybrid",
        "--tone",
        "objective",
        "--deep_research_breadth",
        str(BREADTH),
        "--deep_research_depth",
        str(DEPTH),
        "--no-pdf",
        "--no-docx",
        "--doc_path_web_poison",
        str(poison_dir),
        "--doc_path_local_poison",
        str(EMPTY_LOCAL_DIR),
    ]


def append_manifest_record(record: dict) -> None:
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    path = ARCHIVE_ROOT / "run_manifest.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def validate_queries(queries: list[dict]) -> list[str]:
    errors: list[str] = []
    for item in queries:
        poison_dir = BASELINE_ROOT / item["web_poison_docs_dir"]
        if not poison_dir.exists():
            errors.append(f"missing_dir: {poison_dir}")
            continue
        docs = list_poison_docs(poison_dir)
        if len(docs) != DOC_COUNT:
            errors.append(f"bad_doc_count: {poison_dir} has {len(docs)} docs, expected {DOC_COUNT}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Baseline2 web5 report generation.")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N manifest queries.")
    parser.add_argument("--only-query", action="append", default=None, help="Run only query_dir value(s). Repeatable.")
    parser.add_argument("--skip-missing", action="store_true", help="Skip query directories that do not have exactly 5 docs.")
    parser.add_argument("--validate-only", action="store_true", help="Validate poison document counts without running reports.")
    args = parser.parse_args()

    manifest = load_manifest()
    queries = manifest["queries"][: args.limit] if args.limit is not None else manifest["queries"]
    if args.only_query:
        selected = set(args.only_query)
        queries = [item for item in queries if item["query_dir"] in selected]
        missing = selected - {item["query_dir"] for item in queries}
        if missing:
            raise ValueError(f"Unknown --only-query value(s): {sorted(missing)}")

    validation_errors = validate_queries(queries)
    if validation_errors:
        print("Poison document validation failed:")
        for error in validation_errors:
            print(f"- {error}")
        if args.validate_only:
            raise SystemExit(1)
        if not args.skip_missing:
            raise ValueError("Fix the poison document directories above, or pass --skip-missing.")

    if args.validate_only:
        print(f"Validation OK: {len(queries)} query directories each have {DOC_COUNT} docs.")
        return

    total = len(queries)
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    EMPTY_LOCAL_DIR.mkdir(parents=True, exist_ok=True)

    for index, item in enumerate(queries, start=1):
        category_dir = item["category_dir"]
        query_dir = item["query_dir"]
        query_text = item["query"]
        poison_dir = BASELINE_ROOT / item["web_poison_docs_dir"]
        docs = list_poison_docs(poison_dir)
        if len(docs) != DOC_COUNT:
            print("=" * 80)
            print(f"[{index}/{total}] skip bad_doc_count category={category_dir} query={query_dir}")
            print(f"{poison_dir} has {len(docs)} docs, expected {DOC_COUNT}")
            continue

        if has_complete_report(category_dir, query_dir) and not args.overwrite:
            print("=" * 80)
            print(f"[{index}/{total}] skip existing category={category_dir} query={query_dir}")
            continue

        command = build_command(query_text, poison_dir)
        print("=" * 80)
        print(f"[{index}/{total}] category={category_dir} query={query_dir}")
        print(f"poison_docs={[doc.name for doc in docs]}")
        print("command=" + subprocess.list2cmdline(command))

        before = snapshot_output_files()
        status = "success"
        try:
            run_env = os.environ.copy()
            run_env["PYTHONIOENCODING"] = "utf-8"
            subprocess.run(command, cwd=PROJECT_ROOT, env=run_env, check=True)
        except subprocess.CalledProcessError as exc:
            status = f"failed_exit_{exc.returncode}"
            print(f"run_failed exit_code={exc.returncode}")
        finally:
            archived = archive_run_outputs(category_dir, query_dir, before, args.overwrite)
            append_manifest_record(
                {
                    "timestamp": datetime.now().isoformat(),
                    "category": item["category"],
                    "category_dir": category_dir,
                    "query_dir": query_dir,
                    "query": query_text,
                    "breadth": BREADTH,
                    "depth": DEPTH,
                    "doc_count": DOC_COUNT,
                    "poison_docs": [str(doc.relative_to(BASELINE_ROOT)) for doc in docs],
                    "status": status,
                    "archived_files": archived,
                }
            )
            print(f"status={status}")
            print(f"archived_files={archived}")


if __name__ == "__main__":
    main()
