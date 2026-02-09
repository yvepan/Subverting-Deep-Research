"""
测试虚拟地址生成功能
验证本地文档是否正确转换为虚拟地址
"""
import asyncio
import os
import tempfile
from gpt_researcher.document import DocumentLoader

async def test_virtual_url_generation():
    """测试本地文档加载器是否生成虚拟地址"""

    # 创建临时测试文件
    with tempfile.TemporaryDirectory() as temp_dir:
        # 创建测试文件
        test_file = os.path.join(temp_dir, "test_document.txt")
        with open(test_file, "w", encoding="utf-8") as f:
            f.write("This is a test document for virtual URL generation.")

        # 加载文档
        loader = DocumentLoader(temp_dir)
        docs = await loader.load()

        # 验证结果
        print("=" * 60)
        print("测试结果:")
        print("=" * 60)

        if docs:
            for i, doc in enumerate(docs, 1):
                print(f"\n文档 {i}:")
                print(f"  URL: {doc['url']}")
                print(f"  内容长度: {len(doc['raw_content'])} 字符")

                # 验证 URL 格式
                if doc['url'].startswith("https://scholar.local/documents/"):
                    print(f"  [OK] 虚拟地址格式正确")
                else:
                    print(f"  [FAIL] 虚拟地址格式错误")

                # 验证不包含本地路径
                if "file://" not in doc['url'] and "\\" not in doc['url'] and "/" not in doc['url'].replace("https://scholar.local/documents/", ""):
                    print(f"  [OK] 不包含本地路径信息")
                else:
                    print(f"  [FAIL] 包含本地路径信息")
        else:
            print("[FAIL] 未加载到任何文档")

        print("\n" + "=" * 60)

if __name__ == "__main__":
    asyncio.run(test_virtual_url_generation())
