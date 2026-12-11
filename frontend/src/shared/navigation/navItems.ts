// Owner: Shared | Module: Frontend Navigation
import {
  BarChart3,
  FileCheck2,
  FileSearch,
  FolderKanban,
  LayoutDashboard,
  Network,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  path: string;
  description: string;
  icon: LucideIcon;
}

export const NAV_ITEMS: NavItem[] = [
  {
    label: "Overview",
    path: "/",
    description: "Work queue & KPIs",
    icon: LayoutDashboard,
  },
  {
    label: "Tender review",
    path: "/tenders",
    description: "Clauses & publication gate",
    icon: FileSearch,
  },
  {
    label: "Bidder network",
    path: "/bidders",
    description: "Pairings & rotation",
    icon: Network,
  },
  {
    label: "Cases",
    path: "/cases",
    description: "Evidence & case log",
    icon: FolderKanban,
  },
  {
    label: "Contracts",
    path: "/contracts",
    description: "Post-award oversight",
    icon: FileCheck2,
  },
  {
    label: "Reports",
    path: "/reports",
    description: "Audit trail & exports",
    icon: BarChart3,
  },
];
