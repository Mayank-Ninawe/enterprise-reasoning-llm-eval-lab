import { useState } from "react";
import { motion } from "motion/react";
import { RotateCcw, Save, ShieldAlert } from "lucide-react";
import { useAppContext } from "../app/appContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import type { WorkspaceSettings } from "../types";
import "./pages.css";

export function SettingsPage() {
  const { settings, updateSettings, resetSettings, notify } = useAppContext();
  const [draft, setDraft] = useState<WorkspaceSettings>(settings);

  const handleSave = () => {
    if (!draft.workspaceName.trim()) {
      notify("Workspace name cannot be empty.", "error");
      return;
    }
    updateSettings(draft);
    notify("Local workspace preferences saved.", "success");
  };

  const handleReset = () => {
    resetSettings();
    setDraft({
      workspaceName: "Northstar Labs",
      defaultCurrency: "INR",
      compactTables: false,
      showIllustrativeBadges: true,
      prefer2DConstellation: false,
      notifyOnDemoCreation: true,
      notifyOnPolicyUpdates: true,
      localPersistenceEnabled: true,
    });
  };

  return (
    <motion.div
      className="rt-stack-lg"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
    >
      <section className="rt-page-header" style={{ marginBottom: 0 }}>
        <div>
          <div className="rt-eyebrow">
            <span className="rt-eyebrow-line" aria-hidden="true" />
            WORKSPACE CONFIGURATION
          </div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Settings</h1>
            <Badge tone="demo">LOCAL BROWSER PREFERENCES</Badge>
          </div>
          <p className="rt-page-desc">
            Configure local workspace display and demonstration preferences.
          </p>
        </div>

        <div className="rt-page-actions">
          <Button variant="secondary" onClick={handleReset}>
            <RotateCcw size={16} /> Reset Demo Preferences
          </Button>
          <Button variant="primary" onClick={handleSave}>
            <Save size={16} /> Save Changes
          </Button>
        </div>
      </section>

      <div
        className="rt-card"
        style={{
          padding: "12px 16px",
          background: "var(--rt-info-bg)",
          borderColor: "var(--rt-info-border)",
          display: "flex",
          alignItems: "center",
          gap: "10px",
          fontSize: "var(--rt-text-sm)",
          color: "var(--rt-info-text)",
        }}
      >
        <ShieldAlert size={17} style={{ flexShrink: 0 }} />
        <span>
          Settings are stored locally in your browser (localStorage). Cloud authentication, billing, and remote workspace sync are not connected yet.
        </span>
      </div>

      <div className="rt-two-col-equal">
        <Card className="rt-stack-md">
          <div>
            <span className="rt-kicker">WORKSPACE PROFILE</span>
            <h2 style={{ margin: "4px 0 0", fontSize: "var(--rt-text-card)" }}>
              General & Formatting
            </h2>
          </div>

          <div className="rt-field">
            <label className="rt-label" htmlFor="set-ws-name">
              Workspace display name (Local only)
            </label>
            <input
              id="set-ws-name"
              className="rt-input"
              value={draft.workspaceName}
              onChange={(e) => setDraft({ ...draft, workspaceName: e.target.value })}
            />
          </div>

          <div className="rt-field">
            <label className="rt-label" htmlFor="set-currency">
              Default currency for new demo claims
            </label>
            <select
              id="set-currency"
              className="rt-select"
              value={draft.defaultCurrency}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  defaultCurrency: e.target.value as WorkspaceSettings["defaultCurrency"],
                })
              }
            >
              <option value="INR">INR (₹)</option>
              <option value="USD">USD ($)</option>
              <option value="EUR">EUR (€)</option>
            </select>
          </div>
        </Card>

        <Card className="rt-stack-md">
          <div>
            <span className="rt-kicker">APPEARANCE & ACCESSIBILITY</span>
            <h2 style={{ margin: "4px 0 0", fontSize: "var(--rt-text-card)" }}>
              Display Preferences
            </h2>
          </div>

          <label className="rt-row-between" style={{ cursor: "pointer" }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)" }}>Compact table rows</div>
              <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                Reduce vertical padding in Cases and Overview tables.
              </div>
            </div>
            <input
              type="checkbox"
              checked={draft.compactTables}
              onChange={(e) => setDraft({ ...draft, compactTables: e.target.checked })}
            />
          </label>

          <label className="rt-row-between" style={{ cursor: "pointer" }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)" }}>
                Prefer 2D Evidence Constellation
              </div>
              <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                Always use the accessible 2D SVG view instead of WebGL 3D.
              </div>
            </div>
            <input
              type="checkbox"
              checked={draft.prefer2DConstellation}
              onChange={(e) =>
                setDraft({ ...draft, prefer2DConstellation: e.target.checked })
              }
            />
          </label>

          <label className="rt-row-between" style={{ cursor: "pointer" }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)" }}>
                Show sample data badges
              </div>
              <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                Display explicit demonstration indicators on overview headers.
              </div>
            </div>
            <input
              type="checkbox"
              checked={draft.showIllustrativeBadges}
              onChange={(e) =>
                setDraft({ ...draft, showIllustrativeBadges: e.target.checked })
              }
            />
          </label>
        </Card>

        <Card className="rt-stack-md">
          <div>
            <span className="rt-kicker">NOTIFICATIONS</span>
            <h2 style={{ margin: "4px 0 0", fontSize: "var(--rt-text-card)" }}>
              Demo Notification Preferences
            </h2>
          </div>

          <label className="rt-row-between" style={{ cursor: "pointer" }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)" }}>
                Alert when local demo case is created
              </div>
              <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                Adds an entry to the topbar notification popover.
              </div>
            </div>
            <input
              type="checkbox"
              checked={draft.notifyOnDemoCreation}
              onChange={(e) =>
                setDraft({ ...draft, notifyOnDemoCreation: e.target.checked })
              }
            />
          </label>

          <label className="rt-row-between" style={{ cursor: "pointer" }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)" }}>
                Alert when demo policy is added
              </div>
              <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                Records local policy additions in notifications.
              </div>
            </div>
            <input
              type="checkbox"
              checked={draft.notifyOnPolicyUpdates}
              onChange={(e) =>
                setDraft({ ...draft, notifyOnPolicyUpdates: e.target.checked })
              }
            />
          </label>
        </Card>

        <Card className="rt-stack-md">
          <div>
            <span className="rt-kicker">DATA & PRIVACY</span>
            <h2 style={{ margin: "4px 0 0", fontSize: "var(--rt-text-card)" }}>
              Local Storage Policy
            </h2>
          </div>
          <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
            RuleTrace never stores uploaded document file contents in localStorage. Only non-sensitive demonstration case metadata and UI preferences are kept locally.
          </p>
        </Card>
      </div>
    </motion.div>
  );
}
