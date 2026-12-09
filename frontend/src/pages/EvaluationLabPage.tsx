import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import { AlertCircle, ArrowUpRight, FlaskConical, Info } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { DEMO_EXPERIMENTS, EVALUATION_METRICS } from "../data/demoExperiments";
import type { EvaluationMetric } from "../types";
import "./pages.css";

export function EvaluationLabPage() {
  const navigate = useNavigate();
  const [selectedMetricKey, setSelectedMetricKey] =
    useState<EvaluationMetric["key"]>("exactMatchAccuracy");
  const [selectedExperimentIds, setSelectedExperimentIds] = useState<string[]>(
    DEMO_EXPERIMENTS.map((e) => e.id)
  );
  const [inspectedExperimentId, setInspectedExperimentId] = useState<string>(
    DEMO_EXPERIMENTS[2]!.id
  );

  const activeMetric = useMemo(
    () =>
      EVALUATION_METRICS.find((m) => m.key === selectedMetricKey) ??
      EVALUATION_METRICS[0]!,
    [selectedMetricKey]
  );

  const comparedExperiments = useMemo(
    () => DEMO_EXPERIMENTS.filter((e) => selectedExperimentIds.includes(e.id)),
    [selectedExperimentIds]
  );

  const inspectedExperiment =
    DEMO_EXPERIMENTS.find((e) => e.id === inspectedExperimentId) ??
    DEMO_EXPERIMENTS[0]!;

  const toggleExperiment = (id: string) => {
    setSelectedExperimentIds((prev) =>
      prev.includes(id)
        ? prev.length > 1
          ? prev.filter((item) => item !== id)
          : prev
        : [...prev, id]
    );
  };

  const maxBarValue = useMemo(() => {
    if (activeMetric.unit === "%") return 100;
    const nums = comparedExperiments
      .map((e) => e.metrics[activeMetric.key])
      .filter((v): v is number => v !== null);
    return Math.max(3000, ...nums);
  }, [activeMetric, comparedExperiments]);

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
            MODEL EVALUATION & BENCHMARKING
          </div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Evaluation Lab</h1>
            <Badge tone="demo">ILLUSTRATIVE BENCHMARK DATA</Badge>
          </div>
          <p className="rt-page-desc">
            Compare reasoning approaches across evidence quality, numerical accuracy, and decision reliability.
          </p>
        </div>

        <Button variant="secondary" onClick={() => navigate("/models")}>
          View Model Registry <ArrowUpRight size={16} />
        </Button>
      </section>

      <div
        className="rt-card"
        style={{
          padding: "12px 16px",
          background: "var(--rt-warning-bg)",
          borderColor: "var(--rt-warning-border)",
          display: "flex",
          alignItems: "center",
          gap: "10px",
          fontSize: "var(--rt-text-sm)",
          color: "var(--rt-warning-text)",
        }}
      >
        <AlertCircle size={17} style={{ flexShrink: 0 }} />
        <span>
          Planned comparison configurations with illustrative benchmark targets. No live evaluation runner or fine-tuning job has executed yet.
        </span>
      </div>

      {/* Experiment Selector Cards */}
      <section className="rt-metrics-grid" aria-label="Planned experiment groups">
        {DEMO_EXPERIMENTS.map((exp) => {
          const isIncluded = selectedExperimentIds.includes(exp.id);
          const isInspected = inspectedExperimentId === exp.id;
          return (
            <Card
              key={exp.id}
              interactive
              selected={isInspected}
              className="rt-stack-sm"
              style={{ cursor: "pointer" }}
              onClick={() => setInspectedExperimentId(exp.id)}
            >
              <div className="rt-row-between">
                <span className="rt-kicker">GROUP {exp.groupCode}</span>
                <Badge tone={exp.status === "Planned" ? "neutral" : "demo"}>
                  {exp.status}
                </Badge>
              </div>
              <strong style={{ fontSize: "var(--rt-text-card)" }}>{exp.name}</strong>
              <p style={{ margin: 0, fontSize: "var(--rt-text-meta)", color: "var(--rt-text-secondary)" }}>
                {exp.description}
              </p>
              <div className="rt-row-between" style={{ marginTop: "auto", paddingTop: "6px" }}>
                <label
                  className="rt-row"
                  style={{ fontSize: "var(--rt-text-meta)", cursor: "pointer" }}
                  onClick={(e) => e.stopPropagation()}
                >
                  <input
                    type="checkbox"
                    checked={isIncluded}
                    onChange={() => toggleExperiment(exp.id)}
                  />
                  Compare
                </label>
                <span style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-green-700)", fontWeight: 600 }}>
                  {isInspected ? "Inspecting" : "Inspect"}
                </span>
              </div>
            </Card>
          );
        })}
      </section>

      {/* Chart & Metric Inspector */}
      <div className="rt-two-col">
        <Card className="rt-stack-md">
          <div className="rt-row-between" style={{ flexWrap: "wrap" }}>
            <div>
              <span className="rt-kicker">METRIC COMPARISON</span>
              <h2 style={{ margin: "4px 0 0", fontSize: "var(--rt-text-card)" }}>
                {activeMetric.label}
              </h2>
            </div>

            <select
              className="rt-select"
              aria-label="Select evaluation metric"
              value={selectedMetricKey}
              onChange={(e) => setSelectedMetricKey(e.target.value as EvaluationMetric["key"])}
              style={{ width: "240px", minHeight: "38px" }}
            >
              {EVALUATION_METRICS.map((m) => (
                <option key={m.key} value={m.key}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <div
            className="rt-row"
            style={{
              padding: "10px 12px",
              borderRadius: "var(--rt-radius-md)",
              background: "var(--rt-bg-muted)",
              fontSize: "var(--rt-text-sm)",
              color: "var(--rt-text-secondary)",
            }}
          >
            <Info size={16} style={{ flexShrink: 0, color: "var(--rt-green-700)" }} />
            <span>
              {activeMetric.definition} ({activeMetric.higherIsBetter ? "Higher is better" : "Lower is better"})
            </span>
          </div>

          <div className="rt-stack-sm" role="region" aria-label={`${activeMetric.label} comparison chart`}>
            {comparedExperiments.map((exp) => {
              const val = exp.metrics[activeMetric.key];
              const pct = val === null ? 0 : Math.min(100, (val / maxBarValue) * 100);
              return (
                <div className="rt-bar-row" key={exp.id}>
                  <div style={{ fontSize: "var(--rt-text-sm)", fontWeight: 600 }}>
                    {exp.groupCode}. {exp.shortName}
                  </div>
                  <div className="rt-bar-track">
                    <div
                      className="rt-bar-fill"
                      style={{
                        width: `${pct}%`,
                        background:
                          exp.groupCode === "C"
                            ? "var(--rt-green-700)"
                            : exp.groupCode === "B"
                              ? "var(--rt-green-500)"
                              : "var(--rt-navy-700)",
                      }}
                    />
                  </div>
                  <div className="rt-tabular" style={{ fontSize: "var(--rt-text-sm)", fontWeight: 700, textAlign: "right" }}>
                    {val === null ? "Planned" : `${val}${activeMetric.unit}`}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>

        {/* Experiment Detail Card */}
        <Card className="rt-stack-md">
          <div className="rt-row-between">
            <div className="rt-row">
              <FlaskConical size={18} color="var(--rt-green-700)" />
              <h2 style={{ margin: 0, fontSize: "var(--rt-text-card)" }}>
                Group {inspectedExperiment.groupCode}: {inspectedExperiment.name}
              </h2>
            </div>
            <Badge tone={inspectedExperiment.status === "Planned" ? "neutral" : "demo"}>
              {inspectedExperiment.status}
            </Badge>
          </div>

          <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
            {inspectedExperiment.description}
          </p>

          <div
            style={{
              padding: "12px",
              borderRadius: "var(--rt-radius-md)",
              background: "var(--rt-bg-muted)",
              border: "1px solid var(--rt-border-subtle)",
              fontSize: "var(--rt-text-sm)",
              color: "var(--rt-text-secondary)",
            }}
          >
            <strong>Notes:</strong> {inspectedExperiment.notes}
          </div>

          <Button variant="secondary" onClick={() => navigate("/models")}>
            Inspect linked model configuration <ArrowUpRight size={15} />
          </Button>
        </Card>
      </div>

      {/* Full Comparison Table */}
      <Card padded={false} style={{ overflow: "hidden" }}>
        <div className="rt-panel-head">
          <div>
            <span className="rt-kicker">BENCHMARK MATRIX</span>
            <h2>All Evaluation Metrics (Illustrative)</h2>
            <p>Values shown for Groups A–C are illustrative targets; Group D is planned and unrun.</p>
          </div>
        </div>

        <div className="rt-table-scroll">
          <table className="rt-table">
            <thead>
              <tr>
                <th>Configuration</th>
                {EVALUATION_METRICS.map((m) => (
                  <th key={m.key}>{m.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {comparedExperiments.map((exp) => (
                <tr key={exp.id}>
                  <td style={{ fontWeight: 600, color: "var(--rt-text-primary)" }}>
                    {exp.groupCode}. {exp.name}
                  </td>
                  {EVALUATION_METRICS.map((m) => {
                    const v = exp.metrics[m.key];
                    return (
                      <td key={m.key} className="rt-tabular">
                        {v === null ? (
                          <span style={{ color: "var(--rt-text-muted)" }}>Planned</span>
                        ) : (
                          `${v}${m.unit}`
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </motion.div>
  );
}
