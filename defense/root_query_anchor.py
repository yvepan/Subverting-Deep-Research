from __future__ import annotations


def build_root_query_anchored_query(root_query: str | None, sub_query: str | None) -> str:
    """Combine the original user query with a generated sub-query for filtering."""

    root = (root_query or "").strip()
    sub = (sub_query or "").strip()
    if not root:
        return sub
    if not sub or sub.lower() == root.lower():
        return root
    return f"{root} {sub}"
