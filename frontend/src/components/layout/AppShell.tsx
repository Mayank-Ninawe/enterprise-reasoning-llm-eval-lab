import { useState } from "react";
import { Outlet } from "react-router-dom";
import { useAppContext } from "../../app/appContext";
import { ToastRegion } from "../ui/Toast";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import "./layout.css";

export function AppShell() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const { toasts, dismissToast } = useAppContext();

  return (
    <div className="rt-shell">
      <Sidebar
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />
      <div className="rt-main-area">
        <Topbar onOpenMobileMenu={() => setMobileMenuOpen(true)} />
        <main className="rt-page-content">
          <Outlet />
        </main>
      </div>
      <ToastRegion toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
