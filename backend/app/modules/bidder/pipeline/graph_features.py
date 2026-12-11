# Owner: Vishal | Module: Bidder Feature Engineering
"""Stage 3.5.5: Evidence-backed NetworkX bidder-tender-organisation graph and centrality metrics."""

from __future__ import annotations

import json
from typing import Any

import networkx as nx
import pandas as pd

from app.modules.bidder.pipeline.participation_features import _canonical_bidder_key


def build_procurement_graph(
    awards_df: pd.DataFrame,
    relationship_edges_df: pd.DataFrame | None = None,
) -> nx.Graph:
    """Build a multi-entity NetworkX graph with explicit provenance & edge evidence."""
    graph = nx.Graph()

    if not awards_df.empty:
        df = awards_df.copy()
        df["bidder_entity_key"] = _canonical_bidder_key(df)
        org_col = "organisation_name" if "organisation_name" in df.columns else "org_name_clean"
        # Include individual tender leaf nodes for smaller graphs; aggregate bidder-organisation &
        # bidder-company edges on million-row datasets so graph construction stays within bounded RAM.
        include_tender_leaves = len(df) <= 50_000

        if include_tender_leaves:
            for row in df.to_dict(orient="records"):
                bidder = row.get("bidder_entity_key")
                tid = row.get("tender_id") or row.get("internal_id")
                org = row.get(org_col)
                matched_cin = row.get("matched_cin")
                res_status = row.get("resolution_status")

                if bidder:
                    b_node = f"bidder:{bidder}"
                    graph.add_node(b_node, node_type="bidder", entity_key=str(bidder))

                if tid:
                    t_node = f"tender:{tid}"
                    graph.add_node(t_node, node_type="tender", tender_id=str(tid))

                if org:
                    o_node = f"org:{org}"
                    graph.add_node(o_node, node_type="organisation", name=str(org))

                if bidder and tid:
                    graph.add_edge(
                        f"bidder:{bidder}",
                        f"tender:{tid}",
                        relationship_type="won",
                        confidence=1.0,
                        weight=1.0,
                        source_record=str(row.get("internal_id") or tid),
                        evidence=json.dumps({"contract_value": row.get("contract_value_amount")}),
                        relevant_dates=str(row.get("contract_date_iso") or row.get("aoc_date_iso") or ""),
                    )

                if bidder and org:
                    o_node = f"org:{org}"
                    b_node = f"bidder:{bidder}"
                    if graph.has_edge(b_node, o_node):
                        graph[b_node][o_node]["weight"] += 1.0
                    else:
                        graph.add_edge(
                            b_node,
                            o_node,
                            relationship_type="awarded_by",
                            confidence=1.0,
                            weight=1.0,
                            source_record=str(row.get("internal_id") or tid or ""),
                            evidence=json.dumps({"organisation": str(org)}),
                            relevant_dates=str(row.get("contract_date_iso") or row.get("aoc_date_iso") or ""),
                        )

                if bidder and matched_cin and res_status == "resolved":
                    c_node = f"company:{matched_cin}"
                    graph.add_node(c_node, node_type="company", cin=str(matched_cin))
                    graph.add_edge(
                        f"bidder:{bidder}",
                        c_node,
                        relationship_type="matched_to_registered_company",
                        confidence=float(row.get("match_confidence") or 0.9),
                        weight=1.0,
                        source_record=str(row.get("internal_id") or ""),
                        evidence=str(row.get("match_evidence") or "{}"),
                        relevant_dates="",
                    )
        else:
            bidders_unique = df["bidder_entity_key"].dropna().astype(str).unique()
            for bidder in bidders_unique:
                graph.add_node(f"bidder:{bidder}", node_type="bidder", entity_key=bidder)

            if org_col in df.columns:
                bo_df = (
                    df[["bidder_entity_key", org_col]]
                    .dropna()
                    .groupby(["bidder_entity_key", org_col], sort=False)
                    .size()
                    .reset_index(name="award_count")
                )
                for bidder, org, w in zip(
                    bo_df["bidder_entity_key"].astype(str),
                    bo_df[org_col].astype(str),
                    bo_df["award_count"].astype(float),
                ):
                    b_node = f"bidder:{bidder}"
                    o_node = f"org:{org}"
                    if o_node not in graph:
                        graph.add_node(o_node, node_type="organisation", name=org)
                    graph.add_edge(
                        b_node,
                        o_node,
                        relationship_type="awarded_by",
                        confidence=1.0,
                        weight=w,
                    )

            if "matched_cin" in df.columns and "resolution_status" in df.columns:
                bc_df = (
                    df[df["resolution_status"] == "resolved"][["bidder_entity_key", "matched_cin"]]
                    .dropna()
                    .drop_duplicates()
                )
                for bidder, cin in zip(bc_df["bidder_entity_key"].astype(str), bc_df["matched_cin"].astype(str)):
                    c_node = f"company:{cin}"
                    if c_node not in graph:
                        graph.add_node(c_node, node_type="company", cin=cin)
                    graph.add_edge(
                        f"bidder:{bidder}",
                        c_node,
                        relationship_type="matched_to_registered_company",
                        confidence=0.9,
                        weight=1.0,
                    )

    if relationship_edges_df is not None and not relationship_edges_df.empty:
        for row in relationship_edges_df.to_dict(orient="records"):
            src = f"bidder:{row['source_entity']}"
            dst = f"bidder:{row['target_entity']}"
            graph.add_node(src, node_type="bidder", entity_key=str(row["source_entity"]))
            graph.add_node(dst, node_type="bidder", entity_key=str(row["target_entity"]))
            graph.add_edge(
                src,
                dst,
                relationship_type=str(row["relationship_type"]),
                confidence=float(row["confidence"]),
                weight=float(row["confidence"]),
                source_record=str(row.get("source_record") or "relationship_analysis"),
                evidence=str(row.get("evidence") or "{}"),
                relevant_dates="",
            )

    return graph


def compute_graph_features(graph: nx.Graph) -> pd.DataFrame:
    """Compute structural graph features per bidder node without labelling communities as collusion."""
    bidder_nodes = [n for n, data in graph.nodes(data=True) if data.get("node_type") == "bidder"]
    if not bidder_nodes:
        return pd.DataFrame(
            columns=[
                "bidder_entity_key",
                "graph_degree",
                "graph_weighted_degree",
                "graph_degree_centrality",
                "connected_component_size",
                "graph_community_id",
            ]
        )

    centrality = nx.degree_centrality(graph)
    comp_map: dict[str, int] = {}
    for comp in nx.connected_components(graph):
        size = len(comp)
        for node in comp:
            comp_map[node] = size

    comm_map: dict[str, int] = {}
    if graph.number_of_edges() > 0:
        if graph.number_of_nodes() <= 5_000:
            communities = nx.community.greedy_modularity_communities(graph)
        else:
            communities = nx.community.louvain_communities(graph, weight="weight", seed=42)
        for comm_id, comm_nodes in enumerate(communities):
            for node in comm_nodes:
                comm_map[node] = comm_id
    else:
        for idx, node in enumerate(graph.nodes()):
            comm_map[node] = idx

    rows: list[dict[str, Any]] = []
    for node in sorted(bidder_nodes):
        entity_key = graph.nodes[node].get("entity_key", node.replace("bidder:", "", 1))
        weighted_deg = sum(
            float(data.get("weight", 1.0)) for _, _, data in graph.edges(node, data=True)
        )
        rows.append(
            {
                "bidder_entity_key": str(entity_key),
                "graph_degree": int(graph.degree(node)),
                "graph_weighted_degree": round(weighted_deg, 4),
                "graph_degree_centrality": round(float(centrality.get(node, 0.0)), 6),
                "connected_component_size": int(comp_map.get(node, 1)),
                "graph_community_id": int(comm_map.get(node, -1)),
            }
        )

    return pd.DataFrame(rows)
