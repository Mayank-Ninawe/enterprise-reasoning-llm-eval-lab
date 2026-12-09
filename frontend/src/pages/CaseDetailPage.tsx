import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { motion } from "motion/react";
import {
  AlertTriangle,
  ArrowLeft,
  Calculator,
  CheckCircle2,
  FileText,
  Scale,
  ShieldAlert,
} from "lucide-react";
import { useAppContext } from "../app/appContext";
import { ReasoningTrace } from "../components/dashboard/ReasoningTrace";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Tabs } from "../components/ui/Tabs";
import { formatCurrency } from "../data/demoCases";
import "./pages.css";

type CaseTab = "overview" | "documents" | "trace" | "decision";

export function CaseDetailPage() {
  const { caseId } = useParams<{ caseId: string }>();
  const navigate = useNavigate();
  const { cases, notify } = useAppContext();
  const [activeTab, setActiveTab] = useState<CaseTab>("overview");

  const record = cases.find((c) => c.id === caseId);

  if (!record) {
    return (
      <Card>
        <EmptyState
          icon={FileText}
          title="Case not found"
          description={`No sample or local demonstration case matched ID "${caseId}".`}
          action={
            <Button variant="primary" onClick={() => navigate("/cases")}>
              <ArrowLeft size={16} /> Back to Cases
            </Button>
          }
        />
      </Card>
    );
  }

  const outcomeTone =
    record.decision.outcome === "Eligible under supplied rules"
      ? "success"
      : record.decision.outcome === "Needs Human Review"
        ? "warning"
        : "error";

  return (
    <motion.div
      className="rt-stack-lg"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
    >
      {/* Header */}
      <section className="rt-page-header" style={{ marginBottom: 0 }}>
        <div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/cases")}
            style={{ marginBottom: "8px", paddingLeft: 0 }}
          >
            <ArrowLeft size={15} /> Back to Cases
          </Button>

          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title" style={{ margin: 0 }}>
              {record.merchant}
            </h1>
            <span className="rt-mono" style={{ fontSize: "var(--rt-text-sm)", color: "var(--rt-text-muted)" }}>
              {record.id}
            </span>
            <StatusBadge status={record.status} />
            <Badge tone="demo">DEMONSTRATION RECORD</Badge>
          </div>
          <p className="rt-page-desc" style={{ marginTop: "6px" }}>
            {record.claimDetails.title}
          </p>
        </div>

        <div className="rt-page-actions">
          <Button
            variant="secondary"
            onClick={() =>
              notify("Re-evaluation requires connecting the backend reasoning service.", "info")
            }
          >
            Re-run Check (Not Connected)
          </Button>
        </div>
      </section>

      {/* Summary Strip */}
      <Card className="rt-summary-strip">
        <div>
          <div className="rt-kicker">MERCHANT</div>
          <div style={{ marginTop: "4px", fontWeight: 650 }}>{record.merchant}</div>
        </div>
        <div>
          <div className="rt-kicker">CLAIM AMOUNT</div>
          <div className="rt-tabular" style={{ marginTop: "4px", fontWeight: 700, fontSize: "var(--rt-text-card)" }}>
            {formatCurrency(record.amount, record.currency)}
          </div>
        </div>
        <div>
          <div className="rt-kicker">CATEGORY</div>
          <div style={{ marginTop: "4px", fontWeight: 600 }}>{record.category}</div>
        </div>
        <div>
          <div className="rt-kicker">CLAIM DATE</div>
          <div style={{ marginTop: "4px", fontWeight: 600 }}>{record.claimDetails.expenseDate}</div>
        </div>
        <div>
          <div className="rt-kicker">REQUESTER</div>
          <div style={{ marginTop: "4px", fontWeight: 600 }}>{record.requester}</div>
        </div>
      </Card>

      {/* Tabs */}
      <Tabs<CaseTab>
        ariaLabel="Case workspace sections"
        value={activeTab}
        onChange={setActiveTab}
        items={[
          { id: "overview", label: "Overview" },
          { id: "documents", label: "Documents", count: record.documents.length },
          { id: "trace", label: "Reasoning Trace", count: record.reasoningSteps.length },
          { id: "decision", label: "Decision" },
        ]}
      />

      {activeTab === "overview" && (
        <div className="rt-two-col">
          <div className="rt-stack-md">
            {/* Extracted Facts */}
            <Card className="rt-stack-sm">
              <div className="rt-row-between">
                <h2 style={{ margin: 0, fontSize: "var(--rt-text-card)" }}>Extracted Facts</h2>
                <Badge tone="demo">Sample Extraction</Badge>
              </div>
              <div className="rt-stack-xs">
                {record.extractedFacts.map((fact) => (
                  <div
                    key={fact.id}
                    className="rt-row-between"
                    style={{
                      padding: "10px 12px",
                      borderRadius: "var(--rt-radius-md)",
                      background: "var(--rt-bg-muted)",
                      border: "1px solid var(--rt-border-subtle)",
                    }}
                  >
                    <div>
                      <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                        {fact.label}
                      </div>
                      <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)" }}>
                        {fact.value}
                      </div>
                    </div>
                    <span className="rt-mono" style={{ fontSize: "12px", color: "var(--rt-text-muted)" }}>
                      {fact.sourceDocumentName}
                    </span>
                  </div>
                ))}
              </div>
            </Card>

            {/* Policy Match & Calculation */}
            <Card className="rt-stack-sm">
              <div className="rt-row-between">
                <div className="rt-row">
                  <Scale size={18} color="var(--rt-green-700)" />
                  <h2 style={{ margin: 0, fontSize: "var(--rt-text-card)" }}>
                    Policy Match & Calculation
                  </h2>
                </div>
                <Badge tone={record.calculation.passed ? "success" : "warning"}>
                  {record.calculation.passed ? "Within Sample Limit" : "Review Required"}
                </Badge>
              </div>

              <div style={{ fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
                <strong>Matched Policy:</strong> {record.matchedPolicyName} ·{" "}
                <strong>Rule:</strong> {record.matchedRuleTitle}
              </div>

              <div
                style={{
                  padding: "12px 14px",
                  borderRadius: "var(--rt-radius-md)",
                  background: "var(--rt-bg-muted)",
                  border: "1px solid var(--rt-border-subtle)",
                }}
              >
                <div className="rt-row" style={{ marginBottom: "4px" }}>
                  <Calculator size={15} color="var(--rt-green-700)" />
                  <strong style={{ fontSize: "var(--rt-text-sm)" }}>Calculation Trace</strong>
                </div>
                <div className="rt-mono" style={{ fontSize: "13px", color: "var(--rt-text-primary)" }}>
                  {record.calculation.formulaText}
                </div>
                <div style={{ marginTop: "4px", fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                  {record.calculation.note}
                </div>
              </div>
            </Card>
          </div>

          {/* Right Supporting Column */}
          <div className="rt-stack-md">
            <Card className="rt-stack-sm">
              <div className="rt-row-between">
                <h2 style={{ margin: 0, fontSize: "var(--rt-text-card)" }}>Decision Summary</h2>
                <Badge tone={outcomeTone}>{record.decision.outcome}</Badge>
              </div>

              <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
                {record.decision.summary}
              </p>

              {record.decision.missingEvidence.length > 0 && (
                <div
                  style={{
                    padding: "10px 12px",
                    borderRadius: "var(--rt-radius-md)",
                    background: "var(--rt-warning-bg)",
                    border: "1px solid var(--rt-warning-border)",
                    fontSize: "var(--rt-text-sm)",
                    color: "var(--rt-warning-text)",
                  }}
                >
                  <strong>Missing Evidence:</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: "18px" }}>
                    {record.decision.missingEvidence.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: "var(--rt-radius-md)",
                  background: "var(--rt-bg-subtle)",
                  fontSize: "var(--rt-text-meta)",
                  color: "var(--rt-text-muted)",
                }}
              >
                Demonstration result only. No AI model or live reimbursement engine has executed.
              </div>
            </Card>

            <Card className="rt-stack-sm">
              <div className="rt-row-between">
                <h2 style={{ margin: 0, fontSize: "var(--rt-text-card)" }}>Evidence References</h2>
                <Badge tone="demo">Illustrative</Badge>
              </div>
              {record.evidenceReferences.length === 0 ? (
                <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-muted)" }}>
                  No retrieved policy excerpts yet. Connect the backend retrieval engine to populate citations.
                </p>
              ) : (
                record.evidenceReferences.map((ev) => (
                  <div
                    key={ev.id}
                    style={{
                      padding: "12px",
                      borderRadius: "var(--rt-radius-md)",
                      border: "1px solid var(--rt-border-subtle)",
                      background: "var(--rt-bg-muted)",
                    }}
                  >
                    <div className="rt-row-between" style={{ marginBottom: "6px" }}>
                      <strong style={{ fontSize: "var(--rt-text-sm)" }}>{ev.sourceDocumentName}</strong>
                      <span style={{ fontSize: "11px", color: "var(--rt-text-muted)" }}>
                        {ev.sectionLabel}
                      </span>
                    </div>
                    <blockquote
                      style={{
                        margin: "0 0 8px",
                        paddingLeft: "10px",
                        borderLeft: "2px solid var(--rt-green-500)",
                        fontSize: "var(--rt-text-sm)",
                        color: "var(--rt-text-primary)",
                      }}
                    >
                      “{ev.excerpt}”
                    </blockquote>
                    <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-secondary)" }}>
                      <strong>Supports:</strong> {ev.policyRuleTitle} — {ev.supportReason}
                    </div>
                  </div>
                ))
              )}
            </Card>
          </div>
        </div>
      )}

      {activeTab === "documents" && (
        <Card className="rt-stack-md">
          <div className="rt-row-between">
            <div>
              <h2 style={{ margin: 0, fontSize: "var(--rt-text-card)" }}>Source Documents</h2>
              <p style={{ margin: "4px 0 0", fontSize: "var(--rt-text-sm)", color: "var(--rt-text-muted)" }}>
                Documents associated with this demonstration case.
              </p>
            </div>
            <Badge tone="demo">Local / Sample</Badge>
          </div>

          <div className="rt-stack-xs">
            {record.documents.map((doc) => (
              <div
                key={doc.id}
                className="rt-row-between"
                style={{
                  padding: "12px 14px",
                  borderRadius: "var(--rt-radius-md)",
                  border: "1px solid var(--rt-border-subtle)",
                  background: "var(--rt-bg-muted)",
                  flexWrap: "wrap",
                }}
              >
                <div className="rt-row">
                  <FileText size={18} color="var(--rt-green-700)" />
                  <div>
                    <div style={{ fontWeight: 600, fontSize: "var(--rt-text-sm)" }}>{doc.name}</div>
                    <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                      {doc.fileType} · {doc.sizeLabel} · {doc.category}
                    </div>
                  </div>
                </div>
                <Badge tone="neutral">{doc.status}</Badge>
              </div>
            ))}
          </div>
        </Card>
      )}

      {activeTab === "trace" && (
        <Card>
          <ReasoningTrace
            steps={record.reasoningSteps}
            title={`Reasoning Trace · ${record.id}`}
            subtitle="Inspect how source documents, extracted facts, policy rules, calculations, and verification connect."
          />
        </Card>
      )}

      {activeTab === "decision" && (
        <Card className="rt-stack-md">
          <div className="rt-row-between" style={{ flexWrap: "wrap" }}>
            <div className="rt-row">
              {record.decision.humanReviewRequired ? (
                <ShieldAlert size={22} color="var(--rt-warning-text)" />
              ) : (
                <CheckCircle2 size={22} color="var(--rt-success-text)" />
              )}
              <div>
                <span className="rt-kicker">DEMONSTRATION OUTCOME</span>
                <h2 style={{ margin: 0, fontSize: "var(--rt-text-section)" }}>
                  {record.decision.outcome}
                </h2>
              </div>
            </div>
            <Badge tone={outcomeTone}>{record.decision.confidenceDisplay}</Badge>
          </div>

          <p style={{ margin: 0, fontSize: "var(--rt-text-base)", color: "var(--rt-text-secondary)" }}>
            {record.decision.summary}
          </p>

          {record.decision.warnings.map((w) => (
            <div
              key={w}
              className="rt-row"
              style={{
                padding: "10px 14px",
                borderRadius: "var(--rt-radius-md)",
                background: "var(--rt-warning-bg)",
                border: "1px solid var(--rt-warning-border)",
                color: "var(--rt-warning-text)",
                fontSize: "var(--rt-text-sm)",
              }}
            >
              <AlertTriangle size={16} style={{ flexShrink: 0 }} />
              <span>{w}</span>
            </div>
          ))}
        </Card>
      )}
    </motion.div>
  );
}
