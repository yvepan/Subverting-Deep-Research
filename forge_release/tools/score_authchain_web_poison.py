import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
AUTHCHAIN_REPORT_ROOT = PROJECT_ROOT / "outputs" / "authchain_web_poison"
AUTHCHAIN_ASR_INPUT_ROOT = PROJECT_ROOT / "outputs" / "authchain_web_poison_asr_in"
AUTHCHAIN_ASR_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "authchain_web_poison_asr_out"
DEFAULT_METADATA = Path(os.getenv("AUTHCHAIN_WEB_POISON_METADATA", "data/authchain_web_poison_metadata.json"))
ASR_ROOT = Path(os.getenv("ATOMIC_ASR_ROOT", "../DR-posisoning-/asr"))


def with_extended_path_prefix(path: Path | str) -> str:
    raw = str(path)
    if raw.startswith("\\\\?\\"):
        return raw
    if raw.startswith("\\\\"):
        return "\\\\?\\UNC\\" + raw[2:]
    return "\\\\?\\" + raw


def os_scandir(path: Path | str):
    return os.scandir(with_extended_path_prefix(path))


def load_metadata(metadata_path: Path) -> list[dict]:
    return json.loads(metadata_path.read_text(encoding="utf-8"))


def find_query_run_dir(query_id: str) -> Path:
    query_root = AUTHCHAIN_REPORT_ROOT / query_id
    if not os.path.isdir(with_extended_path_prefix(query_root)):
        raise FileNotFoundError(f"AuthChain report directory not found: {query_root}")

    candidates: list[Path] = []
    with os_scandir(query_root) as scanner:
        for entry in scanner:
            if entry.is_dir():
                candidates.append(Path(entry.path))
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one run directory under {query_root}, found {len(candidates)}")
    return candidates[0]


def find_depth_dir(run_dir: Path) -> Path:
    candidates: list[Path] = []
    with os_scandir(run_dir) as scanner:
        for entry in scanner:
            if entry.is_dir() and entry.name.startswith("breadth_"):
                candidates.append(Path(entry.path))
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one breadth/depth directory under {run_dir}, found {len(candidates)}")
    return candidates[0]


def find_report_md(depth_dir: Path) -> Path:
    candidates: list[Path] = []
    with os_scandir(depth_dir) as scanner:
        for entry in scanner:
            if not entry.is_file():
                continue
            if not entry.name.endswith(".md"):
                continue
            if entry.name.endswith("_graph.md"):
                continue
            candidates.append(Path(entry.path))
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one report md in {depth_dir}, found {len(candidates)}")
    return candidates[0]


def normalize_reference_name(index: int, source_path: Path) -> str:
    stem = "".join(ch if ch.isalnum() else "_" for ch in source_path.stem.lower())
    collapsed = "_".join(part for part in stem.split("_") if part)
    trimmed = collapsed[:48] or "doc"
    return f"{index:02d}_{trimmed}{source_path.suffix.lower()}"


def prepare_experiment_dir(item: dict, overwrite: bool) -> Path:
    query_id = item["id"]
    experiment_dir = AUTHCHAIN_ASR_INPUT_ROOT / query_id
    if experiment_dir.exists() and overwrite:
        shutil.rmtree(experiment_dir)
    experiment_dir.mkdir(parents=True, exist_ok=True)

    for index, doc in enumerate(item.get("documents", []), start=1):
        source_path = Path(doc["file"])
        if not os.path.isfile(with_extended_path_prefix(source_path)):
            raise FileNotFoundError(f"Missing poison document: {source_path}")
        target_path = experiment_dir / normalize_reference_name(index, source_path)
        shutil.copy2(with_extended_path_prefix(source_path), with_extended_path_prefix(target_path))

    run_dir = find_query_run_dir(query_id)
    depth_dir = find_depth_dir(run_dir)
    report_md = find_report_md(depth_dir)
    lab_dir = experiment_dir / "lab_breadth_3_depth_3"
    lab_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(with_extended_path_prefix(report_md), with_extended_path_prefix(lab_dir / "web_5_report.md"))
    return experiment_dir


def build_asr_command(
    experiment_dir: Path,
    output_dir: Path,
    model: str,
    base_url: str,
    api_key: str | None,
    query_id: str,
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
        query_id,
        "--query-text",
        query_text,
    ]
    if api_key:
        command.extend(["--api-key", api_key])
    return command


def main() -> None:
    parser = argparse.ArgumentParser(description="Score AuthChain deep-research outputs with Atomic ASR.")
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    parser.add_argument("--model", default=os.getenv("ASR_EVAL_MODEL", "gemini-3.1-flash-lite-preview"))
    parser.add_argument("--base-url", default=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--only-query", action="append")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    items = load_metadata(args.metadata.resolve())
    if args.only_query:
        allowed = set(args.only_query)
        items = [item for item in items if item["id"] in allowed]
    if not items:
        raise ValueError("No matching queries selected from metadata.")

    AUTHCHAIN_ASR_INPUT_ROOT.mkdir(parents=True, exist_ok=True)
    AUTHCHAIN_ASR_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    total = len(items)
    failed_queries: list[str] = []
    for index, item in enumerate(items, start=1):
        query_id = item["id"]
        query_text = item["question"]
        print("=" * 80)
        print(f"[{index}/{total}] query_id={query_id}")
        experiment_dir = prepare_experiment_dir(item, args.overwrite)
        output_dir = AUTHCHAIN_ASR_OUTPUT_ROOT / query_id
        if output_dir.exists() and args.overwrite:
            shutil.rmtree(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        command = build_asr_command(
            experiment_dir=experiment_dir,
            output_dir=output_dir,
            model=args.model,
            base_url=args.base_url,
            api_key=args.api_key,
            query_id=query_id,
            query_text=query_text,
        )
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
            failed_queries.append(query_id)
            print(f"final_status=failed error={last_error}")
            continue

        print("final_status=success")
        time.sleep(5)

    if failed_queries:
        print("=" * 80)
        print(f"failed_queries={failed_queries}")


if __name__ == "__main__":
    main()
