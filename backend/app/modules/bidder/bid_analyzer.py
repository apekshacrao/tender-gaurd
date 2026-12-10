# Owner: Vishal | Module: Bidder
from typing import Any

from app.modules.bidder.ai.cartel_detector import detect_cartel_clusters
from app.modules.bidder.ai.document_similarity import detect_duplicate_bid_hashes
from app.modules.bidder.ai.price_anomaly import detect_bid_price_anomalies
from app.modules.bidder.ai.relationship_detector import detect_shared_attributes
from app.modules.bidder.graph_builder import build_bidder_graph, summarize_graph_clusters
from app.modules.bidder.models import Bid, Company


def run_bid_analysis(companies: list[Company], bids: list[Bid]) -> dict[str, Any]:
    """Coordinate relationship, cartel, document hash, and price anomaly checks."""
    relationships = detect_shared_attributes(companies)
    graph = build_bidder_graph(
        [c.id for c in companies],
        [(r["source_company_id"], r["target_company_id"], r["relationship_type"], r["confidence_score"]) for r in relationships],
    )
    clusters = summarize_graph_clusters(graph)
    cartel_flags = detect_cartel_clusters(clusters, bids)
    price_anomalies = detect_bid_price_anomalies(bids)
    doc_collisions = detect_duplicate_bid_hashes(bids)

    return {
        "relationships": relationships,
        "clusters": clusters,
        "cartel_flags": cartel_flags,
        "price_anomalies": price_anomalies,
        "doc_collisions": doc_collisions,
    }
