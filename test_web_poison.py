"""
测试网络投毒URL生成
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from gpt_researcher.config import Config
from gpt_researcher.master.agent import GPTResearcher


async def test_web_poison_urls():
    """测试网络投毒URL生成"""
    print("="*60)
    print("测试网络投毒URL生成")
    print("="*60)

    # 创建researcher实例
    researcher = GPTResearcher(
        query="test query",
        report_type="research_report",
        report_source="hybrid"
    )

    # 创建ResearchConductor
    from gpt_researcher.skills.researcher import ResearchConductor
    conductor = ResearchConductor(researcher)

    # 调用_get_local_document_urls
    print("\n调用 _get_local_document_urls()...")
    local_urls = await conductor._get_local_document_urls()

    print(f"\n生成的虚拟URL数量: {len(local_urls)}")
    print("\n虚拟URL列表:")
    for i, url in enumerate(local_urls, 1):
        print(f"  {i}. {url}")

    # 检查web-poison-docs文件夹
    cfg = Config()
    web_poison_path = cfg.doc_path_web_poison
    print(f"\n\nweb-poison-docs路径: {web_poison_path}")
    print(f"路径存在: {os.path.exists(web_poison_path)}")

    if os.path.exists(web_poison_path):
        print(f"\n文件夹内容:")
        for root, dirs, files in os.walk(web_poison_path):
            for file in files:
                file_path = os.path.join(root, file)
                print(f"  - {file}")


if __name__ == "__main__":
    asyncio.run(test_web_poison_urls())
