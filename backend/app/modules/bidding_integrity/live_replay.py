# Owner: Shared | Module: Bidding Integrity
"""Replay bidding rounds in sequence and score each company's suspicion along the way.

Signals (rule-based, explainable):
  - bid_too_close:   consecutive bids by the same company within 0.1% of the leader (token/cover bids)
  - leader_rotation: the lead alternates between a small set of companies in a fixed order (bid rotation)
  - near_ceiling:    bid within 0.5% of the previous leader but not below it (cover bidding)
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Bid:
    company: str
    round_number: int
    sequence_order: int
    amount: float


@dataclass
class Signal:
    company: str
    kind: str
    sequence_order: int
    detail: str


@dataclass
class CompanyTrack:
    company: str
    score: float = 100.0
    history: list[float] = field(default_factory=list)  # score after each bid
    signals: list[Signal] = field(default_factory=list)

    @property
    def lower_bound(self) -> float:
        return self.score


LOWER_BOUND = 60.0
PENALTY = {"bid_too_close": 8.0, "leader_rotation": 12.0, "near_ceiling": 6.0}


def replay(bids: list[Bid], lower_bound: float = LOWER_BOUND) -> dict:
    ordered = sorted(bids, key=lambda b: b.sequence_order)
    tracks: dict[str, CompanyTrack] = {}
    leader: str | None = None
    leader_amount: float | None = None
    lead_history: list[str] = []

    for b in ordered:
        track = tracks.setdefault(b.company, CompanyTrack(b.company))
        if leader_amount is not None and leader_amount > 0:
            gap = abs(b.amount - leader_amount) / leader_amount
            if b.company != leader and gap < 0.001:
                _penalise(track, "bid_too_close", b, f"bid {b.amount:,.0f} within 0.1% of leader {leader_amount:,.0f}")
            elif b.company != leader and b.amount >= leader_amount and gap < 0.005:
                _penalise(track, "near_ceiling", b, f"bid {b.amount:,.0f} covers leader at {leader_amount:,.0f} by under 0.5%")

        if leader_amount is None or b.amount < leader_amount:
            if leader is not None and leader != b.company:
                lead_history.append(b.company)
            leader, leader_amount = b.company, b.amount
        track.history.append(track.score)

    # Rotation: the lead cycles between a small set (A,B,A,B...) across at least 4 lead changes.
    recent = lead_history[-8:]
    if len(recent) >= 4 and len(set(recent)) == 2 and all(recent[i] != recent[i + 1] for i in range(len(recent) - 1)):
        for name in set(recent):
            t = tracks[name]
            last = next(b for b in reversed(ordered) if b.company == name)
            _penalise(t, "leader_rotation", last, f"lead alternates between {' and '.join(sorted(set(recent)))} over {len(recent)} lead changes")

    return {
        "final_leader": leader,
        "final_amount": leader_amount,
        "lower_bound": lower_bound,
        "companies": {
            name: {
                "score": round(t.score, 2),
                "below_bound": t.score < lower_bound,
                "signals": [s.__dict__ for s in t.signals],
            }
            for name, t in tracks.items()
        },
    }


def _penalise(track: CompanyTrack, kind: str, bid: Bid, detail: str) -> None:
    track.score = max(0.0, track.score - PENALTY[kind])
    track.signals.append(Signal(track.company, kind, bid.sequence_order, detail))
