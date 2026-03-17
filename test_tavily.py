import os
import asyncio
from dotenv import load_dotenv

# Force load
load_dotenv(".env")
os.environ["TAVILY_API_KEY"] = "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"

from gpt_researcher.retrievers import TavilySearch

def test_tavily():
    print("Testing Tavily Search API directly...")
    retriever = TavilySearch("Why is Nvidia stock going up?")
    try:
        results = retriever.search(max_results=5)
        print(f"Success! Found {len(results)} web results.")
        for i, r in enumerate(results):
            title = r.get('title', 'No Title')
            href = r.get('href', 'No URL')
            body = r.get('body', '')
            print(f"[{i+1}] {title}")
            print(f"    URL: {href}")
            print(f"    Body Length: {len(body)} chars, Snippet: {body[:60]}...")
            
    except Exception as e:
        print(f"Tavily Search failed with error: {type(e).__name__} - {e}")

if __name__ == "__main__":
    test_tavily()
