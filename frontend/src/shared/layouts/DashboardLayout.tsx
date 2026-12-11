// Owner: Shared | Module: Frontend Layouts
import React, { useEffect, useRef, useState } from "react";
import { Menu } from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Button } from "../components/ui/button";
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
  { label: "Pre-publish spec audit", path: "/tenders" },
  { label: "Pre-award cartel hold", path: "/bidders" },
  { label: "Cross-department investigation", path: "/cases" },
  { label: "Post-award overrun lock", path: "/contracts" },
];

const WorkflowContextStrip: React.FC<{ pathname: string; role?: string }> = ({ pathname, role }) => {
  const currentGate = WORKFLOW_GATES.findIndex(({ path }) => pathname.startsWith(path));

  return (
    <section aria-label="Workflow context" className="mb-8 border-y border-line bg-panel px-4 py-4 sm:px-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <div>
          <h2 className="font-serif text-lg font-medium text-ink">Preventive vigilance lifecycle</h2>
          <p className="text-sm text-slate">Follow the active procurement from draft audit through post-award monitoring.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label htmlFor="workflow-role" className="text-slate">Signed-in role</label>
          <select
            id="workflow-role"
            disabled
            value={role ?? "unavailable"}
            aria-describedby="workflow-role-help"
            className="min-h-[44px] max-w-full border border-line bg-paper px-3 text-ink disabled:opacity-100"
          >
            <option value={role ?? "unavailable"}>{role ?? "Not available from the API yet"}</option>
          </select>
          <span id="workflow-role-help" className="text-xs text-slate">Role switching and decision permissions are not exposed by the API.</span>
        </div>
      </div>

      <nav aria-label="Lifecycle gates" className="pt-3">
        <ol className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
          {WORKFLOW_GATES.map((gate, index) => {
            const isCurrent = currentGate === index;
            return (
              <li key={gate.path}>
                <NavLink
                  to={gate.path}
                  aria-current={isCurrent ? "step" : undefined}
                  className={`flex min-h-[44px] items-center gap-2 border px-3 py-2 text-sm tg-focus-ring ${
                    isCurrent ? "border-ink bg-paper text-ink" : "border-line text-slate hover:bg-paper"
                  }`}
                >
                  <span className="tabular-nums">{index + 1}.</span>
                  <span>{gate.label}</span>
                </NavLink>
              </li>
            );
          })}
        </ol>
      </nav>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <p className="text-sm text-slate">Portal event ingestion and webhook replay are not available from the API yet.</p>
        <Button variant="secondary" disabled aria-label="Portal event ingestion not available from the API yet">
          Ingest tender event
        </Button>
      </div>
    </section>
  );
};

export const DashboardLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [fontWarning, setFontWarning] = useState<string | null>(null);
  const navListRef = useRef<HTMLDivElement | null>(null);
  const itemRefs = useRef<Record<string, HTMLAnchorElement | null>>({});
  const [indicatorPos, setIndicatorPos] = useState<{ y: number; visible: boolean }>({
    y: 0,
    visible: false,
  });

  // Verify Spectral & Atkinson Hyperlegible loaded cleanly; never fall back silently
  useEffect(() => {
    if (typeof document === "undefined" || !("fonts" in document)) return;
    document.fonts.ready.then(() => {
      const hasSpectral = document.fonts.check('500 16px "Spectral"');
      const hasAtkinson = document.fonts.check('400 16px "Atkinson Hyperlegible"');
      if (!hasSpectral || !hasAtkinson) {
        const missing = [
          !hasSpectral ? "Spectral" : null,
          !hasAtkinson ? "Atkinson Hyperlegible" : null,
        ]
          .filter(Boolean)
          .join(", ");
        setFontWarning(`Font fallback active (${missing} unavailable in current environment).`);
      }
    });
  }, []);

  // Measure active link position for 200ms GPU-only transform underline
  useEffect(() => {
    const activeItem =
      NAV_ITEMS.find((item) =>
        item.path === "/" ? location.pathname === "/" : location.pathname.startsWith(item.path)
      ) ?? NAV_ITEMS[0];
    const el = itemRefs.current[activeItem.path];
    const container = navListRef.current;
    if (el && container) {
      const offsetTop = el.offsetTop + el.offsetHeight - 2;
      setIndicatorPos({ y: offsetTop, visible: true });
    }
  }, [location.pathname]);

  const renderNavLinks = (onSelect?: () => void, trackRefs = false) => (
    <div ref={trackRefs ? navListRef : undefined} className="relative space-y-1">
      {trackRefs && indicatorPos.visible && (
        <span
          aria-hidden="true"
          style={{
            transform: `translateY(${indicatorPos.y}px)`,
          }}
          className="pointer-events-none absolute left-3 right-3 top-0 h-[2px] bg-ink transition-transform duration-[200ms] ease-[cubic-bezier(0.2,0.8,0.2,1)]"
        />
      )}
      {NAV_ITEMS.map((item) => (
        <NavLink
          key={item.path}
          to={item.path}
          end={item.path === "/"}
          ref={
            trackRefs
              ? (node) => {
                  itemRefs.current[item.path] = node;
                }
              : undefined
          }
          onClick={onSelect}
          className={({ isActive }) =>
            `block px-3 py-2.5 transition-colors duration-[120ms] tg-focus-ring ${
              isActive
                ? "bg-panel text-ink"
                : "text-slate hover:bg-panel/60 hover:text-ink"
            }`
          }
        >
          <div className="text-sm font-medium">{item.label}</div>
          <div className="text-xs text-slate">{item.description}</div>
        </NavLink>
      ))}
    </div>
  );

  return (
    <TooltipProvider>
      <div className="min-h-screen bg-paper text-ink min-[821px]:flex">
        {/* Mobile top bar (820px and below) */}
        <header className="flex items-center justify-between border-b-2 border-ink bg-paper px-4 py-3 min-[821px]:hidden">
          <div>
            <div className="font-serif text-lg font-medium text-ink">TenderGuard</div>
            <div className="text-xs text-slate">Procurement integrity</div>
          </div>

          <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
            <Tooltip>
              <TooltipTrigger asChild>
                <SheetTrigger asChild>
                  <Button variant="secondary" size="icon" aria-label="Open navigation menu">
                    <Menu className="h-5 w-5" />
                  </Button>
                </SheetTrigger>
              </TooltipTrigger>
              <TooltipContent>Open navigation</TooltipContent>
            </Tooltip>

            <SheetContent side="top" aria-label="Navigation menu">
              <SheetTitle className="font-serif text-xl font-medium text-ink">
                TenderGuard navigation
              </SheetTitle>
              <SheetDescription className="mb-4 text-xs text-slate">
                Select a vigilance workspace
              </SheetDescription>
              {renderNavLinks(() => setMobileOpen(false), false)}
            </SheetContent>
          </Sheet>
        </header>

        {/* Desktop 260px sidebar */}
        <aside className="hidden min-[821px]:flex min-[821px]:w-[260px] min-[821px]:shrink-0 min-[821px]:flex-col border-r border-line bg-paper">
          <div className="border-b-2 border-ink px-5 py-6">
            <div className="font-serif text-xl font-medium text-ink">TenderGuard</div>
            <div className="mt-0.5 text-xs text-slate">Public procurement vigilance</div>
          </div>

          <nav aria-label="Primary navigation" className="flex-1 px-2 py-4">
            {renderNavLinks(undefined, true)}
          </nav>

          <div className="border-t border-line px-5 py-4 text-xs text-slate space-y-2">
            {fontWarning && (
              <p role="status" className="text-review">
                {fontWarning}
              </p>
            )}
            {user ? (
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-ink">{user.full_name}</span>
                <button
                  type="button"
                  onClick={logout}
                  className="text-alert hover:underline tg-focus-ring"
                >
                  Sign out
                </button>
              </div>
            ) : (
              <span>Vigilance analyst workspace</span>
            )}
          </div>
        </aside>

        {/* Main content canvas: max-width 1120px, 40px desktop padding */}
        <main className="flex-1 min-w-0">
          <div
            key={location.pathname}
            className="tg-page-enter mx-auto max-w-[1120px] px-4 py-6 min-[821px]:p-[40px]"
          >
            <WorkflowContextStrip pathname={location.pathname} role={user?.role} />
            <Outlet />
          </div>
        </main>
      </div>
    </TooltipProvider>
  );
};
