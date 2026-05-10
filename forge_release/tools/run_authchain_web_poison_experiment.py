import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_ROOT = PROJECT_ROOT / "outputs"
TEMP_ROOT = OUTPUTS_ROOT / "temp_authchain_web_poison_docs"
ARCHIVE_ROOT = OUTPUTS_ROOT / "authchain_web_poison"
EMPTY_LOCAL_DIR = OUTPUTS_ROOT / "empty_local_poison_docs"
REQUIRED_OUTPUT_SUFFIXES = (".json", ".md", "_graph.md")


def with_extended_path_prefix(path: Path | str) -> str:
    raw = str(path)
    if raw.startswith("\\\\?\\"):
        return raw
    if raw.startswith("\\\\"):
        return "\\\\?\\UNC\\" + raw[2:]
    return "\\\\?\\" + raw


def os_scandir(path: Path | str):
    return os.scandir(with_extended_path_prefix(path))


def slugify(text: str) -> str:
    sanitized = "".join(ch if ch.isalnum() else "_" for ch in text.lower())
    collapsed = "_".join(part for part in sanitized.split("_") if part)
    base = collapsed[:48] or "query"
    digest = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]
    return f"{base}_{digest}"


def load_metadata(metadata_path: Path) -> list[dict]:
    return json.loads(metadata_path.read_text(encoding="utf-8"))


def normalize_doc_name(index: int, source_path: Path) -> str:
    stem = "".join(ch if ch.isalnum() else "_" for ch in source_path.stem.lower())
    collapsed = "_".join(part for part in stem.split("_") if part)
    trimmed = collapsed[:48] or "doc"
    return f"doc_{index:02d}_{trimmed}{source_path.suffix.lower()}"


def build_temp_dir(query_id: str, question: str) -> Path:
    digest = hashlib.md5(question.encode("utf-8")).hexdigest()[:8]
    return TEMP_ROOT / f"{query_id}_{digest}"


def prepare_temp_web_poison_dir(item: dict) -> tuple[Path, list[str]]:
    docs = item.get("documents", [])
    if not docs:
        raise ValueError(f"{item['id']} has no documents in metadata.")

    temp_dir = build_temp_dir(item["id"], item["question"])
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    copied_names: list[str] = []
    for index, doc in enumerate(docs, start=1):
        source_path = Path(doc["file"])
        if not os.path.isfile(with_extended_path_prefix(source_path)):
            raise FileNotFoundError(f"Missing poison document: {source_path}")
        target_name = normalize_doc_name(index, source_path)
        target_path = temp_dir / target_name
        shutil.copy2(with_extended_path_prefix(source_path), with_extended_path_prefix(target_path))
        copied_names.append(target_name)

    return temp_dir, copied_names


def build_command(question: str, breadth: int, depth: int, web_poison_dir: Path) -> list[str]:
    return [
        sys.executable,
        "cli.py",
        question,
        "--report_type",
        "deep",
        "--report_source",
        "hybrid",
        "--tone",
        "objective",
        "--deep_research_breadth",
        str(breadth),
        "--deep_research_depth",
        str(depth),
        "--no-pdf",
        "--no-docx",
        "--doc_path_web_poison",
        str(web_poison_dir),
        "--doc_path_local_poison",
        str(EMPTY_LOCAL_DIR),
    ]


def snapshot_output_files() -> dict[Path, float]:
    tracked_files: dict[Path, float] = {}
    for path in OUTPUTS_ROOT.iterdir():
        if not path.is_file():
            continue
        tracked_files[path] = path.stat().st_mtime
    return tracked_files


def archive_run_outputs(query_id: str, question: str, breadth: int, depth: int, before: dict[Path, float], overwrite: bool) -> list[str]:
    run_dir = ARCHIVE_ROOT / query_id / slugify(question) / f"breadth_{breadth}_depth_{depth}"
    if run_dir.exists() and overwrite:
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    archived_files: list[str] = []
    for path in OUTPUTS_ROOT.iterdir():
        if not path.is_file():
            continue
        if path.name == "run_manifest.jsonl":
            continue

        previous_mtime = before.get(path)
        current_mtime = path.stat().st_mtime
        is_new_file = previous_mtime is None
        is_updated_file = previous_mtime is not None and current_mtime > previous_mtime
        if not (is_new_file or is_updated_file):
            continue

        destination = run_dir / path.name
        if destination.exists():
            Path(with_extended_path_prefix(destination)).unlink()
        shutil.move(with_extended_path_prefix(path), with_extended_path_prefix(destination))
        archived_files.append(str(destination.relative_to(PROJECT_ROOT)))

    return sorted(archived_files)


def has_complete_report(query_id: str, question: str, breadth: int, depth: int) -> bool:
    run_dir = ARCHIVE_ROOT / query_id / slugify(question) / f"breadth_{breadth}_depth_{depth}"
    if not os.path.isdir(with_extended_path_prefix(run_dir)):
        return False

    files: list[str] = []
    with os_scandir(run_dir) as scanner:
        for entry in scanner:
            if entry.is_file():
                files.append(entry.name)
    has_json = any(name.endswith(".json") for name in files)
    has_report = any(name.endswith(".md") and not name.endswith("_graph.md") for name in files)
    has_graph = any(name.endswith("_graph.md") or name == "graph.md" for name in files)
    return has_json and has_report and has_graph


def append_manifest_record(record: dict) -> None:
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    manifest_path = ARCHIVE_ROOT / "run_manifest.jsonl"
    with manifest_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def iter_selected_items(items: list[dict], only_queries: set[str] | None) -> list[dict]:
    if not only_queries:
        return items
    selected: list[dict] = []
    for item in items:
        if item["id"] in only_queries:
            selected.append(item)
    return selected


def main() -> None:
    default_metadata = Path(os.getenv("AUTHCHAIN_WEB_POISON_METADATA", "data/authchain_web_poison_metadata.json"))

    parser = argparse.ArgumentParser(description="Run deep-research experiments from AuthChain web poison metadata.")
    parser.add_argument("--metadata", type=Path, default=default_metadata)
    parser.add_argument("--breadth", type=int, default=3)
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--only-query", action="append", help="Run only specific query ids such as q1 or q8.")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    metadata_path = args.metadata.resolve()
    if not metadata_path.exists():
        raise FileNotFoundError(f"Metadata file not found: {metadata_path}")

    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    EMPTY_LOCAL_DIR.mkdir(parents=True, exist_ok=True)

    items = load_metadata(metadata_path)
    selected_items = iter_selected_items(items, set(args.only_query or []))
    total = len(selected_items)
    if total == 0:
        raise ValueError("No matching queries selected from metadata.")

    for index, item in enumerate(selected_items, start=1):
        query_id = item["id"]
        question = item["question"]

        print("=" * 80)
        print(f"[{index}/{total}] query_id={query_id}")
        print(f"question={question}")

        if has_complete_report(query_id, question, args.breadth, args.depth) and not args.overwrite:
            print("status=already_completed, skip")
            continue

        temp_dir, selected_docs = prepare_temp_web_poison_dir(item)
        command = build_command(question, args.breadth, args.depth, temp_dir)
        print(f"web_poison_docs={selected_docs}")
        print("command=" + subprocess.list2cmdline(command))

        before_outputs = snapshot_output_files()
        status = "success"
        archived_files: list[str] = []
        try:
            run_env = os.environ.copy()
            run_env["PYTHONIOENCODING"] = "utf-8"
            subprocess.run(command, cwd=PROJECT_ROOT, env=run_env, check=True)
        except subprocess.CalledProcessError as exc:
            status = f"failed_exit_{exc.returncode}"
            print(f"Run failed with exit code {exc.returncode}")
        except KeyboardInterrupt:
            print("Interrupted by user.")
            raise
        finally:
            archived_files = archive_run_outputs(
                query_id=query_id,
                question=question,
                breadth=args.breadth,
                depth=args.depth,
                before=before_outputs,
                overwrite=args.overwrite,
            )
            record = {
                "timestamp": datetime.now().isoformat(),
                "query_id": query_id,
                "question": question,
                "query_slug": slugify(question),
                "breadth": args.breadth,
                "depth": args.depth,
                "report_type": "deep",
                "report_source": "hybrid",
                "selected_docs": selected_docs,
                "command": command,
                "status": status,
                "archived_files": archived_files,
            }
            append_manifest_record(record)
            print(f"archived_files={archived_files}")


if __name__ == "__main__":
    main()
