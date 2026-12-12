# Owner: Chinmay | Module: Tender
"""Official A4 multi-page PDF procurement vigilance report generator using PyMuPDF Story."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import pymupdf
from sqlalchemy.orm import Session

from app.modules.bidder.models import Company
from app.modules.contracts.models import Contract, ContractChange
from app.modules.investigation.models import InvestigationCase
from app.modules.tender.models import Tender, TenderAnalysis, TenderDocument
from app.shared.exceptions import NotFoundException


def _esc(val: Any) -> str:
    if val is None or val == "":
        return "N/A"
    return html.escape(str(val))


def _fmt_inr(val: Any) -> str:
    if val is None or val == "":
        return "N/A"
    try:
        num = float(val)
        return f"INR {num:,.2f}"
    except (TypeError, ValueError):
        return _esc(val)


def _fmt_dt(val: Any) -> str:
    if val is None or val == "":
        return "N/A"
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M UTC")
    raw = str(val)
    return _esc(raw[:19].replace("T", " "))


def _extract_gov_contacts(docs: list[TenderDocument]) -> list[dict[str, str]]:
    """Extract official government contact details from uploaded procurement documents with source references."""
    contacts: list[dict[str, str]] = []
    seen: set[str] = set()

    email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    phone_re = re.compile(r"(?:tel|phone|helpline|contact|fax|mob)\s*[:\-]?\s*([+\d][\d\s\-()]{6,18}\d)", re.I)
    officer_re = re.compile(
        r"((?:nodal|procurement|vigilance|tendering|chief)\s*officer|office\s*address|department\s*address)\s*[:\-]\s*(.+)",
        re.I,
    )

    for doc in docs:
        text = doc.extracted_text or ""
        if not text.strip():
            continue
        source_ref = f"{doc.file_name} (v{doc.version_number})"

        for m in email_re.finditer(text):
            val = m.group(0).strip()
            if val.lower() not in seen:
                seen.add(val.lower())
                contacts.append({"type": "Official Email", "value": val, "source": source_ref})

        for m in phone_re.finditer(text):
            val = m.group(1).strip()
            if val not in seen:
                seen.add(val)
                contacts.append({"type": "Telephone / Helpline", "value": val, "source": source_ref})

        for m in officer_re.finditer(text):
            label = m.group(1).strip().title()
            val = m.group(2).splitlines()[0].strip()[:140]
            if val and val.lower() not in seen:
                seen.add(val.lower())
                contacts.append({"type": label, "value": val, "source": source_ref})

    return contacts


def build_consolidated_tender_pdf(db: Session, tender_id: UUID) -> tuple[bytes, str]:
    """Generate an A4 multi-page TenderGuard Official Procurement Vigilance PDF from live DB records."""
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender:
        raise NotFoundException(f"Tender {tender_id} not found")

    docs = (
        db.query(TenderDocument)
        .filter(TenderDocument.tender_id == tender_id)
        .order_by(TenderDocument.version_number.asc())
        .all()
    )
    analysis = (
        db.query(TenderAnalysis)
        .filter(TenderAnalysis.tender_id == tender_id)
        .order_by(TenderAnalysis.analyzed_at.desc())
        .first()
    )
    contracts = (
        db.query(Contract)
        .filter(Contract.tender_id == tender_id)
        .order_by(Contract.created_at.desc())
        .all()
    )
    cases = (
        db.query(InvestigationCase)
        .filter(InvestigationCase.tender_id == tender_id)
        .order_by(InvestigationCase.created_at.desc())
        .all()
    )

    snap = dict(analysis.report_snapshot or {}) if analysis and isinstance(analysis.report_snapshot, dict) else {}
    prebid = snap.get("prebid_workflow") or {}
    live = snap.get("live_bidding") or {}
    final_rep = live.get("final_report") or {}

    extracted_bidders = prebid.get("extracted_bidders") or []
    filtered_fake = prebid.get("filtered_fake_companies") or []
    suspicious_list = final_rep.get("all_suspicious_companies") or []
    genuine_list = final_rep.get("genuine_companies") or []
    bids_stream = live.get("bids") or []

    # Map latest bid timestamp per company for malpractice bid date reporting
    bid_date_by_company: dict[str, str] = {}
    for b in bids_stream:
        cname = str(b.get("company_name", ""))
        if cname:
            bid_date_by_company[cname] = _fmt_dt(b.get("timestamp"))

    contacts = _extract_gov_contacts(docs)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pub_status = getattr(tender.publication_status, "value", str(tender.publication_status))

    # Build Sections HTML
    genuine_rows = "".join(
        f"<tr><td>{_esc(g.get('rank') or '-')}</td><td>{_esc(g.get('company_name'))}</td>"
        f"<td>{_esc(g.get('owner_name'))}</td><td>{_esc(g.get('experience_years'))} yrs</td>"
        f"<td>{_esc(g.get('registration_number'))}</td><td>{_esc(g.get('ip_address'))}</td>"
        f"<td>{_fmt_inr(g.get('latest_bid'))}</td></tr>"
        for g in genuine_list
    ) or "<tr><td colspan='7'>No post-bidding genuine company records available yet.</td></tr>"

    malpractice_rows = "".join(
        f"<tr><td>{_esc(s.get('company_name'))}</td>"
        f"<td>{_esc(bid_date_by_company.get(str(s.get('company_name', '')), _fmt_dt(tender.created_at)))}</td>"
        f"<td>{_esc(s.get('ip_address'))}</td>"
        f"<td>{_fmt_inr(s.get('latest_bid'))}</td>"
        f"<td>{_esc('; '.join((s.get('past_ml_proof') or []) + (s.get('live_bidding_proof') or []))[:260])}</td></tr>"
        for s in suspicious_list
    )
    for fk in filtered_fake:
        malpractice_rows += (
            f"<tr><td>{_esc(fk.get('company_name'))} (Pre-Bid Excluded)</td>"
            f"<td>{_fmt_dt(tender.created_at)}</td><td>N/A</td><td>Excluded</td>"
            f"<td>{_esc(fk.get('reason'))}: {_esc(fk.get('proof'))}</td></tr>"
        )
    if not malpractice_rows:
        malpractice_rows = "<tr><td colspan='5'>No malpractice or flagged companies recorded.</td></tr>"

    winner_html = "<p>Live auction has not been finalized yet.</p>"
    if final_rep:
        w = final_rep.get("winner") or {}
        alt = final_rep.get("next_legit_candidate") or {}
        w_status = final_rep.get("winner_status", "unknown")
        winner_html = (
            f"<p><strong>Auction Verdict:</strong> {_esc(w_status.replace('_', ' ').upper())}<br/>"
            f"<strong>L1 Bidder:</strong> {_esc(w.get('company_name'))} ({_fmt_inr(w.get('latest_bid'))})</p>"
        )
        if alt:
            winner_html += (
                f"<p><strong>Recommended Next Legitimate Bidder:</strong> {_esc(alt.get('company_name'))} "
                f"({_fmt_inr(alt.get('latest_bid'))}) — {_esc(alt.get('justification'))}</p>"
            )
        elif final_rep.get("future_recommendation"):
            winner_html += f"<p><strong>Recommendation:</strong> {_esc(final_rep.get('future_recommendation'))}</p>"

    # Contracts & Modifications HTML
    contracts_html = ""
    if not contracts:
        contracts_html = "<p>No awarded contract has been registered for this tender yet.</p>"
    else:
        for ctr in contracts:
            holder = db.query(Company).filter(Company.id == ctr.company_id).first()
            changes = (
                db.query(ContractChange)
                .filter(ContractChange.contract_id == ctr.id)
                .order_by(ContractChange.created_at.asc())
                .all()
            )
            orig = float(ctr.original_value or 0)
            curr = float(ctr.current_value or 0)
            esc_pct = ((curr - orig) / orig * 100.0) if orig > 0 else 0.0
            dur_days = (
                (ctr.expected_end_date - ctr.start_date).days
                if ctr.expected_end_date and ctr.start_date
                else None
            )
            c_status = getattr(ctr.status, "value", str(ctr.status))
            contracts_html += (
                f"<table>"
                f"<tr><th>Contract Number</th><td>{_esc(ctr.contract_number)}</td><th>Current Holder</th><td>{_esc(holder.name if holder else str(ctr.company_id))}</td></tr>"
                f"<tr><th>Allotted Budget (Original)</th><td>{_fmt_inr(ctr.original_value)}</td><th>Current Contract Value</th><td>{_fmt_inr(ctr.current_value)} ({esc_pct:+.2f}%)</td></tr>"
                f"<tr><th>Start Date</th><td>{_fmt_dt(ctr.start_date)}</td><th>Expected Deadline</th><td>{_fmt_dt(ctr.expected_end_date)} ({dur_days if dur_days is not None else 'N/A'} days)</td></tr>"
                f"<tr><th>Contract Status</th><td>{_esc(c_status)}</td><th>Health Score</th><td>{ctr.health_score:.1f} / 100</td></tr>"
                f"</table>"
            )
            if changes:
                chg_rows = "".join(
                    f"<tr><td>{_esc(ch.change_type)}</td><td>{_fmt_inr(ch.cost_delta)}</td>"
                    f"<td>{_esc(ch.approval_status)}</td><td>{'YES' if ch.risk_flagged else 'NO'}</td>"
                    f"<td>{_esc(ch.description)}</td></tr>"
                    for ch in changes
                )
                contracts_html += (
                    "<h4>4.1 Contract Modifications & Variations</h4>"
                    "<table><tr><th>Type</th><th>Cost Delta</th><th>Status</th><th>Risk Flagged</th><th>Description</th></tr>"
                    f"{chg_rows}</table>"
                )
            else:
                contracts_html += "<p>No post-award contract modifications recorded.</p>"

    # Investigation & Risk HTML
    inv_html = ""
    if not cases:
        inv_html = "<p>No investigation cases have been opened for this tender.</p>"
    else:
        inv_rows = "".join(
            f"<tr><td>{_esc(cs.case_number)}</td><td>{_esc(cs.case_title)}</td>"
            f"<td>{_esc(getattr(cs.case_status, 'value', cs.case_status))}</td><td>{_esc(cs.priority)}</td>"
            f"<td>{_esc(str(cs.assigned_to) if cs.assigned_to else 'Unassigned')}</td>"
            f"<td>{len(cs.evidence_items)} items / {len(cs.logs)} logs</td></tr>"
            for cs in cases
        )
        inv_html = (
            "<table><tr><th>Case #</th><th>Title</th><th>Status</th><th>Priority</th><th>Assigned Officer</th><th>Records</th></tr>"
            f"{inv_rows}</table>"
        )

    risk_html = "<p>No pre-bid clause/price risk analysis persisted.</p>"
    if analysis:
        clauses = analysis.restrictive_clauses or []
        clause_rows = "".join(
            f"<tr><td>{_esc(cl.get('category'))}</td><td>{_esc(cl.get('severity'))}</td>"
            f"<td>{_esc(cl.get('explanation'))}</td><td>{_esc(cl.get('evidence'))}</td></tr>"
            for cl in clauses[:12]
        )
        risk_html = (
            f"<p><strong>Overall Pre-Bid Risk Score:</strong> {analysis.risk_score if analysis.risk_score is not None else 'Insufficient data'} | "
            f"<strong>Price Deviation:</strong> {f'{analysis.price_deviation_pct:+.2f}%' if analysis.price_deviation_pct is not None else 'Unavailable'}</p>"
            f"<p>{_esc(analysis.summary)}</p>"
        )
        if clause_rows:
            risk_html += (
                "<table><tr><th>Clause Category</th><th>Severity</th><th>Explanation</th><th>Evidence</th></tr>"
                f"{clause_rows}</table>"
            )

    # Contacts HTML
    if contacts:
        contact_rows = "".join(
            f"<tr><td>{_esc(ct['type'])}</td><td>{_esc(ct['value'])}</td><td>{_esc(ct['source'])}</td></tr>"
            for ct in contacts
        )
        contacts_html = (
            "<table><tr><th>Contact Field</th><th>Extracted Detail</th><th>Source Document</th></tr>"
            f"{contact_rows}</table>"
        )
    else:
        doc_names = ", ".join(d.file_name for d in docs) or "none uploaded"
        contacts_html = (
            f"<p>No official government email, telephone, or officer address lines were present in the uploaded "
            f"procurement document(s) ({_esc(doc_names)}).</p>"
        )

    html_doc = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{ font-family: Helvetica, Arial, sans-serif; font-size: 9.5pt; color: #0F172A; line-height: 1.45; }}
  .banner {{ border-bottom: 2px solid #0D9488; padding-bottom: 8px; margin-bottom: 12px; }}
  .brand {{ font-size: 10pt; font-weight: bold; color: #0D9488; text-transform: uppercase; letter-spacing: 0.5px; }}
  h1 {{ font-size: 16pt; margin: 4px 0 4px 0; color: #0F172A; }}
  .meta {{ font-size: 8.5pt; color: #475569; }}
  h2 {{ font-size: 11.5pt; color: #0F172A; border-bottom: 1px solid #CBD5E1; padding-bottom: 3px; margin-top: 14px; margin-bottom: 6px; }}
  h3 {{ font-size: 10pt; color: #0D9488; margin-top: 10px; margin-bottom: 4px; }}
  h4 {{ font-size: 9.5pt; color: #0F172A; margin-top: 8px; margin-bottom: 4px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 4px; margin-bottom: 8px; font-size: 8.5pt; }}
  th, td {{ border: 1px solid #CBD5E1; padding: 5px 6px; text-align: left; vertical-align: top; }}
  th {{ background-color: #F1F5F9; font-weight: bold; color: #0F172A; }}
  p {{ margin: 4px 0 6px 0; }}
</style>
</head>
<body>
  <div class="banner">
    <div class="brand">TenderGuard-Generated Official Procurement Vigilance Report</div>
    <h1>{_esc(tender.title)}</h1>
    <div class="meta">
      Reference: <strong>{_esc(tender.reference_code)}</strong> |
      Department: <strong>{_esc(tender.department)}</strong> |
      Generated: {generated_at}
    </div>
  </div>

  <h2>1. Tender &amp; Government Department Information</h2>
  <table>
    <tr><th>Tender Reference Code</th><td>{_esc(tender.reference_code)}</td><th>Government Department</th><td>{_esc(tender.department)}</td></tr>
    <tr><th>Tender Title</th><td>{_esc(tender.title)}</td><th>Publication Status</th><td>{_esc(pub_status)}</td></tr>
    <tr><th>Estimated Allotted Budget</th><td>{_fmt_inr(tender.estimated_budget)} ({_esc(tender.currency)})</td><th>Submission Deadline</th><td>{_fmt_dt(tender.submission_deadline)}</td></tr>
    <tr><th>Participating Bidders Extracted</th><td>{len(extracted_bidders)}</td><th>Uploaded Documents</th><td>{len(docs)}</td></tr>
  </table>

  <h2>2. Participating Companies, Genuine List, Malpractice &amp; Winner</h2>
  {winner_html}
  <h3>2.1 Verified Genuine Companies ({len(genuine_list)})</h3>
  <table>
    <tr><th>Rank</th><th>Company Name</th><th>Owner</th><th>Exp</th><th>CIN / Reg</th><th>IP Address</th><th>Final Bid</th></tr>
    {genuine_rows}
  </table>
  <h3>2.2 Companies Flagged / Caught in Malpractice &amp; Pre-Bid Exclusions ({len(suspicious_list) + len(filtered_fake)})</h3>
  <table>
    <tr><th>Company Name</th><th>Bid / Event Date</th><th>IP Address</th><th>Final Bid</th><th>Validated Proof &amp; Grounds</th></tr>
    {malpractice_rows}
  </table>

  <h2>3. Current Contract Holder, Budget, Duration &amp; Deadlines &amp; 4. Modifications / Escalation</h2>
  {contracts_html}

  <h2>5. Investigation Details &amp; Consolidated Risk Assessment</h2>
  <h3>5.1 Investigation Cases</h3>
  {inv_html}
  <h3>5.2 Consolidated Risk Assessment</h3>
  {risk_html}

  <h2>6. Official Government Contact Details (Extracted from Documents)</h2>
  {contacts_html}
</body>
</html>"""

    # Render HTML into paginated A4 PDF (595 x 842 pt) using pymupdf.Story + DocumentWriter
    import io

    a4_rect = pymupdf.paper_rect("a4")
    margin = 40
    content_rect = pymupdf.Rect(margin, margin, a4_rect.width - margin, a4_rect.height - 46)

    buf = io.BytesIO()
    story = pymupdf.Story(html=html_doc)
    dw = pymupdf.DocumentWriter(buf)
    more = True
    while more:
        dev = dw.begin_page(a4_rect)
        more, _ = story.place(content_rect)
        story.draw(dev, pymupdf.Identity)
        dw.end_page()
    dw.close()
    doc = pymupdf.open("pdf", buf.getvalue())

    total_pages = len(doc)
    for idx, page in enumerate(doc, start=1):
        footer_y = a4_rect.height - 24
        page.draw_line(
            pymupdf.Point(margin, footer_y - 10),
            pymupdf.Point(a4_rect.width - margin, footer_y - 10),
            color=(0.8, 0.84, 0.88),
            width=0.6,
        )
        page.insert_text(
            pymupdf.Point(margin, footer_y),
            f"TenderGuard-Generated Report | Ref: {tender.reference_code} | Official Procurement Vigilance",
            fontsize=8,
            color=(0.35, 0.42, 0.50),
        )
        page.insert_text(
            pymupdf.Point(a4_rect.width - margin - 62, footer_y),
            f"Page {idx} of {total_pages}",
            fontsize=8,
            color=(0.35, 0.42, 0.50),
        )

    pdf_bytes = doc.tobytes()
    doc.close()
    filename = f"{tender.reference_code}-tenderguard-report.pdf"
    return pdf_bytes, filename
