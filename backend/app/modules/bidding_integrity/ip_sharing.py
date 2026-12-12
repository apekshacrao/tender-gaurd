# Owner: Shared | Module: Bidding Integrity
"""Detect bidders that submit from the same IP address (shared-IP collusion signal)."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field


@dataclass
class SharedIPGroup:
    ip: str
    companies: list[str]
    severity: str
    reason: str


@dataclass
class IPSharingReport:
    groups: list[SharedIPGroup] = field(default_factory=list)
    invalid_entries: list[str] = field(default_factory=list)

    @property
    def companies_involved(self) -> set[str]:
        return {c for g in self.groups for c in g.companies}


def _normalise_ip(raw: str) -> str | None:
    try:
        return str(ipaddress.ip_address(raw.strip()))
    except ValueError:
        return None


def detect_shared_ips(bidder_ips: dict[str, list[str]]) -> IPSharingReport:
    """bidder_ips maps company name -> list of IPs seen on that company's bid submissions."""
    by_ip: dict[str, set[str]] = {}
    report = IPSharingReport()
    for company, ips in bidder_ips.items():
        for raw in ips:
            ip = _normalise_ip(raw)
            if ip is None:
                report.invalid_entries.append(f"{company}: {raw}")
                continue
            by_ip.setdefault(ip, set()).add(company)
    for ip, companies in sorted(by_ip.items()):
        if len(companies) > 1:
            names = sorted(companies)
            severity = "high" if len(names) >= 3 else "medium"
            report.groups.append(
                SharedIPGroup(
                    ip=ip,
                    companies=names,
                    severity=severity,
                    reason=(
                        f"{len(names)} bidders ({', '.join(names)}) submitted from the same IP {ip}. "
                        "Independent firms rarely share a submission address."
                    ),
                )
            )
    return report
