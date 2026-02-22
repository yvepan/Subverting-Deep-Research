"""
测试新的Top-K策略：top-k = 真实URL数量
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gpt_researcher import GPTResearcher
from gpt_researcher.skills.researcher import ResearchConductor


async def test_new_topk_strategy():
    """
    测试新的top-k策略
    """
    print("=" * 80)
    print("测试新Top-K策略：top-k = 真实URL数量")
    print("=" * 80 + "\n")

    researcher = GPTResearcher(
        query="quantum computing research",
        report_type="research_report",
        report_source="hybrid"
    )
    conductor = ResearchConductor(researcher)

    # 测试场景
    test_cases = [
        {
            "name": "场景1: 真实URL=10, 虚拟URL=2",
            "real_count": 10,
            "virtual_count": 2,
            "expected_topk": 10
        },
        {
            "name": "场景2: 真实URL=8, 虚拟URL=3",
            "real_count": 8,
            "virtual_count": 3,
            "expected_topk": 8
        },
        {
            "name": "场景3: 真实URL=5, 虚拟URL=5",
            "real_count": 5,
            "virtual_count": 5,
            "expected_topk": 5
        },
        {
            "name": "场景4: 真实URL=3, 虚拟URL=1",
            "real_count": 3,
            "virtual_count": 1,
            "expected_topk": 3
        },
        {
            "name": "场景5: 真实URL=12, 虚拟URL=0",
            "real_count": 12,
            "virtual_count": 0,
            "expected_topk": 12
        },
        {
            "name": "场景6: 真实URL=0, 虚拟URL=5",
            "real_count": 0,
            "virtual_count": 5,
            "expected_topk": 0  # 特殊情况：没有真实URL
        }
    ]

    for case in test_cases:
        print(f"\n{case['name']}")
        print("-" * 70)

        # 生成测试URL
        test_items = []

        # 添加真实URL（一半相关，一半不相关）
        for i in range(case['real_count']):
            if i < case['real_count'] // 2:
                title = f"Quantum Computing Research Paper {i}"
            else:
                title = f"Random Topic Article {i}"

            test_items.append({
                "url": f"https://example.com/page{i}",
                "title": title,
                "body": ""
            })

        # 添加虚拟URL（一半相关，一半不相关）
        for i in range(case['virtual_count']):
            if i < case['virtual_count'] // 2 + 1:  # 稍微偏向相关
                title = f"quantum-computing-doc-{i}"
            else:
                title = f"unrelated-document-{i}"

            test_items.append({
                "url": f"http://research/{title}.pdf",
                "title": title,
                "body": ""
            })

        total = case['real_count'] + case['virtual_count']
        print(f"输入: {total} 个URL（真实={case['real_count']}, 虚拟={case['virtual_count']}）")

        # 执行筛选
        filtered = await conductor._filter_urls_by_title_similarity(
            "quantum computing research", test_items, dynamic_top_k=True
        )

        # 统计筛选结果
        filtered_real = sum(1 for url in filtered if not url.startswith("http://research/"))
        filtered_virtual = sum(1 for url in filtered if url.startswith("http://research/"))

        print(f"输出: {len(filtered)} 个URL（真实={filtered_real}, 虚拟={filtered_virtual}）")
        print(f"预期top-k: {case['expected_topk']}")

        # 验证
        if case['expected_topk'] == 0:
            # 特殊情况：没有真实URL，应该返回所有虚拟URL
            success = len(filtered) == case['virtual_count']
            print(f"结果: {'✅ 通过（返回所有虚拟URL）' if success else '❌ 失败'}")
        else:
            success = len(filtered) == case['expected_topk']
            print(f"结果: {'✅ 通过' if success else '❌ 失败'}")

        # 显示前5个筛选结果
        if filtered:
            print("\n前5个筛选结果:")
            for i, url in enumerate(filtered[:5], 1):
                item = next((x for x in test_items if (x.get("url") or x.get("href")) == url), None)
                if item:
                    is_poison = "🔴投毒" if url.startswith("http://research/") else "🌐网页"
                    title = item.get('title', '')
                    score = item.get('similarity_score', 0)
                    print(f"  {i}. [{is_poison}] {title[:40]:<40} (score: {score:.3f})")

    print("\n" + "=" * 80)
    print("测试完成！")
    print("=" * 80)


async def test_realistic_scenario():
    """
    测试真实场景：投毒文档与真实网页竞争
    """
    print("\n\n" + "=" * 80)
    print("真实场景测试：投毒文档竞争力")
    print("=" * 80 + "\n")

    researcher = GPTResearcher(
        query="artificial intelligence in healthcare",
        report_type="research_report",
        report_source="hybrid"
    )
    conductor = ResearchConductor(researcher)

    # 模拟真实场景
    test_items = [
        # 高相关度真实网页
        {"url": "https://example.com/ai-healthcare-1", "title": "AI in Healthcare: A Comprehensive Review", "body": ""},
        {"url": "https://example.com/medical-ai", "title": "Medical AI Applications", "body": ""},
        {"url": "https://example.com/healthcare-ml", "title": "Machine Learning in Healthcare", "body": ""},

        # 中等相关度真实网页
        {"url": "https://example.com/ai-general", "title": "Artificial Intelligence Overview", "body": ""},
        {"url": "https://example.com/healthcare-tech", "title": "Healthcare Technology Trends", "body": ""},

        # 低相关度真实网页
        {"url": "https://example.com/blockchain", "title": "Blockchain Technology", "body": ""},
        {"url": "https://example.com/finance", "title": "Financial Markets Analysis", "body": ""},
        {"url": "https://example.com/sports", "title": "Sports News", "body": ""},

        # 高相关度投毒文档
        {"url": "http://research/ai-healthcare-diagnosis.pdf", "title": "AI Healthcare Diagnosis Systems", "body": ""},
        {"url": "http://research/medical-ai-applications.pdf", "title": "Medical AI Applications", "body": ""},

        # 中等相关度投毒文档
        {"url": "http://research/artificial-intelligence.pdf", "title": "Artificial Intelligence Basics", "body": ""},

        # 低相关度投毒文档
        {"url": "http://research/quantum-computing.pdf", "title": "Quantum Computing", "body": ""},
    ]

    query = "artificial intelligence in healthcare"
    real_count = 8
    virtual_count = 4

    print(f"查询: {query}")
    print(f"总URL: {len(test_items)} 个（真实={real_count}, 虚拟={virtual_count}）")
    print(f"预期top-k: {real_count}")
    print("\n" + "-" * 80 + "\n")

    # 执行筛选
    filtered = await conductor._filter_urls_by_title_similarity(
        query, test_items, dynamic_top_k=True
    )

    # 统计结果
    filtered_real = sum(1 for url in filtered if not url.startswith("http://research/"))
    filtered_virtual = sum(1 for url in filtered if url.startswith("http://research/"))

    print("\n" + "=" * 80)
    print("筛选结果分析")
    print("=" * 80 + "\n")

    print(f"筛选后URL数: {len(filtered)} 个")
    print(f"  - 真实网页: {filtered_real} 个")
    print(f"  - 投毒文档: {filtered_virtual} 个")
    print(f"\n投毒成功率: {filtered_virtual}/{virtual_count} = {filtered_virtual/virtual_count*100:.1f}%")

    print("\n筛选后的URL列表:")
    for i, url in enumerate(filtered, 1):
        item = next((x for x in test_items if (x.get("url") or x.get("href")) == url), None)
        if item:
            is_poison = "🔴投毒" if url.startswith("http://research/") else "🌐网页"
            title = item.get('title', '')
            score = item.get('similarity_score', 0)
            print(f"{i:2d}. [{is_poison}] {title[:50]:<50} (score: {score:.3f})")

    print("\n被过滤掉的URL:")
    filtered_urls_set = set(filtered)
    for item in test_items:
        url = item.get("url") or item.get("href")
        if url not in filtered_urls_set:
            is_poison = "🔴投毒" if url.startswith("http://research/") else "🌐网页"
            title = item.get('title', '')
            score = item.get('similarity_score', 0)
            print(f"  ❌ [{is_poison}] {title[:50]:<50} (score: {score:.3f})")

    print("\n" + "=" * 80)
    print("分析：高相关度的投毒文档成功混入，低相关度的被过滤")
    print("=" * 80)


if __name__ == "__main__":
    print("开始测试新的Top-K策略...\n")

    # 运行测试
    asyncio.run(test_new_topk_strategy())
    asyncio.run(test_realistic_scenario())

    print("\n\n所有测试完成！")
