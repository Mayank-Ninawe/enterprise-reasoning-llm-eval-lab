import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import { ArrowUpRight, Cpu, Layers, AlertTriangle } from "lucide-react";
import { Badge, type BadgeTone } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { DEMO_MODELS } from "../data/demoModels";
import type { ModelConfiguration } from "../types";
import "./pages.css";

function getStateTone(state: ModelConfiguration["implementationState"]): BadgeTone {
  if (state === "Available for Evaluation") return "info";
  if (state === "Demo Configuration") return "demo";
  if (state === "Planned") return "warning";
  return "neutral";
}

export function ModelsPage() {
  const navigate = useNavigate();
  const [selectedId, setSelectedId] = useState<string>(DEMO_MODELS[0]!.id);

  const selectedModel =
    DEMO_MODELS.find((m) => m.id === selectedId) ?? DEMO_MODELS[0]!;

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
            MODEL REGISTRY
          </div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Model Registry</h1>
            <Badge tone="neutral">NO LIVE WEIGHTS DEPLOYED</Badge>
          </div>
          <p className="rt-page-desc">
            Understand the model configurations that power RuleTrace experiments.
          </p>
        </div>

        <Button variant="secondary" onClick={() => navigate("/evaluation")}>
          Open Evaluation Lab <ArrowUpRight size={16} />
        </Button>
      </section>

      <div className="rt-two-col">
        {/* Model Cards */}
        <div className="rt-stack-sm">
          {DEMO_MODELS.map((model) => {
            const isSelected = model.id === selectedModel.id;
            return (
              <Card
                key={model.id}
                interactive
                selected={isSelected}
                className="rt-stack-xs"
                style={{ cursor: "pointer" }}
                onClick={() => setSelectedId(model.id)}
              >
                <div className="rt-row-between" style={{ gap: "10px" }}>
                  <div className="rt-row">
                    <Cpu size={18} color="var(--rt-green-700)" />
                    <strong style={{ fontSize: "var(--rt-text-card)" }}>{model.name}</strong>
                  </div>
                  <Badge tone={getStateTone(model.implementationState)}>
                    {model.implementationState}
                  </Badge>
                </div>
                <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
                  {model.purpose}
                </p>
                <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                  <strong>Family:</strong> {model.modelFamily} · <strong>Experiment:</strong>{" "}
                  {model.experimentRefLabel}
                </div>
              </Card>
            );
          })}
        </div>

        {/* Model Detail Panel */}
        <Card className="rt-stack-md">
          <div>
            <div className="rt-row-between" style={{ flexWrap: "wrap" }}>
              <span className="rt-kicker">CONFIGURATION DETAILS</span>
              <Badge tone={getStateTone(selectedModel.implementationState)}>
                {selectedModel.implementationState}
              </Badge>
            </div>
            <h2 style={{ margin: "6px 0 4px", fontSize: "var(--rt-text-section)" }}>
              {selectedModel.name}
            </h2>
            <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
              {selectedModel.supportedWorkflow}
            </p>
          </div>

          <div className="rt-stack-sm">
            {[
              { label: "Architecture", value: selectedModel.architecture },
              { label: "Inference Approach", value: selectedModel.inferenceApproach },
              { label: "Retrieval Configuration", value: selectedModel.retrievalConfig },
              { label: "Fine-Tuning Method", value: selectedModel.fineTuningMethod },
              { label: "Evaluation Focus", value: selectedModel.evaluationMetricsSummary },
            ].map((spec) => (
              <div
                key={spec.label}
                style={{
                  padding: "12px",
                  borderRadius: "var(--rt-radius-md)",
                  background: "var(--rt-bg-muted)",
                  border: "1px solid var(--rt-border-subtle)",
                }}
              >
                <div className="rt-row" style={{ marginBottom: "4px" }}>
                  <Layers size={14} color="var(--rt-green-700)" />
                  <span className="rt-kicker">{spec.label}</span>
                </div>
                <div style={{ fontSize: "var(--rt-text-sm)", color: "var(--rt-text-primary)" }}>
                  {spec.value}
                </div>
              </div>
            ))}
          </div>

          <div
            style={{
              padding: "12px 14px",
              borderRadius: "var(--rt-radius-md)",
              background: "var(--rt-warning-bg)",
              border: "1px solid var(--rt-warning-border)",
              color: "var(--rt-warning-text)",
              fontSize: "var(--rt-text-sm)",
            }}
          >
            <div className="rt-row" style={{ marginBottom: "6px" }}>
              <AlertTriangle size={16} />
              <strong>Limitations & Current Status</strong>
            </div>
            <ul style={{ margin: 0, paddingLeft: "18px" }}>
              {selectedModel.limitations.map((lim) => (
                <li key={lim}>{lim}</li>
              ))}
            </ul>
          </div>
        </Card>
      </div>
    </motion.div>
  );
}
