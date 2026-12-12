import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, CheckCheck, LogOut, Menu, Search, Settings2, User } from "lucide-react";
import { useAppContext } from "../../app/appContext";
import { useAuth } from "../../auth/useAuth";
import { formatCurrency } from "../../data/demoCases";
import { EmptyState } from "../ui/EmptyState";
import { Modal } from "../ui/Modal";
import { SearchInput } from "../ui/SearchInput";
import { StatusBadge } from "../ui/StatusBadge";
import { Breadcrumbs } from "./Breadcrumbs";
import "./layout.css";

interface TopbarProps {
  onOpenMobileMenu: () => void;
}

export function Topbar({ onOpenMobileMenu }: TopbarProps) {
  const navigate = useNavigate();
  const { user: authUser, signOut } = useAuth();
  const {
    cases,
    dataMode,
    notifications,
    markNotificationRead,
    markAllNotificationsRead,
    globalSearch,
    setGlobalSearch,
  } = useAppContext();

  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const notifRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.read).length,
    [notifications]
  );

  const searchResults = useMemo(() => {
    const q = globalSearch.trim().toLowerCase();
    if (!q) return cases.slice(0, 5);
    return cases.filter((c) =>
      [c.id, c.merchant, c.category, c.status, c.requester]
        .join(" ")
        .toLowerCase()
        .includes(q)
    );
  }, [cases, globalSearch]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setNotifOpen(false);
        setProfileOpen(false);
      }
    };
    const onPointerDown = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, []);

  return (
    <>
      <header className="rt-topbar">
        <div className="rt-topbar-left">
          <button
            type="button"
            className="rt-icon-btn rt-mobile-menu-btn"
            aria-label="Open navigation menu"
            onClick={onOpenMobileMenu}
          >
            <Menu size={20} />
          </button>
          <Breadcrumbs />
        </div>

        <div className="rt-topbar-actions">
          <button
            type="button"
            className="rt-topbar-search-btn"
            onClick={() => setSearchOpen(true)}
            aria-label="Search cases (Ctrl+K)"
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
              <Search size={15} aria-hidden="true" />
              <span className="rt-topbar-search-text">Search cases...</span>
            </span>
            <kbd>Ctrl K</kbd>
          </button>

          <span className="rt-env-badge" title={dataMode === "api" ? "Connected to the RuleTrace API" : "Local demonstration workspace"}>
            <span className="rt-env-dot" aria-hidden="true" />
            {dataMode === "api" ? "API WORKSPACE" : "DEMO WORKSPACE"}
          </span>

          <div className="rt-popover-anchor" ref={notifRef}>
            <button
              type="button"
              className="rt-icon-btn"
              aria-label={`Notifications (${unreadCount} unread)`}
              aria-expanded={notifOpen}
              onClick={() => {
                setNotifOpen((prev) => !prev);
                setProfileOpen(false);
              }}
            >
              <Bell size={18} />
              {unreadCount > 0 && <span className="rt-notif-dot" aria-hidden="true" />}
            </button>

            {notifOpen && (
              <div className="rt-popover" role="region" aria-label="Sample notifications">
                <div className="rt-popover-head">
                  <strong>Notifications (Demo)</strong>
                  {unreadCount > 0 && (
                    <button
                      type="button"
                      className="rt-btn rt-btn-ghost rt-btn-sm"
                      onClick={markAllNotificationsRead}
                    >
                      <CheckCheck size={14} />
                      Mark all read
                    </button>
                  )}
                </div>
                <div className="rt-popover-list">
                  {notifications.length === 0 ? (
                    <EmptyState
                      icon={Bell}
                      title="No notifications"
                      description="Sample workspace alerts will appear here."
                    />
                  ) : (
                    notifications.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className={`rt-notif-item ${item.read ? "" : "unread"}`}
                        onClick={() => {
                          markNotificationRead(item.id);
                          setNotifOpen(false);
                          if (item.targetRoute) {
                            navigate(item.targetRoute);
                          }
                        }}
                      >
                        <div className="rt-notif-item-top">
                          <strong>{item.title}</strong>
                          <span>{item.timestampLabel}</span>
                        </div>
                        <p>{item.description}</p>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          <div className="rt-popover-anchor" ref={profileRef}>
            <button
              type="button"
              className="rt-avatar-btn"
              aria-label="Workspace profile menu"
              aria-expanded={profileOpen}
              onClick={() => {
                setProfileOpen((prev) => !prev);
                setNotifOpen(false);
              }}
            >
              WA
            </button>

            {profileOpen && (
              <div className="rt-popover rt-profile-menu" role="menu">
                <div className="rt-profile-summary">
                  <strong>{authUser?.displayName || authUser?.email || "Workspace Admin"}</strong>
                  <span>{dataMode === "api" ? "Authenticated account" : "Administrator · Local Demo Mode"}</span>
                </div>
                <button
                  type="button"
                  role="menuitem"
                  className="rt-menu-item"
                  onClick={() => {
                    setProfileOpen(false);
                    navigate("/settings");
                  }}
                >
                  <User size={15} />
                  Workspace profile
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="rt-menu-item"
                  onClick={() => {
                    setProfileOpen(false);
                    navigate("/settings");
                  }}
                >
                  <Settings2 size={15} />
                  Settings
                </button>                {dataMode === "api" && (
                  <button
                    type="button"
                    role="menuitem"
                    className="rt-menu-item"
                    onClick={() => {
                      setProfileOpen(false);
                      void signOut()
                        .then(() => navigate("/login", { replace: true }))
                        .catch(() => window.alert("Sign out nahi ho saka. Dobara try karo."));
                    }}
                  >
                    <LogOut size={15} />
                    Sign out
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </header>

      <Modal
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        title="Search Cases"
        subtitle="Filter sample cases by case ID, merchant, category, or status."
      >
        <div className="rt-stack-md">
          <SearchInput
            value={globalSearch}
            onChange={setGlobalSearch}
            placeholder="Type RT-2026-0148, Northstar, SaaS, or Needs Review..."
            ariaLabel="Global case search"
          />

          {searchResults.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No matching cases"
              description="Try another case ID, merchant name, category, or status."
              action={
                <button
                  type="button"
                  className="rt-btn rt-btn-secondary rt-btn-sm"
                  onClick={() => setGlobalSearch("")}
                >
                  Clear search
                </button>
              }
            />
          ) : (
            <div className="rt-stack-xs" style={{ maxHeight: "340px", overflowY: "auto" }}>
              {searchResults.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="rt-card rt-card-interactive"
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "12px",
                    padding: "12px 14px",
                    textAlign: "left",
                    cursor: "pointer",
                  }}
                  onClick={() => {
                    setSearchOpen(false);
                    navigate(`/cases/${item.id}`);
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-primary)" }}>
                      {item.merchant}
                    </div>
                    <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                      {item.id} Â· {item.category} Â· {formatCurrency(item.amount, item.currency)}
                    </div>
                  </div>
                  <StatusBadge status={item.status} />
                </button>
              ))}
            </div>
          )}
        </div>
      </Modal>
    </>
  );
}
