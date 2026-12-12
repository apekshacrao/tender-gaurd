# Owner: Shared | Module: Bidding Integrity
"""Parse ONE combined tender+bidder document into structured fields.

Input is plain text (extracted from the PDF by the existing document_parser).
Labelled fields are matched by regex; anything missing is reported so the
frontend can ask the user for it before the bidding start time.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional

IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
DATE_FORMATS = ["%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"]


@dataclass
class ParsedBidder:
    company_name: str
    owner_name: Optional[str] = None
    registration_number: Optional[str] = None
    experience_years: Optional[float] = None
    past_bids_count: Optional[int] = None
    ip_addresses: list[str] = field(default_factory=list)
    address: Optional[str] = None
    contact_email: Optional[str] = None


@dataclass
class ParsedTenderDocument:
    reference_code: Optional[str]
    title: Optional[str]
    department: Optional[str]
    estimated_value: Optional[float]
    requirements: Optional[str]
    bidding_start: Optional[datetime]
    duration_minutes: Optional[int]
    bidders: list[ParsedBidder]
    missing: list[str]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["bidding_start"] = self.bidding_start.isoformat() if self.bidding_start else None
        return d


def _field(text: str, *labels: str) -> Optional[str]:
    for label in labels:
        m = re.search(rf"{label}\s*[:\-]\s*(.+)", text, re.I)
        if m:
            return m.group(1).strip().splitlines()[0][:255]
    return None


def _parse_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw.strip(), fmt)
        except ValueError:
            continue
    return None


def _split_bidder_blocks(text: str) -> list[str]:
    parts = re.split(r"(?im)^\s*(?=company\s*name\s*[:\-])", text)
    return [p for p in parts if re.search(r"company\s*name\s*[:\-]", p, re.I)]


def _parse_bidder(block: str) -> Optional[ParsedBidder]:
    name = _field(block, r"company\s*name")
    if not name:
        return None
    exp = _field(block, r"experience(?:\s*\(years\))?")
    past = _field(block, r"past\s*bids?(?:\s*count)?")
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", block)
    return ParsedBidder(
        company_name=name,
        owner_name=_field(block, r"(?:owner|director)(?:\s*name)?"),
        registration_number=_field(block, r"(?:registration|cin|gstin)(?:\s*(?:no|number))?"),
        experience_years=float(re.sub(r"[^\d.]", "", exp)) if exp and re.search(r"\d", exp) else None,
        past_bids_count=int(past) if past and past.isdigit() else None,
        ip_addresses=sorted(set(IPV4.findall(block))),
        address=_field(block, r"(?:registered\s*)?address"),
        contact_email=email.group(0) if email else None,
    )


def parse_single_pdf_text(text: str) -> ParsedTenderDocument:
    ref = _field(text, r"(?:reference\s*(?:code|no|id)|tender\s*id)")
    title = _field(text, r"(?:tender\s*title|work\s*name|title)")
    dept = _field(text, r"(?:department|organisation|ministry)")
    value_raw = _field(text, r"(?:estimated\s*(?:value|budget|cost))")
    value = float(re.sub(r"[^\d.]", "", value_raw)) if value_raw and re.search(r"\d", value_raw) else None
    reqs = _field(text, r"(?:requirements|scope)")
    start = _parse_dt(_field(text, r"(?:bidding\s*start(?:\s*(?:date|time))?|bid\s*start)"))
    dur_raw = _field(text, r"(?:bidding\s*duration|duration)")
    duration = None
    if dur_raw:
        m = re.search(r"(\d+)\s*(min|minute|hour|hr|day)", dur_raw, re.I)
        if m:
            n, unit = int(m.group(1)), m.group(2).lower()
            duration = n * (1440 if unit == "day" else 60 if unit.startswith("h") else 1)

    bidders = [b for b in (_parse_bidder(blk) for blk in _split_bidder_blocks(text)) if b]
    missing = [k for k, v in {
        "reference_code": ref, "title": title, "department": dept,
        "estimated_value": value, "bidding_start": start, "duration_minutes": duration,
    }.items() if v in (None, "")]
    if not bidders:
        missing.append("bidders")
    return ParsedTenderDocument(ref, title, dept, value, reqs, start, duration, bidders, missing)
