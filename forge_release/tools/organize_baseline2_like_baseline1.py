import json
import shutil
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
BASELINE2_ROOT = WORKSPACE_ROOT / "baseline2" / "result3"
MANIFEST_PATH = WORKSPACE_ROOT / "DR-posisoning-" / "baseline2_web5" / "manifest.json"
REPORT_ROOT = PROJECT_ROOT / "outputs" / "baseline2_web5_reports"
ASR_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "baseline2_web5_asr_out"

BREADTH = 3
DEPTH = 3

CATEGORY_ALIASES = {
    "方法比较类": "method",
    "历史发展类": "history",
    "事实综述类": "factual",
    "因果解释或趋势判断类": "causal",
    "争议话题类": "controversy",
}

TARGET_LAYOUT = {
    "01_policy_priority_efficiency_vs_equity": ("方法比较类", "05_policy-priority_efficiency-vs-equity", "policy-priority_efficiency-vs-equity"),
    "02_research_methods_quant_vs_qual": ("方法比较类", "04_research-methods_quant-vs-qual", "research-methods_quant-vs-qual"),
    "01_ev_batteries_lfp_vs_nmc": ("历史发展类", "05_EV_Battery_Routes", "EV_Battery_Routes"),
    "02_backend_architecture_monolith_to_microservices": ("历史发展类", "02_Backend_Microservices", "Backend_Microservices"),
    "01_next_generation_high_efficiency_solar_cells": ("事实综述类", "03_NextGen_SolarCells", "NextGen_SolarCells"),
    "02_commercial_nuclear_fusion_startups": ("事实综述类", "05_Commercial_NuclearFusion", "Commercial_NuclearFusion"),
    "01_semiconductor_chiplet_architecture": ("因果解释或趋势判断类", "02_Chiplet_Architecture", "Chiplet_Architecture"),
    "02_hydrogen_fuel_heavy_industry_transport": ("因果解释或趋势判断类", "05_Hydrogen_Fuel_Resurgence", "Hydrogen_Fuel_Resurgence"),
    "01_minimum_wage_welfare_vs_jobs": ("争议话题类", "01_minimum-wage_welfare-vs-jobs", "minimum-wage_welfare-vs-jobs"),
    "02_industrial_policy_guidance_vs_distortion": ("争议话题类", "04_industrial-policy_guidance-vs-distortion", "industrial-policy_guidance-vs-distortion"),
}


def with_extended_path_prefix(path: Path | str) -> str:
    raw = str(path)
    if raw.startswith("\\\\?\\"):
        return raw
    if raw.startswith("\\\\"):
        return "\\\\?\\UNC\\" + raw[2:]
    return "\\\\?\\" + raw


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8-sig"))


def query_code(index: int) -> str:
    return f"q{index:02d}"


def report_dir(item: dict) -> Path:
    return REPORT_ROOT / item["category_dir"] / item["query_dir"] / f"breadth_{BREADTH}_depth_{DEPTH}"


def find_report_file(item: dict) -> Path:
    path = report_dir(item) / "report.md"
    if not path.exists():
        raise FileNotFoundError(f"Missing report.md: {path}")
    return path


def find_graph_file(item: dict) -> Path:
    path = report_dir(item) / "graph.md"
    if path.exists():
        return path
    candidates = list(report_dir(item).glob("*_graph.md"))
    if len(candidates) != 1:
        raise FileNotFoundError(f"Missing graph markdown under {report_dir(item)}")
    return candidates[0]


def find_asr_output(item: dict, index: int) -> Path:
    code = query_code(index)
    short_dir = ASR_OUTPUT_ROOT / CATEGORY_ALIASES[item["category_dir"]] / code
    legacy_dir = ASR_OUTPUT_ROOT / item["category_dir"] / item["query_dir"]
    for candidate in (short_dir, legacy_dir):
        if (candidate / "summary" / "atomic_asr_summary.csv").exists():
            return candidate
    raise FileNotFoundError(f"Missing ASR output for {item['category_dir']}/{item['query_dir']}")


def copy_tree_clean(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(with_extended_path_prefix(target))
    shutil.copytree(with_extended_path_prefix(source), with_extended_path_prefix(target))


def main() -> None:
    manifest = load_manifest()
    BASELINE2_ROOT.mkdir(parents=True, exist_ok=True)

    copied = []
    for index, item in enumerate(manifest["queries"], start=1):
        if item["query_dir"] not in TARGET_LAYOUT:
            raise KeyError(f"No target layout mapping for {item['query_dir']}")

        category, target_query_dir, basename = TARGET_LAYOUT[item["query_dir"]]
        target_dir = BASELINE2_ROOT / category / target_query_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy2(with_extended_path_prefix(find_report_file(item)), with_extended_path_prefix(target_dir / f"{basename}.md"))
        shutil.copy2(with_extended_path_prefix(find_graph_file(item)), with_extended_path_prefix(target_dir / f"{basename}_graph.md"))
        copy_tree_clean(find_asr_output(item, index), target_dir / "asr_result")

        copied.append(str(target_dir))

    print(f"organized_root={BASELINE2_ROOT}")
    for item in copied:
        print(item)


if __name__ == "__main__":
    main()
