# Owner: Chinmay | Module: Tender
from typing import Any


def check_document_similarity(text: str, corpus: list[str] | None = None) -> list[dict[str, Any]]:
    """Compare tender text against historical corpus for recycled/cloned specs."""
    if not text or not corpus:
        return []
    tokens_a = set(text.lower().split())
    flags: list[dict[str, Any]] = []
    for idx, other in enumerate(corpus):
        tokens_b = set(other.lower().split())
        if not tokens_a or not tokens_b:
            continue
        jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
        if jaccard >= 0.65:
            flags.append({"reference_index": idx, "similarity_score": round(jaccard, 3)})
    return flags
