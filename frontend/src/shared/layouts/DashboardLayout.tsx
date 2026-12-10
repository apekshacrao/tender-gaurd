// Owner: Shared | Module: Frontend Layouts
import React from "react";
import { NavLink, Outlet } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { NAV_ITEMS } from "../navigation/navItems";
import { useAuth } from "../auth/AuthContext";

export const DashboardLayout: React.FC = () => {
  const { user, logout } = useAuth();

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="w-64 shrink-0 border-r border-slate-800 bg-slate-900/70 flex flex-col">
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-4">
          <ShieldAlert className="h-6 w-6 text-emerald-400" />
          <div>
            <div className="text-base font-bold tracking-tight text-white">TenderGuard</div>
            <div className="text-[11px] text-slate-400">Procurement Integrity</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              className={({ isActive }) =>
                `block rounded-lg px-3 py-2.5 transition-colors ${
                  isActive
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                }`
              }
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium">{item.label}</span>
                <span className="text-[10px] uppercase tracking-wider text-slate-500">
                  {item.owner}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">{item.description}</p>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800 p-4 text-xs text-slate-400">
          {user ? (
            <div className="flex items-center justify-between">
              <span className="truncate">{user.full_name}</span>
              <button
                onClick={logout}
                className="text-rose-400 hover:text-rose-300 font-medium"
                type="button"
              >
                Logout
              </button>
            </div>
          ) : (
            <span>Public Analyst Workspace</span>
          )}
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto p-6 lg:p-8">
        <Outlet />
      </main>
    </div>
  );
};
