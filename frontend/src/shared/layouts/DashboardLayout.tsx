// Owner: Shared | Module: Frontend Layouts
import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  Command,
  FileUp,
  FolderPlus,
  Menu,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  ShieldCheck,
} from "lucide-react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Button } from "../components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../components/ui/dialog";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
  SheetTrigger,
} from "../components/ui/sheet";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "../components/ui/tooltip";
import { NAV_ITEMS } from "../navigation/navItems";

const WORKFLOW_GATES = [
  { label: "Tender", fullLabel: "1. Tender intelligence", path: "/tenders" },
  { label: "Bidder", fullLabel: "2. Bidder intelligence", path: "/bidders" },
  { label: "Cases", fullLabel: "3. Investigation", path: "/cases" },
  { label: "Contracts", fullLabel: "4. Contracts", path: "/contracts" },
];

export const DashboardLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandQuery, setCommandQuery] = useState("");
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem("tg_sidebar_collapsed") === "1";
    } catch {
      return false;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem("tg_sidebar_collapsed", collapsed ? "1" : "0");
    } catch {
      // ignore storage errors
    }
  }, [collapsed]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const commandActions = useMemo(
    () => [
      {
        id: "upload-tender",
        label: "Upload tender PDF / CSV for clause screening",
        group: "Quick Actions",
        path: "/tenders?upload=1",
        icon: FileUp,
      },
      {
        id: "new-case",
        label: "Create new investigation case",
        group: "Quick Actions",
        path: "/cases?create=1",
        icon: FolderPlus,
      },
      {
        id: "bidder-network",
        label: "Inspect bidder collusion network",
        group: "Quick Actions",
        path: "/bidders",
        icon: Network,
      },
      ...NAV_ITEMS.map((item) => ({
        id: `nav-${item.path}`,
        label: `${item.label} — ${item.description}`,
        group: "Workspaces",
        path: item.path,
        icon: item.icon,
      })),
    ],
    []
  );

  const filteredCommands = useMemo(() => {
    const q = commandQuery.trim().toLowerCase();
    if (!q) return commandActions;
    return commandActions.filter(
      (cmd) => cmd.label.toLowerCase().includes(q) || cmd.group.toLowerCase().includes(q)
    );
  }, [commandActions, commandQuery]);

  const activeNav =
    NAV_ITEMS.find((item) =>
      item.path === "/" ? location.pathname === "/" : location.pathname.startsWith(item.path)
    ) ?? NAV_ITEMS[0];

  const currentGate = WORKFLOW_GATES.findIndex(({ path }) => location.pathname.startsWith(path));

  const renderNavLinks = (onSelect?: () => void, isCollapsed = false) => (
    <div className="space-y-1.5">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const link = (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === "/"}
            onClick={onSelect}
            className={({ isActive }) =>
              `group flex items-center gap-3 rounded-[6px] px-3 py-2.5 transition-all duration-150 tg-focus-ring ${
                isCollapsed ? "justify-center px-2" : ""
              } ${
                isActive
                  ? "bg-teal text-[#FFFFFF] shadow-sm"
                  : "text-slate hover:bg-[#FFFFFF] hover:text-ink hover:shadow-sm"
              }`
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive ? "text-[#FFFFFF]" : "text-slate group-hover:text-teal"
                  }`}
                  aria-hidden="true"
                />
                {!isCollapsed && (
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium">{item.label}</div>
                    <div
                      className={`truncate text-[11px] ${
                        isActive ? "text-[#FFFFFF]/85" : "text-slate"
                      }`}
                    >
                      {item.description}
                    </div>
                  </div>
                )}
              </>
            )}
          </NavLink>
        );

        if (isCollapsed) {
          return (
            <Tooltip key={item.path}>
              <TooltipTrigger asChild>{link}</TooltipTrigger>
              <TooltipContent side="right">
                <div className="font-medium">{item.label}</div>
                <div className="text-[11px] text-slate">{item.description}</div>
              </TooltipContent>
            </Tooltip>
          );
        }

        return link;
      })}
    </div>
  );

  return (
    <TooltipProvider delayDuration={150}>
      <div className="min-h-screen text-ink min-[821px]:flex">
        {/* Mobile top bar */}
        <header className="flex items-center justify-between border-b border-line bg-[#FFFFFF] px-4 py-3 min-[821px]:hidden">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-5 w-5 text-teal" aria-hidden="true" />
            <div>
              <div className="font-serif text-lg font-medium text-ink leading-tight">TenderGuard</div>
              <div className="text-[11px] text-slate">Procurement governance</div>
            </div>
          </div>

          <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
            <SheetTrigger asChild>
              <Button variant="secondary" size="icon" aria-label="Open navigation menu">
                <Menu className="h-5 w-5" />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" aria-label="Navigation menu">
              <SheetTitle className="font-serif text-xl font-medium text-ink">
                TenderGuard
              </SheetTitle>
              <SheetDescription className="mb-4 text-xs text-slate">
                Select a governance workspace
              </SheetDescription>
              {renderNavLinks(() => setMobileOpen(false), false)}
            </SheetContent>
          </Sheet>
        </header>

        {/* Collapsible Desktop Sidebar */}
        <aside
          className={`hidden min-[821px]:flex min-[821px]:shrink-0 min-[821px]:flex-col border-r border-line/85 bg-[#FFFFFF]/90 backdrop-blur-md shadow-[1px_0_12px_rgba(20,32,43,0.03)] transition-[width] duration-200 ease-out ${
            collapsed ? "min-[821px]:w-[76px]" : "min-[821px]:w-[260px]"
          }`}
        >
          <div
            className={`flex items-center border-b border-line bg-gradient-to-b from-[#EBF7F6] to-[#FFFFFF] px-4 py-4 ${
              collapsed ? "justify-center" : "justify-between"
            }`}
          >
            {!collapsed && (
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] bg-teal text-[#FFFFFF] shadow-sm">
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <div className="truncate font-serif text-lg font-medium text-ink leading-tight">
                    TenderGuard
                  </div>
                  <div className="truncate text-[11px] text-slate">Procurement integrity</div>
                </div>
              </div>
            )}
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  type="button"
                  onClick={() => setCollapsed((c) => !c)}
                  aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                  className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-[6px] border border-line bg-[#FFFFFF] text-slate shadow-sm transition-all duration-150 hover:border-ink hover:text-ink active:scale-95 tg-focus-ring"
                >
                  {collapsed ? (
                    <PanelLeftOpen className="h-4 w-4" />
                  ) : (
                    <PanelLeftClose className="h-4 w-4" />
                  )}
                </button>
              </TooltipTrigger>
              <TooltipContent side="right">
                {collapsed ? "Expand sidebar" : "Collapse sidebar"}
              </TooltipContent>
            </Tooltip>
          </div>

          <nav aria-label="Primary navigation" className="flex-1 px-3 py-4">
            {renderNavLinks(undefined, collapsed)}
          </nav>

          <div className="border-t border-line px-3 py-3 text-xs text-slate space-y-2">
            {user ? (
              <div className={`flex items-center ${collapsed ? "justify-center" : "justify-between gap-2"}`}>
                {!collapsed && (
                  <div className="min-w-0">
                    <div className="truncate font-medium text-ink">{user.full_name}</div>
                    <div className="truncate text-[11px] text-slate">{user.role.replace(/_/g, " ")}</div>
                  </div>
                )}
                <button
                  type="button"
                  onClick={logout}
                  className="cursor-pointer font-medium text-alert hover:underline tg-focus-ring shrink-0"
                >
                  {collapsed ? "Exit" : "Sign out"}
                </button>
              </div>
            ) : !collapsed ? (
              <div className="flex items-center justify-between gap-2 px-1">
                <span>Governance workspace</span>
                <NavLink to="/login" className="font-medium text-teal hover:underline tg-focus-ring">
                  Sign in
                </NavLink>
              </div>
            ) : (
              <div className="flex justify-center">
                <NavLink
                  to="/login"
                  title="Sign in"
                  className="text-[11px] font-medium text-teal hover:underline"
                >
                  Sign in
                </NavLink>
              </div>
            )}
          </div>
        </aside>

        {/* Main area with sticky institutional navbar */}
        <div className="flex flex-1 min-w-0 flex-col">
          <header className="sticky top-0 z-30 border-b border-line/85 bg-[#FFFFFF]/88 backdrop-blur-md shadow-[0_1px_3px_rgba(20,32,43,0.04)] px-4 py-3 min-[821px]:px-8">
            <div className="mx-auto flex max-w-[1160px] flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="font-serif text-lg font-medium text-ink">{activeNav.label}</span>
                <span className="hidden sm:inline-flex items-center gap-2 rounded-full border border-teal/30 bg-[#EBF5F5] px-2.5 py-0.5 text-[11px] font-medium text-teal">
                  <span className="tg-live-dot" aria-hidden="true" />
                  Live engine
                </span>
                <button
                  type="button"
                  onClick={() => setCommandOpen(true)}
                  className="hidden md:inline-flex items-center gap-2 rounded-[6px] border border-line bg-panel/70 px-3 py-1.5 text-xs text-slate transition-all duration-150 hover:border-teal hover:bg-[#FFFFFF] hover:text-ink hover:shadow-sm cursor-pointer tg-focus-ring"
                >
                  <Search className="h-3.5 w-3.5 text-slate" aria-hidden="true" />
                  <span>Quick jump or action...</span>
                  <kbd className="inline-flex items-center gap-0.5 rounded border border-line bg-[#FFFFFF] px-1.5 py-0.5 font-mono text-[10px] text-slate">
                    <Command className="h-2.5 w-2.5" />K
                  </kbd>
                </button>
              </div>

              {/* Refined 4-stage lifecycle pill bar */}
              <nav aria-label="Preventive vigilance lifecycle">
                <ol className="flex flex-wrap items-center gap-1 rounded-[6px] border border-line bg-panel p-1">
                  {WORKFLOW_GATES.map((gate, index) => {
                    const isCurrent = currentGate === index;
                    return (
                      <li key={gate.path}>
                        <NavLink
                          to={gate.path}
                          title={gate.fullLabel}
                          aria-current={isCurrent ? "step" : undefined}
                          className={`inline-flex items-center gap-1.5 rounded-[4px] px-3 py-1.5 text-xs font-medium transition-all duration-150 tg-focus-ring ${
                            isCurrent
                              ? "bg-teal text-[#FFFFFF] shadow-sm"
                              : "text-slate hover:bg-[#FFFFFF] hover:text-ink"
                          }`}
                        >
                          <span className="tabular-nums opacity-75">{index + 1}.</span>
                          <span>{gate.label}</span>
                        </NavLink>
                      </li>
                    );
                  })}
                </ol>
              </nav>
            </div>
          </header>

          <main className="flex-1 min-w-0">
            <div
              key={location.pathname}
              className="tg-page-enter mx-auto max-w-[1160px] px-4 py-6 min-[821px]:px-8 min-[821px]:py-8"
            >
              <Outlet />
            </div>
          </main>
        </div>
      </div>

      {/* Global Command Palette (Ctrl+K / Cmd+K) */}
      <Dialog
        open={commandOpen}
        onOpenChange={(open) => {
          setCommandOpen(open);
          if (!open) setCommandQuery("");
        }}
      >
        <DialogContent className="p-0 overflow-hidden max-w-lg">
          <DialogHeader className="sr-only">
            <DialogTitle>Command palette</DialogTitle>
            <DialogDescription>Jump to any intelligence module or launch a workflow action.</DialogDescription>
          </DialogHeader>
          <div className="flex items-center gap-2.5 border-b border-line px-4 py-3 bg-panel/50">
            <Search className="h-4 w-4 text-teal shrink-0" aria-hidden="true" />
            <input
              autoFocus
              value={commandQuery}
              onChange={(e) => setCommandQuery(e.target.value)}
              placeholder="Type a module name or action (e.g. Upload tender, Bidder, Cases)..."
              className="w-full bg-transparent text-sm text-ink placeholder:text-slate focus:outline-none"
            />
            <kbd className="rounded border border-line bg-[#FFFFFF] px-1.5 py-0.5 font-mono text-[10px] text-slate">
              ESC
            </kbd>
          </div>
          <div className="max-h-80 overflow-y-auto p-2 space-y-1">
            {filteredCommands.length === 0 ? (
              <p className="px-3 py-6 text-center text-sm text-slate">
                No matching workspaces or actions found.
              </p>
            ) : (
              filteredCommands.map((cmd) => {
                const Icon = cmd.icon;
                return (
                  <button
                    key={cmd.id}
                    type="button"
                    onClick={() => {
                      setCommandOpen(false);
                      setCommandQuery("");
                      navigate(cmd.path);
                    }}
                    className="group flex w-full items-center justify-between gap-3 rounded-[6px] px-3 py-2.5 text-left text-sm text-ink transition-colors hover:bg-panel cursor-pointer tg-focus-ring"
                  >
                    <span className="flex items-center gap-3 min-w-0">
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] border border-line bg-[#FFFFFF] text-slate group-hover:border-teal/50 group-hover:text-teal">
                        <Icon className="h-4 w-4" aria-hidden="true" />
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate font-medium text-ink">{cmd.label}</span>
                        <span className="block text-[11px] text-slate">{cmd.group}</span>
                      </span>
                    </span>
                    <ArrowRight className="h-4 w-4 text-slate/50 transition-transform group-hover:translate-x-0.5 group-hover:text-teal shrink-0" />
                  </button>
                );
              })
            )}
          </div>
        </DialogContent>
      </Dialog>
    </TooltipProvider>
  );
};
