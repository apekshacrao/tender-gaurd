# Owner: Vishal | Module: Bidder
from typing import Any

from app.modules.bidder.models import Bid


def detect_cartel_clusters(clusters: list[dict[str, Any]], bids: list[Bid]) -> list[dict[str, Any]]:
    """Flag connected company clusters participating in the same tender."""
    bidding_companies = {str(bid.company_id) for bid in bids}
    flags: list[dict[str, Any]] = []
    for cluster in clusters:
        overlapping = [cid for cid in cluster["company_ids"] if cid in bidding_companies]
        if len(overlapping) >= 2:
            flags.append(
                {
                    "company_ids": overlapping,
                    "cluster_size": len(overlapping),
                    "risk_score": min(100.0, 60.0 + len(overlapping) * 15.0),
                }
            )
    return flags
