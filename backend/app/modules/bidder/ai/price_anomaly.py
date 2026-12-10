# Owner: Vishal | Module: Bidder
from typing import Any

import numpy as np

from app.modules.bidder.models import Bid


def detect_bid_price_anomalies(bids: list[Bid]) -> list[dict[str, Any]]:
    """Detect statistical bid-amount outliers or suspiciously tight clustering."""
    if len(bids) < 3:
        return []
    amounts = np.array([float(b.bid_amount) for b in bids], dtype=float)
    mean = float(np.mean(amounts))
    std = float(np.std(amounts))
    if mean <= 0:
        return []

    anomalies: list[dict[str, Any]] = []
    cv = std / mean
    if cv < 0.015:
        anomalies.append(
            {
                "type": "tight_bid_clustering",
                "coefficient_of_variation": round(cv, 4),
                "company_ids": [str(b.company_id) for b in bids],
            }
        )
    return anomalies
