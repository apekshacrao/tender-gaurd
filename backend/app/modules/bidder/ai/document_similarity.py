# Owner: Vishal | Module: Bidder
from collections import defaultdict
from typing import Any

from app.modules.bidder.models import Bid


def detect_duplicate_bid_hashes(bids: list[Bid]) -> list[dict[str, Any]]:
    """Identify distinct bidders submitting identical document SHA-256 hashes."""
    by_hash: dict[str, list[str]] = defaultdict(list)
    for bid in bids:
        if bid.document_hash:
            by_hash[bid.document_hash].append(str(bid.company_id))

    return [
        {"document_hash": doc_hash, "company_ids": cids}
        for doc_hash, cids in by_hash.items()
        if len(set(cids)) >= 2
    ]
