// Owner: Shared | Module: Frontend Shared Types

export enum TenderPublicationStatus {
  DRAFT = "draft",
  UNDER_REVIEW = "under_review",
  PUBLISHED = "published",
  BIDDING_CLOSED = "bidding_closed",
  AWARDED = "awarded",
  CANCELLED = "cancelled",
}

export enum BidStatus {
  SUBMITTED = "submitted",
  UNDER_EVALUATION = "under_evaluation",
  QUALIFIED = "qualified",
  REJECTED = "rejected",
  WITHDRAWN = "withdrawn",
  AWARDED = "awarded",
}

export enum AlertStatus {
  NEW = "new",
  UNDER_REVIEW = "under_review",
  ESCALATED = "escalated",
  DISMISSED = "dismissed",
  RESOLVED = "resolved",
}

export enum InvestigationStatus {
  OPEN = "open",
  ASSIGNED = "assigned",
  INVESTIGATING = "investigating",
  PENDING_INFORMATION = "pending_information",
  CLOSED = "closed",
  DISMISSED = "dismissed",
}

export enum ContractStatus {
  ACTIVE = "active",
  COMPLETED = "completed",
  TERMINATED = "terminated",
  SUSPENDED = "suspended",
}

export enum VerificationStatus {
  UNVERIFIED = "unverified",
  UNDER_REVIEW = "under_review",
  VERIFIED = "verified",
  REJECTED = "rejected",
}
