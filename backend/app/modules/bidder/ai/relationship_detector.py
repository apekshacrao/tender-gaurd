# Owner: Vishal | Module: Bidder
from typing import Any

from app.modules.bidder.models import Company


def detect_shared_attributes(companies: list[Company]) -> list[dict[str, Any]]:
    """Identify pairs of companies sharing directors or normalized physical addresses."""
    edges: list[dict[str, Any]] = []
    for i in range(len(companies)):
        for j in range(i + 1, len(companies)):
            c1, c2 = companies[i], companies[j]
            directors_1 = {d.strip().lower() for d in (c1.director_names or []) if d.strip()}
            directors_2 = {d.strip().lower() for d in (c2.director_names or []) if d.strip()}
            shared_directors = directors_1 & directors_2
            if shared_directors:
                edges.append(
                    {
                        "source_company_id": c1.id,
                        "target_company_id": c2.id,
                        "relationship_type": "shared_director",
                        "confidence_score": 0.95,
                        "evidence_meta": {"directors": sorted(shared_directors)},
                    }
                )
                continue
            if c1.address and c2.address and c1.address.strip().lower() == c2.address.strip().lower():
                edges.append(
                    {
                        "source_company_id": c1.id,
                        "target_company_id": c2.id,
                        "relationship_type": "shared_address",
                        "confidence_score": 0.8,
                        "evidence_meta": {"address": c1.address},
                    }
                )
    return edges
