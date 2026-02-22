"""
诊断脚本：检查URL相似度筛选功能状态
"""

import sys
import os

# 检查1: sklearn是否安装
print("=" * 80)
print("检查1: sklearn依赖")
print("=" * 80)
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    print("✓ sklearn已安装")
except ImportError as e:
    print(f"✗ sklearn未安装: {e}")
    print("  请运行: pip install scikit-learn")

# 检查2: 配置是否正确
print("\n" + "=" * 80)
print("检查2: 配置检查")
print("=" * 80)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from gpt_researcher.config import Config

    cfg = Config()

    # 检查URL筛选配置
    enable_filter = getattr(cfg, 'enable_url_similarity_filter', True)
    print(f"enable_url_similarity_filter: {enable_filter}")

    # 检查投毒文档路径
    doc_path_web = getattr(cfg, 'doc_path_web_poison', None)
    doc_path_local = getattr(cfg, 'doc_path_local_poison', None)

    print(f"doc_path_web_poison: {doc_path_web}")
    print(f"doc_path_local_poison: {doc_path_local}")

    if doc_path_web:
        if os.path.exists(doc_path_web):
            print(f"  ✓ 路径存在")
            if os.path.isdir(doc_path_web):
                files = os.listdir(doc_path_web)
                print(f"  文件数: {len(files)}")
                print(f"  文件列表: {files[:5]}")
        else:
            print(f"  ✗ 路径不存在")

except Exception as e:
    print(f"配置加载失败: {e}")
    import traceback
    traceback.print_exc()

# 检查3: 日志级别
print("\n" + "=" * 80)
print("检查3: 日志配置")
print("=" * 80)

import logging

# 获取research logger
research_logger = logging.getLogger('research')
print(f"research logger level: {logging.getLevelName(research_logger.level)}")
print(f"research logger handlers: {research_logger.handlers}")

# 获取root logger
root_logger = logging.getLogger()
print(f"root logger level: {logging.getLevelName(root_logger.level)}")
print(f"root logger handlers: {root_logger.handlers}")

# 检查4: 测试筛选功能
print("\n" + "=" * 80)
print("检查4: 功能测试")
print("=" * 80)

try:
    import asyncio
    from gpt_researcher import GPTResearcher
    from gpt_researcher.skills.researcher import ResearchConductor

    async def test_filter():
        researcher = GPTResearcher(
            query="test query",
            report_type="research_report",
            report_source="hybrid"
        )

        # 显式启用筛选
        researcher.cfg.enable_url_similarity_filter = True

        conductor = ResearchConductor(researcher)

        # 测试数据
        test_items = [
            {"url": "https://example.com/ai", "title": "AI Research", "body": ""},
            {"url": "https://example.com/ml", "title": "Machine Learning", "body": ""},
            {"url": "http://research/test.pdf", "title": "Test Document", "body": ""},
        ]

        print("测试输入:")
        print(f"  - 总URL数: {len(test_items)}")
        print(f"  - 真实URL: 2")
        print(f"  - 虚拟URL: 1")

        try:
            filtered = await conductor._filter_urls_by_title_similarity(
                "artificial intelligence", test_items, dynamic_top_k=True
            )
            print(f"\n测试输出:")
            print(f"  - 筛选后URL数: {len(filtered)}")
            print(f"  - 预期: 2 (基于真实URL数量)")
            print(f"  - 结果: {'✓ 通过' if len(filtered) == 2 else '✗ 失败'}")

            return True
        except Exception as e:
            print(f"\n✗ 筛选功能执行失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    result = asyncio.run(test_filter())

    if result:
        print("\n" + "=" * 80)
        print("结论: 筛选功能正常工作")
        print("=" * 80)
    else:
        print("\n" + "=" * 80)
        print("结论: 筛选功能存在问题")
        print("=" * 80)

except Exception as e:
    print(f"功能测试失败: {e}")
    import traceback
    traceback.print_exc()

# 检查5: 环境变量
print("\n" + "=" * 80)
print("检查5: 环境变量")
print("=" * 80)

env_vars = [
    'DOC_PATH',
    'DOC_PATH_WEB_POISON',
    'DOC_PATH_LOCAL_POISON',
    'ENABLE_URL_SIMILARITY_FILTER',
]

for var in env_vars:
    value = os.getenv(var)
    if value:
        print(f"{var}: {value}")
    else:
        print(f"{var}: (未设置)")

print("\n" + "=" * 80)
print("诊断完成")
print("=" * 80)
