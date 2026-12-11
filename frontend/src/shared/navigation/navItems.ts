// Owner: Shared | Module: Frontend Navigation

export interface NavItem {
  label: string;
  path: string;
  description: string;
}

export const NAV_ITEMS: NavItem[] = [
  {
    label: "Overview",
    path: "/",
    description: "Attention queue today",
  },
  {
    label: "Tender review",
    path: "/tenders",
    description: "Clauses and narrow specs",
  },
  {
    label: "Bidder network",
    path: "/bidders",
    description: "Pairings and rotation",
  },
  {
    label: "Cases",
    path: "/cases",
    description: "Evidence and case log",
  },
  {
    label: "Contracts",
    path: "/contracts",
    description: "Post-award amendments",
  },
  {
    label: "Reports",
    path: "/reports",
    description: "Dossiers and exports",
  },
];
