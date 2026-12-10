# Owner: Chinmay | Module: Tender
from dataclasses import dataclass
import re
from typing import Any, Optional, Sequence
from uuid import UUID

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DEFAULT_DOCUMENT_SIMILARITY_THRESHOLD = 0.65
DEFAULT_SECTION_SIMILARITY_THRESHOLD = 0.60


@dataclass(frozen=True)
class HistoricalTenderRecord:
    """Normalized historical or synthetic corpus item for document similarity comparison."""

    tender_id: str
    reference_code: str
    title: str
    text: str
    is_synthetic: bool = False
    data_source: Optional[str] = None


def _split_sections(text: str) -> list[str]:
    """Split a tender document into meaningful sections/paragraphs for granular matching."""
    raw_blocks = re.split(r"\n{2,}|(?=\n\s*(?:Section|Article|Clause|\d+\.)\s+)", text)
    sections = [re.sub(r"\s+", " ", block).strip() for block in raw_blocks]
    meaningful = [sec for sec in sections if len(sec.split()) >= 5]
    if meaningful:
        return meaningful
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]
    return [line for line in lines if len(line.split()) >= 3] or ([text.strip()] if text.strip() else [])


def _compute_tfidf_cosine(query_text: str, candidate_texts: list[str]) -> list[float]:
    """Compute TF-IDF cosine similarity between query_text and each candidate text."""
    if not query_text.strip() or not candidate_texts:
        return [0.0] * len(candidate_texts)
    vectorizer = TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        ngram_range=(1, 2),
        token_pattern=r"(?u)\b[a-zA-Z0-9]{2,}\b",
    )
    try:
        matrix = vectorizer.fit_transform([query_text, *candidate_texts])
    except ValueError:
        return [0.0] * len(candidate_texts)

    scores = cosine_similarity(matrix[0:1], matrix[1:])[0]
    return [float(score) for score in scores]


def _find_matched_sections(
    query_text: str,
    reference_text: str,
    section_threshold: float,
    max_matches: int = 3,
) -> list[dict[str, Any]]:
    """Identify the highest-similarity section pairs between two documents."""
    query_sections = _split_sections(query_text)
    ref_sections = _split_sections(reference_text)
    if not query_sections or not ref_sections:
        return []

    vectorizer = TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        ngram_range=(1, 2),
        token_pattern=r"(?u)\b[a-zA-Z0-9]{2,}\b",
    )
    try:
        all_sections = query_sections + ref_sections
        matrix = vectorizer.fit_transform(all_sections)
    except ValueError:
        return []

    q_count = len(query_sections)
    sim_matrix = cosine_similarity(matrix[:q_count], matrix[q_count:])

    pairs: list[tuple[float, int, int]] = []
    for qi in range(q_count):
        for ri in range(len(ref_sections)):
            score = float(sim_matrix[qi, ri])
            if score >= section_threshold:
                pairs.append((score, qi, ri))

    pairs.sort(key=lambda item: item[0], reverse=True)
    matches: list[dict[str, Any]] = []
    for score, qi, ri in pairs[:max_matches]:
        q_sec = query_sections[qi]
        r_sec = ref_sections[ri]
        matches.append(
            {
                "section_similarity": round(score, 3),
                "query_excerpt": q_sec[:240] + ("..." if len(q_sec) > 240 else ""),
                "reference_excerpt": r_sec[:240] + ("..." if len(r_sec) > 240 else ""),
            }
        )
    return matches


def _normalize_corpus(
    corpus: Sequence[HistoricalTenderRecord | dict[str, Any] | str] | None,
    exclude_tender_id: Optional[UUID | str] = None,
    exclude_tender_ids: Optional[Sequence[UUID | str]] = None,
) -> list[HistoricalTenderRecord]:
    """Normalize heterogeneous corpus inputs and exclude self-comparisons."""
    if not corpus:
        return []

    excluded: set[str] = set()
    if exclude_tender_id is not None:
        excluded.add(str(exclude_tender_id))
    if exclude_tender_ids:
        excluded.update(str(item) for item in exclude_tender_ids if item is not None)
    normalized: list[HistoricalTenderRecord] = []

    for idx, item in enumerate(corpus):
        if isinstance(item, HistoricalTenderRecord):
            record = item
        elif isinstance(item, dict):
            record = HistoricalTenderRecord(
                tender_id=str(item.get("tender_id") or f"corpus-{idx}"),
                reference_code=str(item.get("reference_code") or f"REF-{idx}"),
                title=str(item.get("title") or f"Historical Tender {idx}"),
                text=str(item.get("text") or ""),
                is_synthetic=bool(item.get("is_synthetic", False)),
                data_source=item.get("data_source"),
            )
        else:
            record = HistoricalTenderRecord(
                tender_id=f"corpus-{idx}",
                reference_code=f"REF-{idx}",
                title=f"Historical Document {idx}",
                text=str(item),
                is_synthetic=False,
            )

        if excluded and (record.tender_id in excluded or record.reference_code in excluded):
            continue
        if not record.text or not record.text.strip():
            continue
        normalized.append(record)

    return normalized


def evaluate_document_similarity(
    text: str,
    corpus: Sequence[HistoricalTenderRecord | dict[str, Any] | str] | None = None,
    *,
    exclude_tender_id: Optional[UUID | str] = None,
    exclude_tender_ids: Optional[Sequence[UUID | str]] = None,
    threshold: float = DEFAULT_DOCUMENT_SIMILARITY_THRESHOLD,
    section_threshold: float = DEFAULT_SECTION_SIMILARITY_THRESHOLD,
) -> dict[str, Any]:
    """Compare tender text against historical records using TF-IDF cosine similarity."""
    records = _normalize_corpus(
        corpus,
        exclude_tender_id=exclude_tender_id,
        exclude_tender_ids=exclude_tender_ids,
    )
    real_count = sum(1 for r in records if not r.is_synthetic)
    synthetic_count = sum(1 for r in records if r.is_synthetic)

    if not text or not text.strip():
        return {
            "status": "unavailable",
            "corpus_status": "no_query_text" if records else "empty",
            "corpus_size": len(records),
            "real_records_count": real_count,
            "synthetic_records_count": synthetic_count,
            "max_similarity_score": None,
            "flags": [],
            "explanation": "No extracted tender text available for similarity comparison.",
        }

    if not records:
        return {
            "status": "unavailable",
            "corpus_status": "empty",
            "corpus_size": 0,
            "real_records_count": 0,
            "synthetic_records_count": 0,
            "max_similarity_score": None,
            "flags": [],
            "explanation": "No historical tender documents are available in the corpus for comparison.",
        }

    doc_scores = _compute_tfidf_cosine(text, [r.text for r in records])
    flags: list[dict[str, Any]] = []

    for idx, (record, score) in enumerate(zip(records, doc_scores)):
        matched_sections = _find_matched_sections(text, record.text, section_threshold=section_threshold)
        if score >= threshold or matched_sections:
            rounded_score = round(score, 3)
            severity = "high" if rounded_score >= 0.85 else "medium"
            source_type = "synthetic_fixture" if record.is_synthetic else "historical_record"
            top_excerpt = (
                matched_sections[0]["query_excerpt"]
                if matched_sections
                else (record.text[:240] + ("..." if len(record.text) > 240 else ""))
            )
            flags.append(
                {
                    "reference_index": idx,
                    "reference_tender_id": record.tender_id,
                    "reference_code": record.reference_code,
                    "reference_title": record.title,
                    "source_type": source_type,
                    "data_source": record.data_source or ("synthetic_demo" if record.is_synthetic else "historical_record"),
                    "is_synthetic": record.is_synthetic,
                    "similarity_score": rounded_score,
                    "matched_sections": matched_sections,
                    "evidence_text": top_excerpt,
                    "severity": severity,
                    "finding_status": "requires_review" if rounded_score >= 0.85 else "potential_concern",
                    "component": "similarity_analyzer",
                    "explanation": (
                        f"TF-IDF cosine similarity of {rounded_score:.2f} with "
                        f"{'synthetic fixture' if record.is_synthetic else 'historical tender'} "
                        f"{record.reference_code} ({len(matched_sections)} matching section(s)). "
                        "Shared boilerplate or recycled technical specifications should be reviewed."
                    ),
                    "recommendation": (
                        f"Verify whether shared sections with {record.reference_code} represent standard "
                        "agency templates or uncustomized recycled specifications."
                    ),
                }
            )

    flags.sort(key=lambda item: item["similarity_score"], reverse=True)
    max_score = round(max(doc_scores), 3) if doc_scores else None
    corpus_status = (
        "synthetic_only"
        if synthetic_count > 0 and real_count == 0
        else ("mixed" if synthetic_count > 0 and real_count > 0 else "historical_available")
    )
    explanation = (
        f"Compared tender against {len(records)} document(s) "
        f"({real_count} historical, {synthetic_count} synthetic); found {len(flags)} similarity flag(s)."
    )
    return {
        "status": "evaluated",
        "corpus_status": corpus_status,
        "corpus_size": len(records),
        "real_records_count": real_count,
        "synthetic_records_count": synthetic_count,
        "max_similarity_score": max_score,
        "flags": flags,
        "explanation": explanation,
    }


def check_document_similarity(
    text: str,
    corpus: Sequence[HistoricalTenderRecord | dict[str, Any] | str] | None = None,
    *,
    exclude_tender_id: Optional[UUID | str] = None,
    threshold: float = DEFAULT_DOCUMENT_SIMILARITY_THRESHOLD,
) -> list[dict[str, Any]]:
    """Backward-compatible wrapper returning similarity flag items."""
    result = evaluate_document_similarity(
        text=text,
        corpus=corpus,
        exclude_tender_id=exclude_tender_id,
        threshold=threshold,
    )
    return result["flags"]
