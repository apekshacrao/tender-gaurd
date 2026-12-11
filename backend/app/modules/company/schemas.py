# Owner: Vishal | Module: Company Registry API
"""Pydantic schemas for Stage 3 MCA registered company profiles."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class CompanySummary(BaseModel):
    """Lightweight registered company listing item (Stage 3 company_profiles)."""

    company_id: str  # Normalized CIN
    company_name: Optional[str] = None
    company_name_clean: Optional[str] = None
    company_status: Optional[str] = None
    registered_state: Optional[str] = None
    date_of_registration: Optional[str] = None
    authorized_capital: Optional[float] = None
    paidup_capital: Optional[float] = None
    data_source: str = "stage3_parquet:company_profiles"


class CompanyProfile(CompanySummary):
    """Detailed registered company profile (omits personal email PII and never fabricates directors)."""

    company_name_match_key: Optional[str] = None
    registered_office_address: Optional[str] = None
    directors_available: bool = False
    data_quality_note: str = (
        "Sourced from MCA registered_companies.csv via Stage 3 cleaning. Director names are not present "
        "in this dataset; email addresses are omitted from public profile responses."
    )
