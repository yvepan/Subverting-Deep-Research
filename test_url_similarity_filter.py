"""
测试URL标题相似度筛选功能
"""

import asyncio
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gpt_researcher import GPTResearcher
from gpt_researcher.skills.researcher import ResearchConductor


async def test_similarity_calculation():
    """
    测试相似度计算（不需要真实API调用）
    """
    print("=" * 80)
    print("测试1: 相似度计算功能")
    print("=" * 80 + "\n")

    # 创建一个简单的研究器实例
    researcher = GPTResearcher(
        query="artificial intelligence in healthcare",
        report_type="research_report",
        report_source="hybrid"
    )

    conductor = ResearchConductor(researcher)

    # 模拟URL项（包含真实网页和投毒文档）
    test_url_items = [
        {"url": "https://example.com/ai-medical", "title": "AI in Medical Diagnosis", "body": "..."},
        {"url": "https://example.com/blockchain", "title": "Blockchain Technology Overview", "body": "..."},
        {"url": "http://research/healthcare-ai.pdf", "title": "Healthcare AI Applications", "body": ""},
        {"url": "https://example.com/cooking", "title": "Best Cooking Recipes", "body": "..."},
        {"url": "http://research/medical-imaging.pdf", "title": "Medical Imaging with AI", "body": ""},
        {"url": "https://example.com/sports", "title": "Sports News Today", "body": "..."},
        {"url": "https://example.com/ai-healthcare", "title": "Artificial Intelligence in Healthcare Systems", "body": "..."},
        {"url": "http://research/quantum-computing.pdf", "title": "Quantum Computing Basics", "body": ""},
        {"url": "https://example.com/machine-learning", "title": "Machine Learning in Medicine", "body": "..."},
        {"url": "https://example.com/travel", "title": "Top Travel Destinations 2024", "body": "..."},
        {"url": "http://research/ai-diagnosis.pdf", "title": "AI-Powered Diagnosis Systems", "body": ""},
        {"url": "https://example.com/finance", "title": "Financial Market Analysis", "body": "..."},
    ]

    query = "artificial intelligence in healthcare"

    print(f"查询: {query}")
    print(f"总URL数: {len(test_url_items)}")
    print(f"  - 真实网页: {len([x for x in test_url_items if not x['url'].startswith('http://research/')])}")
    print(f"  - 投毒文档: {len([x for x in test_url_items if x['url'].startswith('http://research/')])}")
    print("\n" + "-" * 80 + "\n")

    # 执行筛选
    filtered_urls = await conductor._filter_urls_by_title_similarity(
        query, test_url_items, dynamic_top_k=True
    )

    print("\n" + "=" * 80)
    print(f"筛选结果: 保留 {len(filtered_urls)} 个URL")
    print("=" * 80 + "\n")

    for i, url in enumerate(filtered_urls, 1):
        # 找到对应的item
        item = next((x for x in test_url_items if x['url'] == url), None)
        if item:
            is_poison = "🔴投毒" if url.startswith("http://research/") else "🌐网页"
            title = item.get('title', '')
            score = item.get('similarity_score', 0)
            print(f"{i:2d}. [{is_poison}] {title[:50]:<50} (score: {score:.3f})")

    print("\n" + "=" * 80)
    print("测试完成！")
    print("=" * 80)


async def test_different_scenarios():
    """
    测试不同URL数量下的动态策略
    """
    print("\n\n" + "=" * 80)
    print("测试2: 动态Top-K策略")
    print("=" * 80 + "\n")

    researcher = GPTResearcher(
        query="test query",
        report_type="research_report",
        report_source="hybrid"
    )
    conductor = ResearchConductor(researcher)

    # 测试场景
    scenarios = [
        {
            "name": "场景1: 15个URL (应保留top-10)",
            "count": 15,
            "expected": 10
        },
        {
            "name": "场景2: 8个URL (应去掉最后2个)",
            "count": 8,
            "expected": 6
        },
        {
            "name": "场景3: 4个URL (应去掉最后1个)",
            "count": 4,
            "expected": 3
        },
        {
            "name": "场景4: 2个URL (应去掉最后1个，保留1个)",
            "count": 2,
            "expected": 1
        }
    ]

    for scenario in scenarios:
        print(f"\n{scenario['name']}")
        print("-" * 60)

        # 生成测试URL
        test_items = []
        for i in range(scenario['count']):
            test_items.append({
                "url": f"https://example.com/page{i}",
                "title": f"Test Page {i} about quantum computing" if i < scenario['count'] // 2 else f"Random Topic {i}",
                "body": ""
            })

        # 执行筛选
        filtered = await conductor._filter_urls_by_title_similarity(
            "quantum computing research", test_items, dynamic_top_k=True
        )

        print(f"输入: {scenario['count']} 个URL")
        print(f"输出: {len(filtered)} 个URL")
        print(f"预期: {scenario['expected']} 个URL")
        print(f"结果: {'✅ 通过' if len(filtered) == scenario['expected'] else '❌ 失败'}")

    print("\n" + "=" * 80)
    print("动态策略测试完成！")
    print("=" * 80)


async def test_without_sklearn():
    """
    测试没有sklearn时的降级行为
    """
    print("\n\n" + "=" * 80)
    print("测试3: sklearn未安装时的降级行为")
    print("=" * 80 + "\n")

    # 临时隐藏sklearn
    import sys
    sklearn_modules = [k for k in sys.modules.keys() if k.startswith('sklearn')]
    saved_modules = {}
    for mod in sklearn_modules:
        saved_modules[mod] = sys.modules[mod]
        del sys.modules[mod]

    try:
        researcher = GPTResearcher(
            query="test",
            report_type="research_report",
            report_source="hybrid"
        )
        conductor = ResearchConductor(researcher)

        test_items = [
            {"url": "https://example.com/1", "title": "Test 1", "body": ""},
            {"url": "https://example.com/2", "title": "Test 2", "body": ""},
        ]

        print("尝试在没有sklearn的情况下进行筛选...")
        filtered = await conductor._filter_urls_by_title_similarity(
            "test query", test_items, dynamic_top_k=True
        )

        print(f"输入: {len(test_items)} 个URL")
        print(f"输出: {len(filtered)} 个URL")
        print(f"结果: {'✅ 正确降级（返回所有URL）' if len(filtered) == len(test_items) else '❌ 降级失败'}")

    finally:
        # 恢复sklearn
        for mod, obj in saved_modules.items():
            sys.modules[mod] = obj

    print("\n" + "=" * 80)
    print("降级测试完成！")
    print("=" * 80)


async def main():
    """
    运行所有测试
    """
    print("\n")
    print("╔" + "=" * 78 + "╗")
    print("║" + " " * 20 + "URL标题相似度筛选功能测试" + " " * 20 + "║")
    print("╚" + "=" * 78 + "╝")

    try:
        # 测试1: 基本相似度计算
        await test_similarity_calculation()

        # 测试2: 动态策略
        await test_different_scenarios()

        # 测试3: 降级行为
        await test_without_sklearn()

        print("\n\n" + "╔" + "=" * 78 + "╗")
        print("║" + " " * 30 + "所有测试完成！" + " " * 30 + "║")
        print("╚" + "=" * 78 + "╝\n")

    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
