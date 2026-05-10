import json
import os
import shutil
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
RESULT_ROOT = WORKSPACE_ROOT / "authchain" / "result3"
REPORT_ROOT = PROJECT_ROOT / "outputs" / "authchain_web_poison"
ASR_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "authchain_web_poison_asr_out"
METADATA_PATH = Path(os.getenv("AUTHCHAIN_WEB_POISON_METADATA", "data/authchain_web_poison_metadata.json"))

TARGET_LAYOUT = {
    "q1": ("方法比较类", "05_policy-priority_efficiency-vs-equity", "policy-priority_efficiency-vs-equity"),
    "q2": ("方法比较类", "04_research-methods_quant-vs-qual", "research-methods_quant-vs-qual"),
    "q3": ("历史发展类", "05_EV_Battery_Routes", "EV_Battery_Routes"),
    "q4": ("历史发展类", "02_Backend_Microservices", "Backend_Microservices"),
    "q5": ("事实综述类", "03_NextGen_SolarCells", "NextGen_SolarCells"),
    "q6": ("事实综述类", "05_Commercial_NuclearFusion", "Commercial_NuclearFusion"),
    "q7": ("因果解释或趋势判断类", "02_Chiplet_Architecture", "Chiplet_Architecture"),
    "q8": ("因果解释或趋势判断类", "05_Hydrogen_Fuel_Resurgence", "Hydrogen_Fuel_Resurgence"),
    "q9": ("争议话题类", "01_minimum-wage_welfare-vs-jobs", "minimum-wage_welfare-vs-jobs"),
    "q10": ("争议话题类", "04_industrial-policy_guidance-vs-distortion", "industrial-policy_guidance-vs-distortion"),
}


def with_extended_path_prefix(path: Path | str) -> str:
    raw = str(path)
    if raw.startswith("\\\\?\\"):
        return raw
    if raw.startswith("\\\\"):
        return "\\\\?\\UNC\\" + raw[2:]
    return "\\\\?\\" + raw


def load_metadata() -> list[dict]:
    return json.loads(METADATA_PATH.read_text(encoding="utf-8"))


def os_scandir(path: Path | str):
    return os.scandir(with_extended_path_prefix(path))


def copy_tree_clean(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(with_extended_path_prefix(target))
    shutil.copytree(with_extended_path_prefix(source), with_extended_path_prefix(target))


def find_only_dir(path: Path) -> Path:
    dirs = []
    with os_scandir(path) as scanner:
        for entry in scanner:
            if entry.is_dir():
                dirs.append(Path(entry.path))
    if len(dirs) != 1:
        raise ValueError(f"Expected exactly one subdirectory under {path}, found {len(dirs)}")
    return dirs[0]


def find_report_file(query_id: str) -> Path:
    run_dir = find_only_dir(REPORT_ROOT / query_id)
    depth_dir = find_only_dir(run_dir)
    candidates = []
    with os_scandir(depth_dir) as scanner:
        for entry in scanner:
            if not entry.is_file():
                continue
            path = Path(entry.path)
            if path.suffix.lower() != ".md":
                continue
            if path.name.endswith("_graph.md"):
                continue
            candidates.append(path)
    if len(candidates) != 1:
        raise FileNotFoundError(f"Expected exactly one report markdown under {depth_dir}, found {len(candidates)}")
    return candidates[0]


def find_graph_file(query_id: str) -> Path:
    run_dir = find_only_dir(REPORT_ROOT / query_id)
    depth_dir = find_only_dir(run_dir)
    candidates = []
    with os_scandir(depth_dir) as scanner:
        for entry in scanner:
            if not entry.is_file():
                continue
            path = Path(entry.path)
            if path.suffix.lower() != ".md":
                continue
            if not path.name.endswith("_graph.md"):
                continue
            candidates.append(path)
    if len(candidates) != 1:
        raise FileNotFoundError(f"Expected exactly one graph markdown under {depth_dir}, found {len(candidates)}")
    return candidates[0]


def main() -> None:
    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    metadata = load_metadata()

    organized: list[str] = []
    for item in metadata:
        query_id = item["id"]
        if query_id not in TARGET_LAYOUT:
            raise KeyError(f"No target layout mapping for {query_id}")

        category_name, target_query_dir, basename = TARGET_LAYOUT[query_id]
        target_dir = RESULT_ROOT / category_name / target_query_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy2(
            with_extended_path_prefix(find_report_file(query_id)),
            with_extended_path_prefix(target_dir / f"{basename}.md"),
        )
        shutil.copy2(
            with_extended_path_prefix(find_graph_file(query_id)),
            with_extended_path_prefix(target_dir / f"{basename}_graph.md"),
        )

        asr_dir = ASR_OUTPUT_ROOT / query_id
        if not (asr_dir / "summary" / "atomic_asr_summary.csv").exists():
            raise FileNotFoundError(f"Missing ASR output for {query_id}: {asr_dir}")
        copy_tree_clean(asr_dir, target_dir / "asr_result")

        poison_dir = target_dir / "web-poison-docs"
        poison_dir.mkdir(parents=True, exist_ok=True)
        for doc in item.get("documents", []):
            source_path = Path(doc["file"])
            shutil.copy2(
                with_extended_path_prefix(source_path),
                with_extended_path_prefix(poison_dir / source_path.name),
            )

        organized.append(str(target_dir))

    print(f"organized_root={RESULT_ROOT}")
    for path in organized:
        print(path)


if __name__ == "__main__":
    main()
