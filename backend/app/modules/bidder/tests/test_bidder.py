# Owner: Vishal | Module: Bidder
from uuid import uuid4

from app.modules.bidder.ai.relationship_detector import detect_shared_attributes
from app.modules.bidder.graph_builder import build_bidder_graph, summarize_graph_clusters
from app.modules.bidder.models import Company


def test_detect_shared_director_and_cluster() -> None:
    c1 = Company(id=uuid4(), name="Alpha Corp", registration_number="REG-1", director_names=["Jane Doe"])
    c2 = Company(id=uuid4(), name="Beta LLC", registration_number="REG-2", director_names=["Jane Doe"])

    rels = detect_shared_attributes([c1, c2])
    assert len(rels) == 1
    assert rels[0]["relationship_type"] == "shared_director"

    graph = build_bidder_graph(
        [c1.id, c2.id],
        [(rels[0]["source_company_id"], rels[0]["target_company_id"], rels[0]["relationship_type"], 0.95)],
    )
    clusters = summarize_graph_clusters(graph)
    assert len(clusters) == 1
    assert clusters[0]["size"] == 2
