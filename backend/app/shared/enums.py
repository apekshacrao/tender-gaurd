# Owner: Shared | Module: Shared
from enum import Enum


class TenderPublicationStatus(str, Enum):
    """Lifecycle states of a public procurement tender."""

    DRAFT = "draft"
    ANALYSIS_PENDING = "analysis_pending"
    UNDER_REVIEW = "under_review"
    REVISION_REQUESTED = "revision_requested"
    RESUBMITTED = "resubmitted"
    ESCALATED = "escalated"
    APPROVED_FOR_PUBLICATION = "approved_for_publication"
    PUBLISHED = "published"
    BIDDING_CLOSED = "bidding_closed"
    AWARDED = "awarded"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class BidStatus(str, Enum):
    """Evaluation states of a submitted vendor bid."""

    SUBMITTED = "submitted"
    UNDER_EVALUATION = "under_evaluation"
    QUALIFIED = "qualified"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    AWARDED = "awarded"


class AlertStatus(str, Enum):
    """Triage workflow states of a bidder or cartel alert."""

    NEW = "new"
    UNDER_REVIEW = "under_review"
    ESCALATED = "escalated"
    DISMISSED = "dismissed"
    RESOLVED = "resolved"


class InvestigationStatus(str, Enum):
    """Workflow states of an investigation case."""

    OPEN = "open"
    ASSIGNED = "assigned"
    INVESTIGATING = "investigating"
    PENDING_INFORMATION = "pending_information"
    ESCALATED = "escalated"
    CLOSED = "closed"
    DISMISSED = "dismissed"


class ContractStatus(str, Enum):
    """Execution states of an awarded contract."""

    ACTIVE = "active"
    COMPLETED = "completed"
    TERMINATED = "terminated"
    SUSPENDED = "suspended"


class VerificationStatus(str, Enum):
    """KYB/registration verification states of a bidder company."""

    UNVERIFIED = "unverified"
    UNDER_REVIEW = "under_review"
    VERIFIED = "verified"
    REJECTED = "rejected"
