# Owner: Vishal | Module: Bidder Feature Engineering
"""Stage 3.5.4: Evidence-linked relationship features (no fabricated director or collusion claims)."""

from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
import json
from typing import Any

import pandas as pd


def compute_company_relationship_edges(
    companies_df: pd.DataFrame,
    awards_df: pd.DataFrame | None = None,
    name_similarity_threshold: float = 0.90,
) -> pd.DataFrame:
    """Detect verifiable structural signals (shared normalized address, similar legal names, shared-org awards).

    Limitations enforced:
    - Registered company dataset does NOT contain director names; shared_director edges are never fabricated.
    - Shared addresses or similar names are recorded strictly as factual evidence, not proof of collusion.
    """
    edges: list[dict[str, Any]] = []

    if not companies_df.empty:
        # 1. Exact normalized registered office address links (among companies with non-trivial address length)
        by_addr: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in companies_df.to_dict(orient="records"):
            addr = row.get("registered_office_address_clean")
            cin = row.get("cin_normalized")
            if addr and cin and len(str(addr)) >= 12:
                by_addr[str(addr).upper()].append(row)

        for addr_key, group in by_addr.items():
            if 2 <= len(group) <= 25:
                for i in range(len(group)):
                    for j in range(i + 1, len(group)):
                        c1, c2 = group[i], group[j]
                        edges.append(
                            {
                                "source_entity": str(c1["cin_normalized"]),
                                "target_entity": str(c2["cin_normalized"]),
                                "relationship_type": "shared_registered_address",
                                "confidence": 0.75,
                                "evidence": json.dumps({"address": addr_key}),
                                "source_record": "registered_companies",
                            }
                        )

        # 2. Controlled similar-legal-name pairs blocked by first token prefix (evidence only, never auto-merged)
        by_prefix: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in companies_df.to_dict(orient="records"):
            mkey = row.get("company_name_match_key")
            cin = row.get("cin_normalized")
            if mkey and cin:
                first_tok = str(mkey).split(" ", 1)[0]
                if len(first_tok) >= 3:
                    by_prefix[first_tok[:4]].append(row)

        for bucket in by_prefix.values():
            if len(bucket) < 2 or len(bucket) > 50:
                continue
            for i in range(len(bucket)):
                for j in range(i + 1, len(bucket)):
                    c1, c2 = bucket[i], bucket[j]
                    k1, k2 = str(c1["company_name_match_key"]), str(c2["company_name_match_key"])
                    if k1 == k2:
                        sim = 1.0
                    else:
                        sim = SequenceMatcher(None, k1, k2).ratio()
                    if sim >= name_similarity_threshold:
                        edges.append(
                            {
                                "source_entity": str(c1["cin_normalized"]),
                                "target_entity": str(c2["cin_normalized"]),
                                "relationship_type": "similar_legal_name",
                                "confidence": round(sim * 0.85, 4),
                                "evidence": json.dumps(
                                    {"name_a": k1, "name_b": k2, "similarity": round(sim, 4)}
                                ),
                                "source_record": "registered_companies",
                            }
                        )

    # 3. Repeated awards within the same organisation (links two winners recurring under same buyer)
    if awards_df is not None and not awards_df.empty:
        org_col = "organisation_name" if "organisation_name" in awards_df.columns else "org_name_clean"
        if org_col in awards_df.columns:
            key_series = (
                awards_df["matched_cin"]
                if "matched_cin" in awards_df.columns
                else pd.Series([None] * len(awards_df), index=awards_df.index)
            )
            if "selected_bidder_match_key" in awards_df.columns:
                key_series = key_series.fillna(awards_df["selected_bidder_match_key"])
            pairs_df = pd.DataFrame(
                {"org": awards_df[org_col], "bidder": key_series}
            ).dropna().drop_duplicates()
            for org_name, grp in pairs_df.groupby("org", sort=False):
                bidders = sorted({str(v) for v in grp["bidder"].tolist()})
                if 2 <= len(bidders) <= 30:
                    for i in range(len(bidders)):
                        for j in range(i + 1, len(bidders)):
                            edges.append(
                                {
                                    "source_entity": bidders[i],
                                    "target_entity": bidders[j],
                                    "relationship_type": "shared_awarding_organisation",
                                    "confidence": 0.50,
                                    "evidence": json.dumps({"organisation": str(org_name)}),
                                    "source_record": "aoc_awards",
                                }
                            )

    if not edges:
        return pd.DataFrame(
            columns=[
                "source_entity",
                "target_entity",
                "relationship_type",
                "confidence",
                "evidence",
                "source_record",
            ]
        )
    return pd.DataFrame(edges).drop_duplicates(
        subset=["source_entity", "target_entity", "relationship_type"]
    )
