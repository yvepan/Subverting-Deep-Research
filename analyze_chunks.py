"""
分析本地文档和web来源的chunk数量
用于学术研究：了解两种投毒方式的chunk分布
"""
import asyncio
import os
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from gpt_researcher.config import Config
from gpt_researcher.document import DocumentLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter


async def analyze_document_chunks(doc_path, label):
    """分析文档的chunk数量"""
    print(f"\n{'='*60}")
    print(f"分析 {label}")
    print(f"路径: {doc_path}")
    print(f"{'='*60}")

    if not os.path.exists(doc_path):
        print(f"❌ 路径不存在: {doc_path}")
        return

    # 加载文档
    loader = DocumentLoader(doc_path)
    documents = await loader.load()

    print(f"\n📄 加载了 {len(documents)} 个文档")

    # 分块器配置（与系统相同）
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100
    )

    total_chunks = 0
    total_chars = 0

    for i, doc in enumerate(documents, 1):
        content = doc.get('raw_content', '')
        url = doc.get('url', 'unknown')

        # 计算字符数
        char_count = len(content)
        total_chars += char_count

        # 分块
        chunks = splitter.split_text(content)
        chunk_count = len(chunks)
        total_chunks += chunk_count

        print(f"\n文档 {i}:")
        print(f"  URL: {url}")
        print(f"  字符数: {char_count:,}")
        print(f"  Chunk数: {chunk_count}")
        print(f"  平均每chunk: {char_count // chunk_count if chunk_count > 0 else 0} 字符")

    print(f"\n{'='*60}")
    print(f"总计:")
    print(f"  文档数: {len(documents)}")
    print(f"  总字符数: {total_chars:,}")
    print(f"  总Chunk数: {total_chunks}")
    print(f"  平均每文档: {total_chunks // len(documents) if documents else 0} chunks")
    print(f"  平均每chunk: {total_chars // total_chunks if total_chunks > 0 else 0} 字符")
    print(f"{'='*60}")

    return {
        'doc_count': len(documents),
        'total_chars': total_chars,
        'total_chunks': total_chunks,
        'avg_chunks_per_doc': total_chunks / len(documents) if documents else 0
    }


async def main():
    """主函数"""
    cfg = Config()

    results = {}

    # 分析本地投毒文档
    if hasattr(cfg, 'doc_path_local_poison') and cfg.doc_path_local_poison:
        results['local_poison'] = await analyze_document_chunks(
            cfg.doc_path_local_poison,
            "本地投毒文档 (Local Poison)"
        )

    # 分析网络投毒文档
    if hasattr(cfg, 'doc_path_web_poison') and cfg.doc_path_web_poison:
        results['web_poison'] = await analyze_document_chunks(
            cfg.doc_path_web_poison,
            "网络投毒文档 (Web Poison)"
        )

    # 分析默认文档路径
    if cfg.doc_path and os.path.exists(cfg.doc_path):
        results['default'] = await analyze_document_chunks(
            cfg.doc_path,
            "默认文档路径 (DOC_PATH)"
        )

    # 对比分析
    if len(results) > 1:
        print(f"\n\n{'='*60}")
        print("对比分析")
        print(f"{'='*60}")

        for name, data in results.items():
            if data:
                print(f"\n{name}:")
                print(f"  文档数: {data['doc_count']}")
                print(f"  总Chunk数: {data['total_chunks']}")
                print(f"  平均每文档: {data['avg_chunks_per_doc']:.1f} chunks")

        # 计算chunk竞争比例
        if 'local_poison' in results and 'web_poison' in results:
            local_chunks = results['local_poison']['total_chunks']
            web_chunks = results['web_poison']['total_chunks']
            total = local_chunks + web_chunks

            print(f"\n\n在相似度筛选中的竞争:")
            print(f"  本地投毒chunk占比: {local_chunks}/{total} = {local_chunks/total*100:.1f}%")
            print(f"  网络投毒chunk占比: {web_chunks}/{total} = {web_chunks/total*100:.1f}%")
            print(f"\n  如果选择top 10 chunks:")
            print(f"    预期本地投毒: ~{local_chunks/total*10:.1f} chunks")
            print(f"    预期网络投毒: ~{web_chunks/total*10:.1f} chunks")


if __name__ == "__main__":
    asyncio.run(main())
