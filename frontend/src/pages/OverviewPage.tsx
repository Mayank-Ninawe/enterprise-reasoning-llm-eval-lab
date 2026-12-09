import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import {
  Activity,
  AlertCircle,
  ArrowRight,
  ArrowUpDown,
  ArrowUpRight,
  CheckCircle2,
  Download,
  FileCheck2,
  Files,
  FileText,
  Plus,
  Search,
  ShieldCheck,
  Zap,
} from "lucide-react";
import { useAppContext } from "../app/appContext";
import { ReasoningTrace } from "../components/dashboard/ReasoningTrace";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { SearchInput } from "../components/ui/SearchInput";
import { StatusBadge } from "../components/ui/StatusBadge";
import { formatCurrency } from "../data/demoCases";
import type { CaseStatus } from "../types";
import "./pages.css";

type StatusFilter = "All" | CaseStatus;

function DemoOverviewPage() {
  const navigate = useNavigate();
  const { cases, settings, notify } = useAppContext();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("All");
  const [sortAsc, setSortAsc] = useState(false);

  const filteredCases = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = cases.filter((item) => {
      const matchStatus = statusFilter === "All" || item.status === statusFilter;
      const matchQuery = [item.id, item.merchant, item.category, item.status]
        .join(" ")
        .toLowerCase()
        .includes(q);
      return matchStatus && matchQuery;
    });
    return sortAsc ? [...list].reverse() : list;
  }, [cases, search, statusFilter, sortAsc]);

  const awaitingCount = useMemo(
    () => cases.filter((c) => c.status === "Needs Review" || c.status === "In Progress").length,
    [cases]
  );

  const approvedCount = useMemo(
    () => cases.filter((c) => c.status === "Approved (Sample)").length,
    [cases]
  );

  const featuredCase = cases.find((c) => c.id === "RT-2026-0148") ?? cases[0];

  const handleExportCsv = () => {
    if (cases.length === 0) {
      notify("No sample cases available to export.", "warning");
      return;
    }
    const headers = ["Case ID", "Merchant", "Requester", "Category", "Submitted", "Amount", "Currency", "Status", "Confidence"];
    const rows = cases.map((c) => [
      c.id,
      `"${c.merchant.replace(/"/g, '""')}"`,
      `"${c.requester.replace(/"/g, '""')}"`,
      `"${c.category.replace(/"/g, '""')}"`,
      c.submittedDate,
      String(c.amount),
      c.currency,
      `"${c.status}"`,
      `"${c.confidence}"`,
    ]);
    const csv = [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "ruletrace-demo-cases.csv";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    notify("CSV export prepared from sample workspace cases.", "success");
  };

  const pipelineSteps = [
    { icon: FileText, title: "Document Extraction", detail: "Structured receipt & invoice parsing", state: "NOT CONNECTED" },
    { icon: Search, title: "Policy Retrieval", detail: "Versioned rule & clause matching", state: "NOT CONNECTED" },
    { icon: Activity, title: "Reasoning Engine", detail: "Evidence-grounded eligibility", state: "DEMO" },
    { icon: Zap, title: "Calculation & Verification", detail: "Deterministic limit checks", state: "DEMO" },
    { icon: FileCheck2, title: "Decision Generation", detail: "Explainable outcome & abstention", state: "NOT CONNECTED" },
  ];

  return (
    <motion.div
      className="rt-stack-lg"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
    >
      {/* Header */}
      <section className="rt-page-header" style={{ marginBottom: 0 }}>
        <div>
          <div className="rt-eyebrow">
            <span className="rt-eyebrow-line" aria-hidden="true" />
            DECISION OPERATIONS
          </div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Clarity behind every decision.</h1>
            {settings.showIllustrativeBadges && (
              <Badge tone="demo">SAMPLE WORKSPACE DATA</Badge>
            )}
          </div>
          <p className="rt-page-desc">
            Your reimbursement intelligence, evidence and policy compliance in one place.
          </p>
        </div>

        <div className="rt-page-actions">
          <Button variant="secondary" onClick={handleExportCsv}>
            <Download size={16} aria-hidden="true" />
            Export Report (CSV)
          </Button>
          <Button variant="primary" onClick={() => navigate("/analysis/new")}>
            <Plus size={16} aria-hidden="true" />
            New Analysis
          </Button>
        </div>
      </section>

      {/* Metrics Row */}
      <section className="rt-metrics-grid" aria-label="Sample workspace metrics">
        <Card interactive className="rt-metric-card">
          <div className="rt-metric-top">
            <span>Total Decisions</span>
            <span className="rt-metric-icon blue" aria-hidden="true">
              <Files size={17} />
            </span>
          </div>
          <div className="rt-metric-value rt-tabular">{cases.length}</div>
          <div className="rt-metric-foot">
            <span>Sample cases in workspace</span>
            <Badge tone="neutral">Demo</Badge>
          </div>
        </Card>

        <Card interactive className="rt-metric-card">
          <div className="rt-metric-top">
            <span>Evidence Coverage</span>
            <span className="rt-metric-icon green" aria-hidden="true">
              <ShieldCheck size={17} />
            </span>
          </div>
          <div className="rt-metric-value rt-tabular">80%</div>
          <div className="rt-metric-foot">
            <span>4 of 5 sample cases cite rules</span>
            <Badge tone="neutral">Sample</Badge>
          </div>
        </Card>

        <Card interactive className="rt-metric-card">
          <div className="rt-metric-top">
            <span>Awaiting Review</span>
            <span className="rt-metric-icon amber" aria-hidden="true">
              <AlertCircle size={17} />
            </span>
          </div>
          <div className="rt-metric-value rt-tabular">{awaitingCount}</div>
          <div className="rt-metric-foot">
            <span>Needs review or in progress</span>
            <Badge tone="warning">Queue</Badge>
          </div>
        </Card>

        <Card interactive className="rt-metric-card">
          <div className="rt-metric-top">
            <span>Avg. Processing Time</span>
            <span className="rt-metric-icon neutral" aria-hidden="true">
              <Zap size={17} />
            </span>
          </div>
          <div className="rt-metric-value rt-tabular">2.4s</div>
          <div className="rt-metric-foot">
            <span>Illustrative target (not live)</span>
            <Badge tone="neutral">Demo</Badge>
          </div>
        </Card>
      </section>

      {/* Main Grid: Recent Cases + Integrity & Pipeline */}
      <section className="rt-dashboard-grid">
        <Card padded={false} style={{ overflow: "hidden" }}>
          <div className="rt-panel-head">
            <div>
              <span className="rt-kicker">CASE MANAGEMENT</span>
              <h2>Recent decisions</h2>
              <p>Click any sample case to inspect its evidence trail and reasoning steps.</p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => navigate("/cases")}>
              View all cases <ArrowRight size={15} />
            </Button>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "12px",
              padding: "0 20px 14px",
              flexWrap: "wrap",
            }}
          >
            <div className="rt-row" style={{ flexWrap: "wrap", gap: "6px" }}>
              {(["All", "Needs Review", "In Progress", "Approved (Sample)"] as StatusFilter[]).map(
                (tab) => (
                  <Button
                    key={tab}
                    size="sm"
                    variant={statusFilter === tab ? "primary" : "secondary"}
                    onClick={() => setStatusFilter(tab)}
                  >
                    {tab === "All" ? "All cases" : tab}
                  </Button>
                )
              )}
            </div>

            <div className="rt-row">
              <SearchInput
                value={search}
                onChange={setSearch}
                placeholder="Filter cases..."
                ariaLabel="Filter recent cases"
              />
              <Button
                size="sm"
                variant="secondary"
                aria-label="Toggle sort order"
                onClick={() => setSortAsc((prev) => !prev)}
              >
                <ArrowUpDown size={14} />
              </Button>
            </div>
          </div>

          <div className="rt-table-scroll rt-desktop-table">
            <table className={`rt-table ${settings.compactTables ? "compact" : ""}`}>
              <thead>
                <tr>
                  <th>Case / Merchant</th>
                  <th>Submitted</th>
                  <th>Amount</th>
                  <th>Status</th>
                  <th>Confidence</th>
                  <th aria-label="Action" />
                </tr>
              </thead>
              <tbody>
                {filteredCases.map((item) => (
                  <tr
                    key={item.id}
                    className="clickable"
                    onClick={() => navigate(`/cases/${item.id}`)}
                  >
                    <td>
                      <div style={{ fontWeight: 600, color: "var(--rt-text-primary)" }}>
                        {item.merchant}
                      </div>
                      <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                        {item.id} · {item.category}
                      </div>
                    </td>
                    <td>{item.submittedRelative}</td>
                    <td className="rt-tabular" style={{ fontWeight: 600, color: "var(--rt-text-primary)" }}>
                      {formatCurrency(item.amount, item.currency)}
                    </td>
                    <td>
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="rt-tabular">{item.confidence}</td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className="rt-icon-btn"
                        aria-label={`Open ${item.id}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/cases/${item.id}`);
                        }}
                      >
                        <ArrowUpRight size={16} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile cards */}
          <div className="rt-mobile-cards" style={{ padding: "0 16px 16px" }}>
            {filteredCases.map((item) => (
              <Card
                key={item.id}
                interactive
                onClick={() => navigate(`/cases/${item.id}`)}
                style={{ cursor: "pointer" }}
              >
                <div className="rt-row-between">
                  <strong>{item.merchant}</strong>
                  <StatusBadge status={item.status} />
                </div>
                <div style={{ marginTop: "6px", fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                  {item.id} · {item.category} · {item.submittedRelative}
                </div>
                <div className="rt-row-between" style={{ marginTop: "10px" }}>
                  <strong className="rt-tabular">{formatCurrency(item.amount, item.currency)}</strong>
                  <span style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-secondary)" }}>
                    {item.confidence}
                  </span>
                </div>
              </Card>
            ))}
          </div>

          {filteredCases.length === 0 && (
            <EmptyState
              icon={Search}
              title="No matching cases"
              description="Adjust your search query or status filter to view sample cases."
              action={
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setSearch("");
                    setStatusFilter("All");
                    notify("Filters cleared.", "info");
                  }}
                >
                  Clear filters
                </Button>
              }
            />
          )}
        </Card>

        {/* Right Column: Decision Integrity + Reasoning Pipeline */}
        <div className="rt-stack-md">
          <Card>
            <div className="rt-row-between" style={{ marginBottom: "14px" }}>
              <div>
                <span className="rt-kicker">QUALITY MONITOR</span>
                <h2 style={{ margin: "4px 0 0", fontSize: "var(--rt-text-card)" }}>
                  Decision integrity
                </h2>
              </div>
              <Badge tone="demo">Sample</Badge>
            </div>

            <div className="rt-integrity-body">
              <div
                className="rt-ring"
                role="img"
                aria-label={`Sample breakdown: ${approvedCount} evidence matched, 2 require review, 1 in progress`}
              >
                <div className="rt-ring-inner">
                  <strong>{Math.round((approvedCount / Math.max(1, cases.length)) * 100)}%</strong>
                  <span>SAMPLE</span>
                </div>
              </div>

              <div className="rt-legend-list">
                <div className="rt-legend-row">
                  <span className="rt-legend-label">
                    <span className="rt-dot" style={{ background: "var(--rt-green-700)" }} />
                    Evidence matched
                  </span>
                  <strong className="rt-tabular">{approvedCount}</strong>
                </div>
                <div className="rt-legend-row">
                  <span className="rt-legend-label">
                    <span className="rt-dot" style={{ background: "var(--rt-warning-text)" }} />
                    Requires review
                  </span>
                  <strong className="rt-tabular">
                    {cases.filter((c) => c.status === "Needs Review").length}
                  </strong>
                </div>
                <div className="rt-legend-row">
                  <span className="rt-legend-label">
                    <span className="rt-dot" style={{ background: "var(--rt-border-strong)" }} />
                    Insufficient / Pending
                  </span>
                  <strong className="rt-tabular">
                    {cases.filter((c) => c.status === "In Progress" || c.status === "Insufficient Evidence").length}
                  </strong>
                </div>
              </div>
            </div>

            <div
              className="rt-row"
              style={{
                marginTop: "14px",
                paddingTop: "12px",
                borderTop: "1px solid var(--rt-border-subtle)",
                fontSize: "var(--rt-text-meta)",
                color: "var(--rt-text-muted)",
              }}
            >
              <CheckCircle2 size={15} color="var(--rt-green-700)" />
              <span>Reflects sample workspace cases, not live model performance.</span>
            </div>
          </Card>

          <Card>
            <div className="rt-row-between" style={{ marginBottom: "10px" }}>
              <div>
                <span className="rt-kicker">SYSTEM STATUS</span>
                <h2 style={{ margin: "4px 0 0", fontSize: "var(--rt-text-card)" }}>
                  Reasoning pipeline
                </h2>
              </div>
              <Badge tone="warning" dot>DEMO ONLY</Badge>
            </div>

            <div>
              {pipelineSteps.map((step) => {
                const Icon = step.icon;
                return (
                  <div className="rt-pipeline-item" key={step.title}>
                    <div className="rt-pipeline-icon" aria-hidden="true">
                      <Icon size={16} />
                    </div>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: "var(--rt-text-sm)", fontWeight: 600 }}>
                        {step.title}
                      </div>
                      <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                        {step.detail}
                      </div>
                    </div>
                    <Badge tone={step.state === "DEMO" ? "demo" : "neutral"}>
                      {step.state}
                    </Badge>
                  </div>
                );
              })}
            </div>
          </Card>
        </div>
      </section>

      {/* Signature Traceability Component + 3D Evidence Constellation */}
      {featuredCase && (
        <Card>
          <ReasoningTrace
            steps={featuredCase.reasoningSteps}
            title="See how a decision is built"
            subtitle={`Illustrative 6-stage trace for ${featuredCase.merchant} (${featuredCase.id}). Select any stage or 3D node to inspect its output.`}
          />
          <p
            style={{
              margin: "12px 0 0",
              fontSize: "var(--rt-text-meta)",
              color: "var(--rt-text-muted)",
            }}
          >
            Illustrative scenario using sample values ({featuredCase.calculation.formulaText}). No live policy retrieval or model execution is connected yet.
          </p>
        </Card>
      )}
    </motion.div>
  );
}

export function OverviewPage() {
  const { dataMode } = useAppContext();
  return dataMode === "api" ? <ApiOverviewDashboard /> : <DemoOverviewPage />;
}

function ApiOverviewDashboard() {
  const navigate = useNavigate();
  const {
    apiCases,
    apiOverview,
    apiLoading,
    apiError,
    refreshApiData,
  } = useAppContext();

  return (
    <motion.div
      className="rt-stack-lg"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
    >
      <section className="rt-page-header" style={{ marginBottom: 0 }}>
        <div>
          <div className="rt-eyebrow">
            <span className="rt-eyebrow-line" aria-hidden="true" />
            WORKSPACE OPERATIONS
          </div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Workspace overview</h1>
            <Badge tone="info">LIVE API DATA</Badge>
          </div>
          <p className="rt-page-desc">Persisted cases, documents, and policy records.</p>
        </div>
        <Button variant="primary" onClick={() => navigate("/analysis/new")}>
          <Plus size={16} aria-hidden="true" /> New Analysis
        </Button>
      </section>

      {apiError && (
        <div role="alert" className="rt-card rt-row-between" style={{ borderColor: "var(--rt-error-border)" }}>
          <span>{apiError}</span>
          <Button size="sm" variant="secondary" onClick={() => void refreshApiData()}>
            Retry
          </Button>
        </div>
      )}

      {apiLoading && <div role="status" className="rt-page-desc">Loading workspace data…</div>}

      {apiOverview && (
        <section className="rt-metrics-grid" aria-label="Persisted workspace counts">
          {[
            { label: "Cases", value: apiOverview.total_cases, detail: `${apiOverview.draft_cases} drafts` },
            { label: "Documents", value: apiOverview.total_documents, detail: "Stored attachments" },
            { label: "Policies", value: apiOverview.total_policies, detail: "Versioned records" },
          ].map((metric) => (
            <Card key={metric.label} className="rt-metric-card">
              <div className="rt-metric-top"><span>{metric.label}</span></div>
              <div className="rt-metric-value rt-tabular">{metric.value}</div>
              <div className="rt-metric-foot"><span>{metric.detail}</span><Badge tone="info">API</Badge></div>
            </Card>
          ))}
          <Card className="rt-metric-card">
            <div className="rt-metric-top"><span>Reasoning quality</span></div>
            <div className="rt-metric-value rt-tabular">Unavailable</div>
            <div className="rt-metric-foot"><span>No reasoning engine has run</span><Badge tone="neutral">Not measured</Badge></div>
          </Card>
        </section>
      )}

      <Card padded={false} style={{ overflow: "hidden" }}>
        <div className="rt-panel-head">
          <div>
            <span className="rt-kicker">CASE MANAGEMENT</span>
            <h2>Recent cases</h2>
            <p>Persisted submissions from this workspace.</p>
          </div>
          <Button variant="ghost" size="sm" onClick={() => navigate("/cases")}>
            View all cases <ArrowRight size={15} />
          </Button>
        </div>
        {apiCases.length === 0 && !apiLoading && !apiError ? (
          <EmptyState
            icon={Files}
            title="No persisted cases yet"
            description="Create a case to begin building this workspace record."
            action={<Button variant="primary" onClick={() => navigate("/analysis/new")}>New Analysis</Button>}
          />
        ) : (
          <div className="rt-stack-xs" style={{ padding: "0 20px 20px" }}>
            {apiCases.slice(0, 6).map((item) => (
              <button
                key={item.id}
                type="button"
                className="rt-card rt-row-between"
                style={{ width: "100%", textAlign: "left", cursor: "pointer" }}
                onClick={() => navigate(`/cases/${item.id}`)}
              >
                <span>
                  <strong>{item.claim.merchant}</strong>
                  <span className="rt-page-desc" style={{ display: "block", marginTop: "3px" }}>
                    {item.case_number} · {item.claim.category} · {item.created_at.slice(0, 10)}
                  </span>
                </span>
                <span className="rt-row">
                  <strong>{formatCurrency(Number(item.claim.amount), item.claim.currency as "INR" | "USD" | "EUR")}</strong>
                  <StatusBadge status={item.status} />
                </span>
              </button>
            ))}
          </div>
        )}
      </Card>
    </motion.div>
  );
}
