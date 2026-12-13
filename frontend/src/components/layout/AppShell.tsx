import { useState } from "react";
import { Navigate, Outlet } from "react-router-dom";

import { useAuth } from "../../auth/AuthContext";
import { PageLoader } from "../ui/AsyncState";
import { Icon } from "../ui/Icon";
import { Sidebar } from "./Sidebar";

export function AppShell() {
  const { user, loading } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => window.localStorage.getItem("edulens.sidebar-collapsed") === "true",
  );

  if (loading) {
    return <PageLoader />;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return (
    <div className={`app-shell${sidebarCollapsed ? " is-sidebar-collapsed" : ""}`}>
      <Sidebar
        user={user}
        open={menuOpen}
        collapsed={sidebarCollapsed}
        onClose={() => setMenuOpen(false)}
        onToggleCollapsed={() => setSidebarCollapsed((current) => {
          const next = !current;
          window.localStorage.setItem("edulens.sidebar-collapsed", String(next));
          return next;
        })}
      />
      <button type="button" className="mobile-sidebar-trigger icon-button" onClick={() => setMenuOpen(true)} aria-label="Открыть меню"><Icon name="menu" /></button>
      <div className="app-shell__content">
        <main className="page-container">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
