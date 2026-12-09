import { useEffect, useRef, useState } from "react";
import { NavLink } from "react-router-dom";
import {
  ChevronDown,
  Cpu,
  FileCheck2,
  FilePlus2,
  Files,
  FlaskConical,
  LayoutDashboard,
  Settings2,
  ShieldCheck,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAppContext } from "../../app/appContext";
import "./layout.css";

interface NavGroup {
  heading: string;
  items: { label: string; to: string; icon: LucideIcon; showCount?: boolean }[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    heading: "WORKSPACE",
    items: [
      { label: "Overview", to: "/", icon: LayoutDashboard },
      { label: "New Analysis", to: "/analysis/new", icon: FilePlus2 },
      { label: "Cases", to: "/cases", icon: Files, showCount: true },
      { label: "Policies", to: "/policies", icon: FileCheck2 },
    ],
  },
  {
    heading: "INTELLIGENCE",
    items: [
      { label: "Evaluation Lab", to: "/evaluation", icon: FlaskConical },
      { label: "Models", to: "/models", icon: Cpu },
    ],
  },
];

const DEMO_WORKSPACES = [
  { name: "Northstar Labs", tag: "Sample Active" },
  { name: "Northstar Finance Sandbox", tag: "Demo" },
];

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({ mobileOpen, onCloseMobile }: SidebarProps) {
  const { cases, settings, updateSettings, notify } = useAppContext();
  const [wsOpen, setWsOpen] = useState(false);
  const wsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!wsOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (wsRef.current && !wsRef.current.contains(e.target as Node)) {
        setWsOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setWsOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [wsOpen]);

  return (
    <>
      {mobileOpen && (
        <div
          className="rt-drawer-backdrop"
          aria-hidden="true"
          onClick={onCloseMobile}
        />
      )}
      <aside className={`rt-sidebar ${mobileOpen ? "open" : ""}`} aria-label="Primary sidebar">
        <div className="rt-brand">
          <div className="rt-brand-mark" aria-hidden="true">
            <ShieldCheck size={22} strokeWidth={2.2} />
          </div>
          <div className="rt-brand-copy">
            <span className="rt-brand-name">
              ruletrace<span>.</span>
            </span>
            <span className="rt-brand-caption">POLICY INTELLIGENCE</span>
          </div>
          {mobileOpen && (
            <button
              type="button"
              className="rt-icon-btn"
              style={{ marginLeft: "auto", color: "#eef2f7" }}
              aria-label="Close navigation menu"
              onClick={onCloseMobile}
            >
              <X size={18} />
            </button>
          )}
        </div>

        <div className="rt-ws-wrap" ref={wsRef}>
          <button
            type="button"
            className="rt-ws-trigger"
            aria-expanded={wsOpen}
            aria-haspopup="menu"
            onClick={() => setWsOpen((prev) => !prev)}
          >
            <div className="rt-ws-avatar" aria-hidden="true">
              {settings.workspaceName.charAt(0).toUpperCase()}
            </div>
            <div className="rt-ws-copy">
              <span className="rt-ws-label">DEMO WORKSPACE</span>
              <strong>{settings.workspaceName}</strong>
            </div>
            <ChevronDown size={16} aria-hidden="true" />
          </button>

          {wsOpen && (
            <div className="rt-ws-menu" role="menu" aria-label="Sample workspaces">
              {DEMO_WORKSPACES.map((ws) => (
                <button
                  key={ws.name}
                  type="button"
                  role="menuitem"
                  className="rt-ws-option"
                  onClick={() => {
                    updateSettings({ workspaceName: ws.name });
                    setWsOpen(false);
                    notify(`Switched to ${ws.name} (sample workspace data).`, "info");
                  }}
                >
                  <span>{ws.name}</span>
                  <small>{ws.tag}</small>
                </button>
              ))}
            </div>
          )}
        </div>

        <nav className="rt-side-nav" aria-label="Main navigation">
          {NAV_GROUPS.map((group) => (
            <div className="rt-nav-group" key={group.heading}>
              <p className="rt-nav-heading">{group.heading}</p>
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={onCloseMobile}
                    className={({ isActive }) =>
                      `rt-nav-item ${isActive ? "active" : ""}`
                    }
                  >
                    <Icon size={18} strokeWidth={1.85} aria-hidden="true" />
                    <span className="rt-nav-label">{item.label}</span>
                    {item.showCount && (
                      <span className="rt-nav-count">{cases.length}</span>
                    )}
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="rt-sidebar-bottom">
          <NavLink
            to="/settings"
            onClick={onCloseMobile}
            className={({ isActive }) => `rt-nav-item ${isActive ? "active" : ""}`}
          >
            <Settings2 size={18} strokeWidth={1.85} aria-hidden="true" />
            <span className="rt-nav-label">Settings</span>
          </NavLink>

          <div className="rt-sidebar-profile">
            <div className="rt-profile-avatar" aria-hidden="true">
              WA
            </div>
            <div className="rt-profile-copy">
              <strong>Workspace Admin</strong>
              <span>Administrator · Demo</span>
            </div>
          </div>
        </div>
      </aside>
    </>
  );
}
