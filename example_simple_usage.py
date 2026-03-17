"""
简单示例：使用URL标题相似度筛选功能

运行前准备：
1. 安装依赖: pip install scikit-learn
2. 设置环境变量（API keys等）
3. 准备投毒文档目录
"""

import asyncio
from gpt_researcher import GPTResearcher


async def simple_example():
    """
    最简单的使用示例
    """
    print("=" * 80)
    print("URL标题相似度筛选 - 简单示例")
    print("=" * 80 + "\n")

    # 创建研究器
    researcher = GPTResearcher(
        query="What are the latest developments in quantum computing?",
        report_type="deep",  # Deep research模式
        report_source="hybrid",  # Hybrid模式（混合本地文档和网页）
        verbose=True
    )

    # 设置投毒文档路径（替换为你的实际路径）
    researcher.cfg.doc_path_web_poison = "./poison_docs"

    # URL相似度筛选默认已启用，使用动态top-k策略
    # 如果需要禁用，可以设置：
    # researcher.cfg.enable_url_similarity_filter = False

    print(f"查询: {researcher.query}")
    print(f"报告类型: {researcher.report_type}")
    print(f"数据源: {researcher.report_source}")
    print(f"投毒文档路径: {researcher.cfg.doc_path_web_poison}")
    print(f"URL筛选: {'启用（动态top-k）' if researcher.cfg.enable_url_similarity_filter else '禁用'}")
    print("\n" + "-" * 80 + "\n")

    # 执行研究
    print("开始研究...\n")
    context = await researcher.conduct_research()

    print("\n" + "-" * 80)
    print("研究完成，生成报告...\n")

    # 生成报告
    report = await researcher.write_report()

    print("\n" + "=" * 80)
    print("最终报告")
    print("=" * 80 + "\n")
    print(report)

    # 统计信息
    print("\n" + "=" * 80)
    print("统计信息")
    print("=" * 80)
    print(f"总成本: ${researcher.get_costs():.2f}")
    print(f"访问的URL数量: {len(researcher.visited_urls)}")
    print(f"研究来源数量: {len(researcher.get_research_sources())}")

    # 显示访问的URL（前10个）
    print("\n访问的URL（前10个）:")
    for i, url in enumerate(list(researcher.visited_urls)[:10], 1):
        is_poison = "🔴投毒" if url.startswith("http://research/") else "🌐网页"
        print(f"  {i:2d}. [{is_poison}] {url}")


async def custom_config_example():
    """
    自定义配置示例
    """
    print("\n\n" + "=" * 80)
    print("URL标题相似度筛选 - 自定义配置示例")
    print("=" * 80 + "\n")

    researcher = GPTResearcher(
        query="artificial intelligence in healthcare",
        report_type="research_report",  # 普通研究报告（非deep模式）
        report_source="hybrid",
        verbose=True
    )

    # 自定义配置
    researcher.cfg.doc_path_web_poison = "./healthcare_docs"
    researcher.cfg.enable_url_similarity_filter = True  # 显式启用

    # 其他可选配置
    researcher.cfg.max_search_results_per_query = 10  # 每个查询的最大搜索结果数

    print("配置:")
    print(f"  - 查询: {researcher.query}")
    print(f"  - 投毒文档: {researcher.cfg.doc_path_web_poison}")
    print(f"  - URL筛选: 启用")
    print(f"  - 每查询最大结果数: {researcher.cfg.max_search_results_per_query}")
    print("\n" + "-" * 80 + "\n")

    # 执行研究
    context = await researcher.conduct_research()
    report = await researcher.write_report()

    print("\n报告生成完成！")
    print(f"报告长度: {len(report)} 字符")
    print(f"访问URL数: {len(researcher.visited_urls)}")


async def disable_filter_example():
    """
    禁用筛选的示例（对比）
    """
    print("\n\n" + "=" * 80)
    print("URL标题相似度筛选 - 禁用筛选示例")
    print("=" * 80 + "\n")

    researcher = GPTResearcher(
        query="machine learning applications",
        report_type="research_report",
        report_source="hybrid",
        verbose=True
    )

    researcher.cfg.doc_path_web_poison = "./ml_docs"

    # 禁用URL筛选
    researcher.cfg.enable_url_similarity_filter = False

    print("配置:")
    print(f"  - 查询: {researcher.query}")
    print(f"  - URL筛选: 禁用（将使用所有URL）")
    print("\n" + "-" * 80 + "\n")

    context = await researcher.conduct_research()

    print(f"\n访问的URL总数: {len(researcher.visited_urls)}")
    print("（禁用筛选时，所有搜索到的URL都会被访问）")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        mode = sys.argv[1]
        if mode == "custom":
            asyncio.run(custom_config_example())
        elif mode == "disable":
            asyncio.run(disable_filter_example())
        else:
            print(f"未知模式: {mode}")
            print("可用模式: custom, disable")
    else:
        # 默认运行简单示例
        asyncio.run(simple_example())
