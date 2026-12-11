# Owner: Vishal | Module: Bidder Data Pipeline
"""Staged, evidence-preserving entity resolution linking bidders to MCA registered companies."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterable, Mapping, Optional

import pandas as pd
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.normalizers import (
    clean_whitespace,
    normalize_address,
    normalize_cin,
    normalize_company_name,
    normalize_state_name,
)

_CIN_IN_TEXT_RE = re.compile(r"\b([LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}|F\d{5})\b", re.IGNORECASE)


@dataclass(frozen=True)
class EntityResolutionMatch:
    """Audit-ready resolution result linking a bidder mention to a candidate company."""

    bidder_name_raw: Optional[str]
    bidder_name_clean: Optional[str]
    bidder_match_key: Optional[str]
    matched_cin: Optional[str]
    matched_company_name_raw: Optional[str]
    match_method: str
    match_confidence: float
    resolution_status: str  # "resolved" | "needs_review" | "unresolved"
    match_evidence: str  # JSON string


def _tokenize(text: Optional[str]) -> set[str]:
    if not text:
        return set()
    return {tok for tok in re.findall(r"[a-z0-9]+", text.lower()) if len(tok) >= 2}


def _address_overlap_score(addr_a: Optional[str], addr_b: Optional[str]) -> float:
    toks_a = _tokenize(addr_a)
    toks_b = _tokenize(addr_b)
    if not toks_a or not toks_b:
        return 0.0
    union = toks_a | toks_b
    return round(len(toks_a & toks_b) / len(union), 4) if union else 0.0


class _BaseResolutionMixin:
    """Shared staged entity resolution scoring logic."""

    def _get_by_cin(self, cin: str) -> Optional[dict[str, Any]]:
        raise NotImplementedError

    def _get_by_match_key(self, match_key: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def _get_by_prefix(self, prefix: str, limit: int) -> list[dict[str, Any]]:
        raise NotImplementedError

    def _find_best_fuzzy_candidate(
        self,
        match_key: str,
        fuzzy_threshold: float,
        max_candidates_per_bucket: int,
    ) -> tuple[float, Optional[dict[str, Any]]]:
        first_token = match_key.split(" ", 1)[0]
        bucket = self._get_by_prefix(first_token[:4], max_candidates_per_bucket) if first_token else []
        if not bucket:
            return 0.0, None
        la = len(match_key)
        matcher = SequenceMatcher(None, "", match_key)
        best_sim = 0.0
        best_comp: Optional[dict[str, Any]] = None
        for comp in bucket:
            comp_key = comp.get("company_name_match_key") or ""
            if not comp_key:
                continue
            lb = len(comp_key)
            if 2 * min(la, lb) < fuzzy_threshold * (la + lb):
                continue
            matcher.set_seq1(comp_key)
            if matcher.real_quick_ratio() < fuzzy_threshold:
                continue
            if matcher.quick_ratio() < fuzzy_threshold:
                continue
            sim = matcher.ratio()
            if sim >= fuzzy_threshold and sim > best_sim:
                best_sim = sim
                best_comp = comp
        return best_sim, best_comp

    def resolve_bidder(
        self,
        bidder_name_raw: Any,
        bidder_address: Optional[str] = None,
        bidder_state: Optional[str] = None,
        fuzzy_threshold: float = 0.88,
        max_candidates_per_bucket: int = 250,
    ) -> EntityResolutionMatch:
        """Resolve a bidder mention without auto-merging ambiguous or weak fuzzy matches."""
        name_clean, match_key = normalize_company_name(bidder_name_raw)
        addr_norm = normalize_address(bidder_address)
        state_norm = normalize_state_name(bidder_state)

        if not name_clean:
            return EntityResolutionMatch(
                bidder_name_raw=bidder_name_raw,
                bidder_name_clean=None,
                bidder_match_key=None,
                matched_cin=None,
                matched_company_name_raw=None,
                match_method="none",
                match_confidence=0.0,
                resolution_status="unresolved",
                match_evidence=json.dumps({"reason": "missing_bidder_name"}),
            )

        # Stage 1: Exact CIN match if a real CIN appears in the bidder text
        cin_hit = _CIN_IN_TEXT_RE.search(name_clean)
        if cin_hit:
            cin_cand, cin_valid = normalize_cin(cin_hit.group(1))
            if cin_valid and cin_cand:
                comp = self._get_by_cin(cin_cand)
                if comp:
                    return EntityResolutionMatch(
                        bidder_name_raw=bidder_name_raw,
                        bidder_name_clean=name_clean,
                        bidder_match_key=match_key,
                        matched_cin=comp.get("cin_normalized"),
                        matched_company_name_raw=comp.get("company_name_raw"),
                        match_method="exact_cin",
                        match_confidence=1.0,
                        resolution_status="resolved",
                        match_evidence=json.dumps({"cin": cin_cand}),
                    )

        # Stage 2: Exact normalized legal-name match
        if match_key:
            candidates = self._get_by_match_key(match_key)
            if candidates:
                best_comp, best_score, evidence = self._score_candidates(
                    candidates,
                    base_score=0.90,
                    addr_norm=addr_norm,
                    state_norm=state_norm,
                    name_similarity=1.0,
                )
                is_unique = len(candidates) == 1
                status = "resolved" if (is_unique or best_score >= 0.94) else "needs_review"
                evidence["candidate_count"] = len(candidates)
                return EntityResolutionMatch(
                    bidder_name_raw=bidder_name_raw,
                    bidder_name_clean=name_clean,
                    bidder_match_key=match_key,
                    matched_cin=best_comp.get("cin_normalized"),
                    matched_company_name_raw=best_comp.get("company_name_raw"),
                    match_method="exact_normalized_name",
                    match_confidence=best_score,
                    resolution_status=status,
                    match_evidence=json.dumps(evidence),
                )

        # Stage 3: Controlled fuzzy matching (never auto-merged as resolved)
        if match_key:
            top_sim, top_comp = self._find_best_fuzzy_candidate(
                match_key=match_key,
                fuzzy_threshold=fuzzy_threshold,
                max_candidates_per_bucket=max_candidates_per_bucket,
            )
            if top_comp is not None:
                _, final_score, evidence = self._score_candidates(
                    [top_comp],
                    base_score=round(0.60 + (top_sim - fuzzy_threshold) * 1.5, 4),
                    addr_norm=addr_norm,
                    state_norm=state_norm,
                    name_similarity=round(top_sim, 4),
                )
                return EntityResolutionMatch(
                    bidder_name_raw=bidder_name_raw,
                    bidder_name_clean=name_clean,
                    bidder_match_key=match_key,
                    matched_cin=top_comp.get("cin_normalized"),
                    matched_company_name_raw=top_comp.get("company_name_raw"),
                    match_method="fuzzy_name",
                    match_confidence=min(0.89, final_score),
                    resolution_status="needs_review",
                    match_evidence=json.dumps(evidence),
                )

        return EntityResolutionMatch(
            bidder_name_raw=bidder_name_raw,
            bidder_name_clean=name_clean,
            bidder_match_key=match_key,
            matched_cin=None,
            matched_company_name_raw=None,
            match_method="none",
            match_confidence=0.0,
            resolution_status="unresolved",
            match_evidence=json.dumps({"reason": "no_matching_company_candidate"}),
        )

    def _score_candidates(
        self,
        candidates: list[dict[str, Any]],
        base_score: float,
        addr_norm: Optional[str],
        state_norm: Optional[str],
        name_similarity: float,
    ) -> tuple[dict[str, Any], float, dict[str, Any]]:
        best_comp = candidates[0]
        best_score = base_score
        best_ev: dict[str, Any] = {
            "name_similarity": name_similarity,
            "address_overlap": 0.0,
            "state_match": False,
        }
        for comp in candidates:
            score = base_score
            comp_state = clean_whitespace(comp.get("registered_state_clean"))
            state_match = bool(state_norm and comp_state and state_norm.lower() == comp_state.lower())
            addr_overlap = _address_overlap_score(addr_norm, comp.get("registered_office_address_clean"))
            if state_match:
                score += 0.04
            if addr_overlap >= 0.45:
                score += 0.05
            score = min(0.98, round(score, 4))
            if score > best_score or comp is candidates[0]:
                best_score = score
                best_comp = comp
                best_ev = {
                    "name_similarity": name_similarity,
                    "address_overlap": addr_overlap,
                    "state_match": state_match,
                }
        return best_comp, best_score, best_ev


class CompanyResolutionIndex(_BaseResolutionMixin):
    """In-memory candidate index over cleaned company profiles (ideal for tests and small subsets)."""

    def __init__(self, companies: Iterable[Mapping[str, Any]]) -> None:
        self.by_cin: dict[str, dict[str, Any]] = {}
        self.by_match_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.by_prefix_token: dict[str, list[dict[str, Any]]] = defaultdict(list)

        for comp in companies:
            rec = dict(comp)
            cin = rec.get("cin_normalized")
            if cin:
                self.by_cin[str(cin).upper()] = rec
            mkey = rec.get("company_name_match_key")
            if mkey:
                mkey_str = str(mkey)
                self.by_match_key[mkey_str].append(rec)
                first_token = mkey_str.split(" ", 1)[0]
                if first_token:
                    self.by_prefix_token[first_token[:4]].append(rec)

    def _get_by_cin(self, cin: str) -> Optional[dict[str, Any]]:
        return self.by_cin.get(cin.upper())

    def _get_by_match_key(self, match_key: str) -> list[dict[str, Any]]:
        return self.by_match_key.get(match_key, [])

    def _get_by_prefix(self, prefix: str, limit: int) -> list[dict[str, Any]]:
        return self.by_prefix_token.get(prefix, [])[:limit]


class DiskBackedCompanyResolutionIndex(_BaseResolutionMixin):
    """SQLite-backed candidate index for resolving bidders against 2M+ companies in bounded RAM."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute("PRAGMA cache_size=-262144")
        self._conn.execute("PRAGMA temp_store=MEMORY")
        self._conn.row_factory = sqlite3.Row
        self._cache: dict[tuple[Any, Any, Any], EntityResolutionMatch] = {}
        self._mkey_cache: dict[str, list[dict[str, Any]]] = {}
        self._unresolved_mkeys: set[str] = set()
        self._known_cins: set[str] = set()
        self._known_mkeys: set[str] = set()
        self._prefix_mkeys: dict[str, list[str]] = defaultdict(list)

        for cin_val, mkey_val, pfx_val in self._conn.execute(
            "SELECT cin_normalized, company_name_match_key, prefix_token FROM companies"
        ):
            if cin_val:
                self._known_cins.add(str(cin_val).upper())
            if mkey_val:
                mkey_str = str(mkey_val)
                self._known_mkeys.add(mkey_str)
                if pfx_val:
                    bucket = self._prefix_mkeys[str(pfx_val)]
                    if len(bucket) < 250:
                        bucket.append(mkey_str)

    @classmethod
    def build_from_parquet_dir(
        cls, companies_dir: Path, db_path: Path, max_rows: Optional[int] = None
    ) -> "DiskBackedCompanyResolutionIndex":
        db_path.parent.mkdir(parents=True, exist_ok=True)
        if db_path.exists():
            db_path.unlink()

        conn = sqlite3.connect(str(db_path))
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
        conn.execute("PRAGMA cache_size=-262144")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute(
            """
            CREATE TABLE companies (
                cin_normalized TEXT,
                company_name_raw TEXT,
                company_name_match_key TEXT,
                prefix_token TEXT,
                registered_state_clean TEXT,
                registered_office_address_clean TEXT
            )
            """
        )

        cols = [
            "cin_normalized",
            "company_name_raw",
            "company_name_match_key",
            "registered_state_clean",
            "registered_office_address_clean",
        ]
        loaded = 0
        for part in sorted(companies_dir.glob("part_*.parquet")):
            df = pq.read_table(part, columns=cols).to_pandas()
            if max_rows is not None:
                remaining = max_rows - loaded
                if remaining <= 0:
                    break
                df = df.head(remaining)
            rows = []
            for r in df.to_dict(orient="records"):
                mkey = r.get("company_name_match_key")
                prefix = str(mkey).split(" ", 1)[0][:4] if mkey else None
                rows.append(
                    (
                        r.get("cin_normalized"),
                        r.get("company_name_raw"),
                        mkey,
                        prefix,
                        r.get("registered_state_clean"),
                        r.get("registered_office_address_clean"),
                    )
                )
            conn.executemany(
                "INSERT INTO companies VALUES (?, ?, ?, ?, ?, ?)", rows
            )
            loaded += len(rows)

        conn.execute("CREATE INDEX idx_comp_cin ON companies (cin_normalized)")
        conn.execute("CREATE INDEX idx_comp_mkey ON companies (company_name_match_key)")
        conn.execute("CREATE INDEX idx_comp_prefix ON companies (prefix_token)")
        conn.commit()
        conn.close()
        return cls(db_path)

    def _get_by_cin(self, cin: str) -> Optional[dict[str, Any]]:
        cin_u = cin.upper()
        if cin_u not in self._known_cins:
            return None
        row = self._conn.execute(
            "SELECT cin_normalized, company_name_raw, company_name_match_key, registered_state_clean, registered_office_address_clean "
            "FROM companies WHERE cin_normalized = ? LIMIT 1",
            (cin_u,),
        ).fetchone()
        return dict(row) if row else None

    def _get_by_match_key(self, match_key: str) -> list[dict[str, Any]]:
        if match_key not in self._known_mkeys:
            return []
        cached = self._mkey_cache.get(match_key)
        if cached is not None:
            return cached
        rows = self._conn.execute(
            "SELECT cin_normalized, company_name_raw, company_name_match_key, registered_state_clean, registered_office_address_clean "
            "FROM companies WHERE company_name_match_key = ? LIMIT 50",
            (match_key,),
        ).fetchall()
        res = [dict(r) for r in rows]
        if len(self._mkey_cache) < 100_000:
            self._mkey_cache[match_key] = res
        return res

    def _get_by_prefix(self, prefix: str, limit: int) -> list[dict[str, Any]]:
        mkeys = self._prefix_mkeys.get(prefix, ())[:limit]
        out: list[dict[str, Any]] = []
        for mk in mkeys:
            out.extend(self._get_by_match_key(mk))
        return out

    def _find_best_fuzzy_candidate(
        self,
        match_key: str,
        fuzzy_threshold: float,
        max_candidates_per_bucket: int,
    ) -> tuple[float, Optional[dict[str, Any]]]:
        if match_key in self._unresolved_mkeys:
            return 0.0, None
        first_token = match_key.split(" ", 1)[0]
        mkeys = self._prefix_mkeys.get(first_token[:4], ())[:max_candidates_per_bucket] if first_token else ()
        if not mkeys:
            return 0.0, None
        la = len(match_key)
        matcher = SequenceMatcher(None, "", match_key)
        best_sim = 0.0
        best_mkey: Optional[str] = None
        for comp_key in mkeys:
            lb = len(comp_key)
            if 2 * min(la, lb) < fuzzy_threshold * (la + lb):
                continue
            matcher.set_seq1(comp_key)
            if matcher.real_quick_ratio() < fuzzy_threshold:
                continue
            if matcher.quick_ratio() < fuzzy_threshold:
                continue
            sim = matcher.ratio()
            if sim >= fuzzy_threshold and sim > best_sim:
                best_sim = sim
                best_mkey = comp_key
        if best_mkey is None:
            if len(self._unresolved_mkeys) < 500_000:
                self._unresolved_mkeys.add(match_key)
            return 0.0, None
        cands = self._get_by_match_key(best_mkey)
        return best_sim, (cands[0] if cands else None)

    def resolve_bidder(
        self,
        bidder_name_raw: Any,
        bidder_address: Optional[str] = None,
        bidder_state: Optional[str] = None,
        fuzzy_threshold: float = 0.88,
        max_candidates_per_bucket: int = 250,
    ) -> EntityResolutionMatch:
        cache_key = (
            None if bidder_name_raw is None or bidder_name_raw != bidder_name_raw else str(bidder_name_raw),
            None if bidder_address is None or bidder_address != bidder_address else str(bidder_address),
            None if bidder_state is None or bidder_state != bidder_state else str(bidder_state),
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached
        res = super().resolve_bidder(
            bidder_name_raw=bidder_name_raw,
            bidder_address=bidder_address,
            bidder_state=bidder_state,
            fuzzy_threshold=fuzzy_threshold,
            max_candidates_per_bucket=max_candidates_per_bucket,
        )
        if len(self._cache) < 250_000:
            self._cache[cache_key] = res
        return res

    def close(self) -> None:
        self._conn.close()


def resolve_bidders_dataframe(
    bidders_df: pd.DataFrame,
    index: _BaseResolutionMixin,
    bidder_col: str = "selected_bidder_name_raw",
    address_col: str = "selected_bidder_address",
    state_col: Optional[str] = None,
) -> pd.DataFrame:
    """Resolve a DataFrame of bidder mentions using any resolution index."""
    if bidders_df.empty:
        return pd.DataFrame(
            columns=[
                "bidder_name_raw",
                "bidder_name_clean",
                "bidder_match_key",
                "matched_cin",
                "matched_company_name_raw",
                "match_method",
                "match_confidence",
                "resolution_status",
                "match_evidence",
            ]
        )
    names = bidders_df[bidder_col].tolist() if bidder_col in bidders_df.columns else [None] * len(bidders_df)
    addrs = bidders_df[address_col].tolist() if address_col in bidders_df.columns else [None] * len(bidders_df)
    states = bidders_df[state_col].tolist() if state_col and state_col in bidders_df.columns else [None] * len(bidders_df)

    results: list[dict[str, Any]] = []
    for b_raw, b_addr, b_state in zip(names, addrs, states):
        res = index.resolve_bidder(
            bidder_name_raw=b_raw,
            bidder_address=b_addr,
            bidder_state=b_state,
        )
        results.append(
            {
                "bidder_name_raw": res.bidder_name_raw,
                "bidder_name_clean": res.bidder_name_clean,
                "bidder_match_key": res.bidder_match_key,
                "matched_cin": res.matched_cin,
                "matched_company_name_raw": res.matched_company_name_raw,
                "match_method": res.match_method,
                "match_confidence": res.match_confidence,
                "resolution_status": res.resolution_status,
                "match_evidence": res.match_evidence,
            }
        )
    return pd.DataFrame(results)
