# Owner: Vishal | Module: Bidder
from typing import Any
from uuid import UUID

import networkx as nx


def build_bidder_graph(
    company_ids: list[UUID],
    relationships: list[tuple[UUID, UUID, str, float]],
) -> nx.Graph:
    """Construct a NetworkX undirected graph of bidding companies and detected links."""
    graph = nx.Graph()
    for cid in company_ids:
        graph.add_node(str(cid))
    for src, dst, rel_type, weight in relationships:
        graph.add_edge(str(src), str(dst), relationship_type=rel_type, weight=weight)
    return graph


def summarize_graph_clusters(graph: nx.Graph) -> list[dict[str, Any]]:
    """Extract connected components with >= 2 companies as potential collusion rings."""
    clusters: list[dict[str, Any]] = []
    for component in nx.connected_components(graph):
        if len(component) >= 2:
            clusters.append({"company_ids": sorted(component), "size": len(component)})
    return clusters
