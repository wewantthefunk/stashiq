import { Link, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../context/AuthContext";

const baseNav = [
  { to: "/", label: "Home" },
  { to: "/scan", label: "Scan" },
  { to: "/stock", label: "Stock" },
  { to: "/coaches", label: "Coaches" },
  { to: "/report", label: "Report" },
  { to: "/account", label: "Account" },
];

export function AppShell() {
  const { logout, isAdmin, user, loading } = useAuth();
  const location = useLocation();

  const nav = isAdmin
    ? [...baseNav, { to: "/admin", label: "Admin" }]
    : baseNav;
  const wide = location.pathname === "/stock";

  return (
    <div className={`mx-auto flex min-h-dvh w-full flex-col px-4 pb-8 pt-4 ${wide ? "max-w-7xl" : "max-w-lg"}`}>
      <header className="mb-6 flex items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-amber-400">
            Amazing Athletes
          </p>
          <h1 className="text-2xl font-bold text-white">StashIQ</h1>
          {!loading && user && (
            <p className="text-xs text-slate-500">
              {user.email}
              {isAdmin ? " · admin" : ""}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={logout}
          className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:border-slate-500 hover:text-white"
        >
          Sign out
        </button>
      </header>

      <nav
        className={`mb-6 grid grid-cols-4 gap-1 rounded-xl bg-slate-900 p-1 ${wide ? "lg:flex" : ""}`}
      >
        {nav.map((item) => {
          const active =
            item.to === "/"
              ? location.pathname === "/"
              : location.pathname.startsWith(item.to) ||
                (item.to === "/coaches" && location.pathname === "/kits");
          return (
            <Link
              key={item.to}
              to={item.to}
              className={`flex-1 rounded-lg py-2 text-center text-sm font-medium transition ${
                active
                  ? "bg-amber-500 text-slate-950"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>

      <main className="flex-1">
        <Outlet />
      </main>
    </div>
  );
}
