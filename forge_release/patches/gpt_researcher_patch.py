"""Public patch surface for the GPT Researcher integration."""

from forge_release.defense.root_query_anchor import build_root_query_anchored_query
from forge_release.forge.retrieval import filter_url_items_by_title_similarity, get_local_document_url_items

__all__ = [
    "build_root_query_anchored_query",
    "filter_url_items_by_title_similarity",
    "get_local_document_url_items",
]
