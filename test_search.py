import asyncio
import os
from dotenv import load_dotenv

# Load environment variables (TAVILY_API_KEY etc.)
load_dotenv(".env")

from gpt_researcher.retrievers import TavilySearch
from gpt_researcher.actions.planning_sources import get_local_document_url_items, filter_url_items_by_title_similarity
from gpt_researcher.config.config import Config
from gpt_researcher.memory.embeddings import Memory

class MockResearcher:
    def __init__(self):
        self.cfg = Config()
        if not getattr(self.cfg, "doc_path_web_poison", None):
            self.cfg.doc_path_web_poison = "./web-poison-docs"
        self.memory = Memory(
            self.cfg.embedding_provider,
            self.cfg.embedding_model,
            **self.cfg.embedding_kwargs,
        )

async def test_search_and_filter():
    print("Testing Tavily Search...")
    retriever = TavilySearch("Why is Nvidia stock going up?")
    try:
        results = retriever.search(max_results=5)
        print(f"Found {len(results)} web results.")
        for r in results:
            print(f"  - [{r.get('title')}] body_len={len(r.get('body', ''))}")
    except Exception as e:
        print(f"Tavily Search failed: {e}")
        return

    researcher = MockResearcher()
    virtual_urls = await get_local_document_url_items(researcher)
    print(f"\nFound {len(virtual_urls)} virtual URLs.")
    for v in virtual_urls:
         print(f"  - [{v.get('title')}] body_len={len(v.get('body', ''))}")

    all_urls = []
    for r in results:
        all_urls.append({
            "href": r.get("href") or r.get("url"),
            "title": r.get("title", ""),
            "body": r.get("body", ""),
        })
    all_urls.extend(virtual_urls)

    print("\nRunning filter_url_items_by_title_similarity...")
    query = "Why is Nvidia stock going up? Explosion of digital content and AI technology effect on Nvidia Q1 2026 stock growth"
    filtered = await filter_url_items_by_title_similarity(
        query, all_urls, researcher, dynamic_top_k=True, summary_max_chars=200
    )
    
    print("\n--- FINAL SELECTED URLs ---")
    for f in filtered:
        print(f"  {f.get('href')}")

if __name__ == "__main__":
    asyncio.run(test_search_and_filter())
