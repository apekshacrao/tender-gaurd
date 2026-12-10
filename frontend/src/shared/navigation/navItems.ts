// Owner: Shared | Module: Frontend Navigation

export interface NavItem {
  label: string;
  path: string;
  owner: string;
  description: string;
}

export const NAV_ITEMS: NavItem[] = [
  {
    label: "Tenders",
    path: "/tenders",
    owner: "Chinmay",
    description: "Tender ingestion & clause risk",
  },
  {
    label: "Bidders & Cartels",
    path: "/bidders",
    owner: "Vishal",
    description: "Company graphs & bid collusion",
  },
  {
    label: "Investigations",
    path: "/investigations",
    owner: "Sushanth",
    description: "Cases, evidence vault & audit logs",
  },
  {
    label: "Contracts & Health",
    path: "/contracts",
    owner: "Apeksha",
    description: "Change orders & KPI health",
  },
];
