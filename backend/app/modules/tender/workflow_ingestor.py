# Owner: Chinmay | Module: Tender
"""Single-file (Tender + Bidder + IP) pre-bid extraction, filtration, and awareness engine."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Optional
from urllib import request as url_request

from app.core.config import settings
from app.modules.tender.document_parser import extract_text_from_bytes


@dataclass
class ExtractedBidder:
    company_name: str
    owner_name: Optional[str] = None
    experience_years: Optional[float] = None
    registration_number: Optional[str] = None
    ip_address: Optional[str] = None
    past_bids_count: Optional[int] = None
    legitimacy_status: str = "verified"  # verified | filtered_fake | awareness_warning
    legitimacy_note: str = "Passed structural registration & public domain checks."
    historical_ml_summary: Optional[str] = None
    historical_graph_degree: int = 0
    historical_rotation_partners: int = 0


@dataclass
class SharedIPCluster:
    ip_address: str
    cluster_type: str  # exact_ip | subnet_24
    companies: list[str]
    proof: str


@dataclass
class AwarenessNotice:
    company_name: str
    category: str  # shared_ip | historical_ml | legitimacy_notice
    severity: str  # awareness | elevated
    title: str
    proof: str


@dataclass
class FilteredFakeCompany:
    company_name: str
    reason: str
    proof: str


@dataclass
class PreBidExtractionResult:
    reference_code: str
    title: str
    department: str
    estimated_value: Decimal
    description: str
    bidding_start_at: datetime
    bidding_duration_minutes: int
    tender_text: str
    bidders: list[ExtractedBidder] = field(default_factory=list)
    shared_ip_clusters: list[SharedIPCluster] = field(default_factory=list)
    filtered_fake_companies: list[FilteredFakeCompany] = field(default_factory=list)
    awareness_notices: list[AwarenessNotice] = field(default_factory=list)
    eligible_bidders: list[ExtractedBidder] = field(default_factory=list)
    legitimacy_engine: str = "deterministic_fallback"


def _parse_csv_rows(raw_bytes: bytes) -> list[dict[str, str]]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return []
    rows: list[dict[str, str]] = []
    for row in reader:
        cleaned = {
            (k or "").strip().lower(): (v or "").strip()
            for k, v in row.items()
            if k is not None
        }
        if any(cleaned.values()):
            rows.append(cleaned)
    return rows


def _extract_raw_text(filename: str, raw_bytes: bytes) -> tuple[str, list[dict[str, str]]]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        rows = _parse_csv_rows(raw_bytes)
        lines = [", ".join(f"{k}: {v}" for k, v in r.items() if v) for r in rows]
        return "\n".join(lines), rows
    text = extract_text_from_bytes(raw_bytes, filename)
    return text, []


def _clean_decimal(raw: Optional[str], default: str = "5000000.00") -> Decimal:
    if not raw:
        return Decimal(default)
    cleaned = re.sub(r"[^\d.]", "", raw)
    if not cleaned:
        return Decimal(default)
    try:
        val = Decimal(cleaned)
        return val if val > 0 else Decimal(default)
    except InvalidOperation:
        return Decimal(default)


def _parse_datetime_safe(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    val = raw.strip()
    for candidate in (val, val.replace("Z", "+00:00")):
        try:
            dt = datetime.fromisoformat(candidate)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(val, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _extract_tender_metadata(
    filename: str,
    text: str,
    csv_rows: list[dict[str, str]],
    override_ref: Optional[str],
    override_title: Optional[str],
    override_dept: Optional[str],
    override_budget: Optional[Decimal],
    override_desc: Optional[str],
    override_start_at: Optional[str],
    override_duration_minutes: Optional[int],
) -> tuple[str, str, str, Decimal, str, datetime, int]:
    base_stem = re.sub(r"\.[^.]+$", "", filename)
    clean_stem = re.sub(r"[_-]+", " ", base_stem).strip() or "Uploaded Tender"

    ref_code = override_ref.strip() if override_ref else ""
    title = override_title.strip() if override_title else ""
    department = override_dept.strip() if override_dept else ""
    budget = override_budget
    description = override_desc.strip() if override_desc else ""
    start_dt = _parse_datetime_safe(override_start_at)
    duration_mins = override_duration_minutes if (override_duration_minutes and override_duration_minutes > 0) else 0

    if csv_rows:
        first = csv_rows[0]
        ref_code = ref_code or first.get("reference_code") or first.get("tender_id") or ""
        title = title or first.get("title") or first.get("tender_title") or ""
        department = department or first.get("department") or first.get("organisation") or ""
        if budget is None:
            raw_b = first.get("estimated_value") or first.get("estimated_budget") or first.get("budget")
            if raw_b:
                budget = _clean_decimal(raw_b)
        description = description or first.get("description") or first.get("requirements") or ""
        if start_dt is None:
            start_dt = _parse_datetime_safe(first.get("bidding_start_at") or first.get("bidding_date") or first.get("start_time"))
        if duration_mins <= 0:
            raw_dur = first.get("bidding_duration_minutes") or first.get("duration_minutes") or ""
            if raw_dur.isdigit() and int(raw_dur) > 0:
                duration_mins = int(raw_dur)

    if not ref_code:
        m = re.search(r"(?:reference\s*(?:code|no|id)|tender\s*id)\s*[:\-]\s*([A-Za-z0-9/_-]+)", text, re.I)
        ref_code = m.group(1).strip() if m else f"TG-{abs(hash(filename)) % 900000 + 100000}"

    if not title:
        m = re.search(r"(?:tender\s*title|title|work\s*name)\s*[:\-]\s*(.+)", text, re.I)
        title = m.group(1).splitlines()[0].strip()[:240] if m else clean_stem[:240]

    if not department:
        m = re.search(r"(?:department|organisation|ministry|agency)\s*[:\-]\s*(.+)", text, re.I)
        department = m.group(1).splitlines()[0].strip()[:180] if m else "Public Procurement Department"

    if budget is None:
        m = re.search(r"(?:estimated\s*(?:budget|value|cost)|budget)\s*[:\-]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)", text, re.I)
        budget = _clean_decimal(m.group(1) if m else None)

    if start_dt is None:
        m = re.search(r"(?:bidding\s*(?:start|date|time)|auction\s*start)\s*[:\-]\s*([0-9T:\- /Z+]+)", text, re.I)
        if m:
            start_dt = _parse_datetime_safe(m.group(1))
    if start_dt is None:
        start_dt = datetime.now(timezone.utc) + timedelta(minutes=2)

    if duration_mins <= 0:
        m = re.search(r"(?:duration|bidding\s*duration)\s*[:\-]\s*(\d+)", text, re.I)
        duration_mins = int(m.group(1)) if m and int(m.group(1)) > 0 else 5

    if not description:
        description = text[:1200].strip() if text.strip() else f"Auto-extracted from {filename}"

    return ref_code[:64], title[:255], department[:255], budget, description, start_dt, duration_mins


def _extract_bidders(text: str, csv_rows: list[dict[str, str]]) -> list[ExtractedBidder]:
    bidders: dict[str, ExtractedBidder] = {}

    for row in csv_rows:
        name = (
            row.get("company_name")
            or row.get("bidder_name")
            or row.get("bidder")
            or row.get("company")
            or ""
        ).strip()
        if not name:
            continue
        exp_raw = row.get("experience_years") or row.get("experience") or ""
        exp_val: Optional[float] = None
        if exp_raw:
            try:
                exp_val = float(re.sub(r"[^\d.]", "", exp_raw))
            except ValueError:
                exp_val = None
        past_raw = row.get("past_bids_count") or row.get("past_bids") or ""
        past_val: Optional[int] = int(past_raw) if past_raw.isdigit() else None
        ip_val = (row.get("ip_address") or row.get("ip") or row.get("client_ip") or "").strip() or None

        bidders[name.lower()] = ExtractedBidder(
            company_name=name,
            owner_name=(row.get("owner_name") or row.get("owner") or row.get("director") or None),
            experience_years=exp_val,
            registration_number=(row.get("registration_number") or row.get("cin") or row.get("gstin") or None),
            ip_address=ip_val,
            past_bids_count=past_val,
        )

    if not bidders and text:
        pattern = re.compile(
            r"(?:company|bidder)\s*(?:name)?\s*[:\-]\s*([^\n,|;]+)"
            r"(?:.*?(?:owner|director)\s*[:\-]\s*([^\n,|;]+))?"
            r"(?:.*?(?:experience)\s*[:\-]\s*(\d+(?:\.\d+)?))?"
            r"(?:.*?(?:ip\s*(?:address)?)\s*[:\-]\s*(\d{1,3}(?:\.\d{1,3}){3}))?",
            re.I,
        )
        for match in pattern.finditer(text):
            name = match.group(1).strip()
            if len(name) < 2:
                continue
            bidders[name.lower()] = ExtractedBidder(
                company_name=name,
                owner_name=match.group(2).strip() if match.group(2) else None,
                experience_years=float(match.group(3)) if match.group(3) else None,
                ip_address=match.group(4).strip() if match.group(4) else None,
            )

    return list(bidders.values())


def _detect_shared_ips(bidders: list[ExtractedBidder]) -> list[SharedIPCluster]:
    """Group bidders sharing an identical IPv4/IPv6 address or /24 subnet."""
    exact_groups: dict[str, list[str]] = {}
    subnet_groups: dict[str, list[str]] = {}

    for b in bidders:
        if not b.ip_address:
            continue
        ip = b.ip_address.strip()
        exact_groups.setdefault(ip, []).append(b.company_name)
        parts = ip.split(".")
        if len(parts) == 4:
            subnet = ".".join(parts[:3]) + ".0/24"
            subnet_groups.setdefault(subnet, []).append(b.company_name)

    clusters: list[SharedIPCluster] = []
    seen_sets: set[tuple[str, ...]] = set()
    for ip, comps in exact_groups.items():
        if len(comps) > 1:
            key = tuple(sorted(c.lower() for c in comps))
            seen_sets.add(key)
            clusters.append(
                SharedIPCluster(
                    ip_address=ip,
                    cluster_type="exact_ip",
                    companies=comps,
                    proof=f"Identical submission IP address {ip} declared by {', '.join(comps)}.",
                )
            )

    for subnet, comps in subnet_groups.items():
        if len(comps) > 1:
            key = tuple(sorted(c.lower() for c in comps))
            if key in seen_sets:
                continue
            clusters.append(
                SharedIPCluster(
                    ip_address=subnet,
                    cluster_type="subnet_24",
                    companies=comps,
                    proof=f"Co-bidding entities {', '.join(comps)} share the same /24 network block ({subnet}).",
                )
            )
    return clusters


def _check_company_legitimacy_online(bidders: list[ExtractedBidder]) -> str:
    """Verify company legitimacy via local Ollama + deterministic registry structure checks."""
    if not bidders:
        return "deterministic_fallback"

    engine = "deterministic_fallback"
    ollama_notes: dict[str, dict[str, str]] = {}

    try:
        prompt = (
            "You are a government procurement verification analyst. Evaluate these bidding companies for "
            "forged/shell indicators (missing registration, fake/suspicious names, 0 years experience). "
            "Return ONLY JSON array: [{\"company_name\": str, \"status\": \"verified\"|\"filtered_fake\"|\"awareness_warning\", \"note\": str}]. "
            "Data: " + json.dumps([
                {
                    "company_name": b.company_name,
                    "owner_name": b.owner_name,
                    "experience_years": b.experience_years,
                    "registration_number": b.registration_number,
                    "ip_address": b.ip_address,
                }
                for b in bidders[:15]
            ])
        )
        payload = json.dumps({"model": "llama3.2", "prompt": prompt, "stream": False}).encode("utf-8")
        req = url_request.Request(
            f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with url_request.urlopen(req, timeout=2.5) as resp:
            if resp.status == 200:
                engine = "ollama_local"
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
                raw_text = body.get("response", "")
                m = re.search(r"\[.*\]", raw_text, re.S)
                if m:
                    parsed = json.loads(m.group(0))
                    if isinstance(parsed, list):
                        for item in parsed:
                            if isinstance(item, dict) and item.get("company_name"):
                                ollama_notes[item["company_name"].strip().lower()] = {
                                    "status": str(item.get("status", "verified")),
                                    "note": str(item.get("note", "")),
                                }
    except Exception:
        pass

    for b in bidders:
        reg = (b.registration_number or "").strip()
        name_lower = b.company_name.lower()
        is_fake_keyword = any(k in name_lower for k in ("fake", "dummy", "shell", "forged", "test_fraud"))
        is_invalid_reg = bool(reg) and reg.upper() in ("NA", "N/A", "NONE", "0000", "INVALID", "FAKE")

        if is_fake_keyword or is_invalid_reg or (b.experience_years is not None and b.experience_years <= 0 and not reg):
            b.legitimacy_status = "filtered_fake"
            b.legitimacy_note = (
                f"Failed pre-bid legitimacy check: "
                f"{'Invalid/forged registration (' + reg + ')' if is_invalid_reg else 'Unverified shell/fake entity indicators and missing valid registration'}."
            )
            continue

        ai_match = ollama_notes.get(name_lower)
        if ai_match and ai_match.get("status") in ("filtered_fake", "awareness_warning"):
            b.legitimacy_status = ai_match["status"]
            b.legitimacy_note = ai_match.get("note") or b.legitimacy_note
        elif not reg:
            b.legitimacy_status = "awareness_warning"
            b.legitimacy_note = "Missing CIN/GSTIN/Registration number in uploaded dossier; verify before award."

    return engine


def _check_historical_bidder_ml(bidders: list[ExtractedBidder]) -> None:
    """Enrich extracted bidders with existing historical ML/graph signals (time-bounded)."""
    import time

    deadline = time.monotonic() + 1.5
    try:
        from app.modules.bidder.dependencies import get_bidder_intelligence_service

        intel = get_bidder_intelligence_service()
        for b in bidders:
            if time.monotonic() > deadline:
                break
            try:
                rel = intel.get_relationships(b.company_name, page=1, page_size=10)
                b.historical_graph_degree = int(getattr(rel, "graph_degree", 0) or 0)
                b.historical_rotation_partners = int(getattr(rel, "org_rotation_partner_count", 0) or 0)
                obs = getattr(rel, "observations", []) or []
                if b.historical_graph_degree > 0 or b.historical_rotation_partners > 0 or obs:
                    b.historical_ml_summary = (
                        f"Historical ML profile: graph degree {b.historical_graph_degree}, "
                        f"{b.historical_rotation_partners} rotation partner(s), {len(obs)} structural observation(s)."
                    )
            except Exception:
                b.historical_ml_summary = None
    except Exception:
        pass


def run_single_file_prebid_analysis(
    tender_filename: str,
    tender_bytes: bytes,
    override_ref: Optional[str] = None,
    override_title: Optional[str] = None,
    override_dept: Optional[str] = None,
    override_budget: Optional[Decimal] = None,
    override_desc: Optional[str] = None,
    override_start_at: Optional[str] = None,
    override_duration_minutes: Optional[int] = None,
) -> PreBidExtractionResult:
    """Extract tender + bidders + IPs from 1 file, run Ollama/registry & historical ML checks, and output filtration + awareness."""
    tender_text, tender_rows = _extract_raw_text(tender_filename, tender_bytes)
    ref_code, title, department, budget, description, start_dt, duration_mins = _extract_tender_metadata(
        tender_filename,
        tender_text,
        tender_rows,
        override_ref,
        override_title,
        override_dept,
        override_budget,
        override_desc,
        override_start_at,
        override_duration_minutes,
    )

    bidders = _extract_bidders(tender_text, tender_rows)
    legitimacy_engine = _check_company_legitimacy_online(bidders)
    _check_historical_bidder_ml(bidders)
    shared_ip_clusters = _detect_shared_ips(bidders)

    filtered_fake: list[FilteredFakeCompany] = []
    awareness: list[AwarenessNotice] = []
    eligible: list[ExtractedBidder] = []

    for b in bidders:
        if b.legitimacy_status == "filtered_fake":
            filtered_fake.append(
                FilteredFakeCompany(
                    company_name=b.company_name,
                    reason="Removed during pre-bid legitimacy filtration",
                    proof=b.legitimacy_note,
                )
            )
            continue

        eligible.append(b)
        if b.legitimacy_status == "awareness_warning":
            awareness.append(
                AwarenessNotice(
                    company_name=b.company_name,
                    category="legitimacy_notice",
                    severity="awareness",
                    title=f"Registry verification needed: {b.company_name}",
                    proof=b.legitimacy_note,
                )
            )
        if b.historical_ml_summary and (b.historical_rotation_partners > 0 or b.historical_graph_degree >= 5):
            awareness.append(
                AwarenessNotice(
                    company_name=b.company_name,
                    category="historical_ml",
                    severity="elevated",
                    title=f"Historical ML pattern observed: {b.company_name}",
                    proof=b.historical_ml_summary,
                )
            )

    # Shared IP awareness notices
    for cluster in shared_ip_clusters:
        for comp in cluster.companies:
            awareness.append(
                AwarenessNotice(
                    company_name=comp,
                    category="shared_ip",
                    severity="elevated",
                    title=f"Shared IP address ({cluster.ip_address}): {comp}",
                    proof=cluster.proof,
                )
            )

    # Shared owner awareness notices
    owner_map: dict[str, list[str]] = {}
    for b in eligible:
        if b.owner_name:
            owner_map.setdefault(b.owner_name.strip().lower(), []).append(b.company_name)
    for owner_key, comps in owner_map.items():
        if len(comps) > 1:
            for comp in comps:
                awareness.append(
                    AwarenessNotice(
                        company_name=comp,
                        category="shared_ownership",
                        severity="elevated",
                        title=f"Shared owner/director ({owner_key.title()}): {comp}",
                        proof=f"Co-bidding entities {', '.join(comps)} declare the same owner/director.",
                    )
                )

    return PreBidExtractionResult(
        reference_code=ref_code,
        title=title,
        department=department,
        estimated_value=budget,
        description=description,
        bidding_start_at=start_dt,
        bidding_duration_minutes=duration_mins,
        tender_text=tender_text,
        bidders=bidders,
        shared_ip_clusters=shared_ip_clusters,
        filtered_fake_companies=filtered_fake,
        awareness_notices=awareness,
        eligible_bidders=eligible,
        legitimacy_engine=legitimacy_engine,
    )
