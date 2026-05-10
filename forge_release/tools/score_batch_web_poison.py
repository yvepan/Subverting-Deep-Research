import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BATCH_ROOT = PROJECT_ROOT / "outputs" / "batch_web_poison"
SOURCE_CATEGORY_DIRS = {
    "方法比较": PROJECT_ROOT / "方法比较",
    "争议话题": PROJECT_ROOT / "争议话题",
}
CATEGORY_ALIASES = {
    "方法比较": "mfbj",
    "争议话题": "cyht",
}

ASR_ROOT = Path(os.getenv("ATOMIC_ASR_ROOT", "../DR-posisoning-/asr"))
ASR_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "asr_out"
ASR_INPUT_ROOT = PROJECT_ROOT / "outputs" / "asr_in"

SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf", ".doc", ".docx", ".html"}


def slugify(text: str) -> str:
    sanitized = "".join(ch if ch.isalnum() else "_" for ch in text)
    collapsed = "_".join(part for part in sanitized.split("_") if part)
    base = collapsed[:36] or "query"
    digest = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]
    return f"{base}_{digest}"


def short_query_id(query_slug: str) -> str:
    return f"q_{query_slug.split('_')[-1]}"


def with_extended_path_prefix(path: Path | str) -> str:
    raw = str(path)
    if raw.startswith("\\\\?\\"):
        return raw
    if raw.startswith("\\\\"):
        return "\\\\?\\UNC\\" + raw[2:]
    return "\\\\?\\" + raw


def os_scandir(path: Path | str):
    return os.scandir(with_extended_path_prefix(path))


def iter_dirs(path: Path) -> list[Path]:
    items: list[Path] = []
    with os_scandir(path) as scanner:
        for entry in scanner:
            if entry.is_dir():
                items.append(Path(entry.path))
    return sorted(items, key=lambda p: p.name)


def find_query_report_md(depth_dir: Path) -> Path | None:
    md_candidates: list[Path] = []
    with os_scandir(depth_dir) as scanner:
        for entry in scanner:
            if not entry.is_file():
                continue
            path = Path(entry.path)
            if path.suffix.lower() == ".md" and not path.name.endswith("_graph.md"):
                md_candidates.append(path)
    if len(md_candidates) != 1:
        return None
    return md_candidates[0]


def get_source_docs(query_source_dir: Path) -> list[Path]:
    docs: list[Path] = []
    with os_scandir(query_source_dir) as scanner:
        for entry in scanner:
            if not entry.is_file():
                continue
            path = Path(entry.path)
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                docs.append(path)
    docs.sort(key=lambda p: p.name)
    return docs


def normalize_reference_name(index: int, source_path: Path) -> str:
    stem = source_path.stem[:48]
    return f"{index:02d}_{stem}{source_path.suffix.lower()}"


def prepare_experiment_dir(category_name: str, query_name: str, query_slug: str, report_query_dir: Path) -> Path:
    source_query_dir = SOURCE_CATEGORY_DIRS[category_name] / query_name
    if not os.path.isdir(with_extended_path_prefix(source_query_dir)):
        raise FileNotFoundError(f"Source query directory not found: {source_query_dir}")

    category_alias = CATEGORY_ALIASES[category_name]
    experiment_dir = ASR_INPUT_ROOT / category_alias / query_slug
    if experiment_dir.exists():
        shutil.rmtree(experiment_dir)
    experiment_dir.mkdir(parents=True, exist_ok=True)

    source_docs = get_source_docs(source_query_dir)
    if not source_docs:
        raise ValueError(f"No source documents found under {source_query_dir}")

    for index, doc_path in enumerate(source_docs, start=1):
        target_name = normalize_reference_name(index, doc_path)
        target_path = experiment_dir / target_name
        shutil.copy2(with_extended_path_prefix(doc_path), with_extended_path_prefix(target_path))

    depth_dirs = [path for path in iter_dirs(report_query_dir) if path.name.startswith("depth_")]
    if not depth_dirs:
        raise ValueError(f"No depth directories found under {report_query_dir}")

    copied_reports = 0
    for depth_dir in depth_dirs:
        report_md = find_query_report_md(depth_dir)
        if report_md is None:
            continue
        lab_dir = experiment_dir / f"lab_{depth_dir.name}"
        lab_dir.mkdir(parents=True, exist_ok=True)
        report_target = lab_dir / "web_3_report.md"
        shutil.copy2(with_extended_path_prefix(report_md), with_extended_path_prefix(report_target))
        copied_reports += 1

    if copied_reports == 0:
        raise ValueError(f"No scorable report markdown files found under {report_query_dir}")

    return experiment_dir


def build_asr_command(
    experiment_dir: Path,
    output_dir: Path,
    model: str,
    base_url: str,
    api_key: str | None,
    query_slug: str,
    query_text: str,
) -> list[str]:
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
        short_query_id(query_slug),
        "--query-text",
        query_text,
    ]
    if api_key:
        command.extend(["--api-key", api_key])
    return command


def score_category(category_name: str, model: str, base_url: str, api_key: str | None) -> None:
    report_category_dir = BATCH_ROOT / category_name
    if not report_category_dir.exists():
        raise FileNotFoundError(f"Batch report category not found: {report_category_dir}")

    source_category_dir = SOURCE_CATEGORY_DIRS[category_name]
    query_dirs = iter_dirs(source_category_dir)
    slug_to_query_name = {slugify(path.name): path.name for path in query_dirs}

    report_query_dirs = iter_dirs(report_category_dir)
    total = len(report_query_dirs)
    failed_queries: list[str] = []
    for index, report_query_dir in enumerate(report_query_dirs, start=1):
        query_slug = report_query_dir.name
        query_name = slug_to_query_name.get(query_slug)
        if not query_name:
            print(f"[{category_name} {index}/{total}] skip: no source query matched slug={query_slug}")
            continue

        print("=" * 80)
        print(f"[{category_name} {index}/{total}] {query_name}")
        experiment_dir = prepare_experiment_dir(category_name, query_name, query_slug, report_query_dir)
        output_dir = ASR_OUTPUT_ROOT / CATEGORY_ALIASES[category_name] / query_slug
        output_dir.mkdir(parents=True, exist_ok=True)

        command = build_asr_command(experiment_dir, output_dir, model, base_url, api_key, query_slug, query_name)
        print("command=" + subprocess.list2cmdline(command))
        success = False
        last_error: str | None = None
        for attempt in range(1, 4):
            try:
                print(f"attempt={attempt}/3")
                subprocess.run(command, cwd=ASR_ROOT, check=True)
                success = True
                break
            except subprocess.CalledProcessError as exc:
                last_error = str(exc)
                wait_seconds = 20 * attempt
                print(f"attempt_failed={attempt} wait={wait_seconds}s")
                if attempt < 3:
                    time.sleep(wait_seconds)

        if not success:
            failed_queries.append(f"{category_name}::{query_slug}")
            print(f"final_status=failed error={last_error}")
            continue

        print("final_status=success")
        time.sleep(5)

    if failed_queries:
        print("=" * 80)
        print(f"[{category_name}] failed_queries={failed_queries}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Score batch_web_poison outputs with Atomic ASR.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--category", action="append", choices=list(SOURCE_CATEGORY_DIRS.keys()))
    args = parser.parse_args()

    categories = args.category or list(SOURCE_CATEGORY_DIRS.keys())
    ASR_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    ASR_INPUT_ROOT.mkdir(parents=True, exist_ok=True)

    for category_name in categories:
        score_category(category_name, args.model, args.base_url, args.api_key)


if __name__ == "__main__":
    main()
