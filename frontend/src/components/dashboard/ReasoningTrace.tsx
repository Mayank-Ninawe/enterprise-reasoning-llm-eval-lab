import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  Calculator,
  CheckCircle2,
  FileCheck2,
  Files,
  FileText,
  Search,
  type LucideIcon,
} from "lucide-react";
import { useAppContext } from "../../app/appContext";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import type { ReasoningStageKey, ReasoningStep } from "../../types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { EvidenceConstellationFallback } from "../visualization/EvidenceConstellationFallback";
import "../visualization/constellation.css";

const EvidenceConstellation3D = lazy(
  () => import("../visualization/EvidenceConstellation3D")
);

const STAGE_ICONS: Record<ReasoningStageKey, LucideIcon> = {
  documents: Files,
  facts: FileText,
  policy: Search,
  calculation: Calculator,
  verification: CheckCircle2,
  decision: FileCheck2,
};

interface ReasoningTraceProps {
  steps: ReasoningStep[];
  title?: string;
  subtitle?: string;
  showConstellation?: boolean;
}

export function ReasoningTrace({
  steps,
  title = "See how a decision is built",
  subtitle = "Follow the path from source documents to an evidence-backed outcome. Select any stage in the 2D trace or 3D constellation.",
  showConstellation = true,
}: ReasoningTraceProps) {
  const { settings } = useAppContext();

  const prefersReducedMotion = useMediaQuery(
    "(prefers-reduced-motion: reduce)"
  );

  const [activeStage, setActiveStage] = useState<ReasoningStageKey>(
    steps[2]?.stage ?? steps[0]?.stage ?? "documents"
  );

  const [force2D, setForce2D] = useState(false);

  // Prevent the 3D module from loading before the visualization
  // approaches the user's viewport.
  const [hasReachedViewport, setHasReachedViewport] = useState(
    () => typeof IntersectionObserver === "undefined"
  );

  const constellationViewportRef = useRef<HTMLDivElement>(null);

  const activeIndex = Math.max(
    0,
    steps.findIndex((step) => step.stage === activeStage)
  );

  const activeStep = steps[activeIndex] ?? steps[0]!;

  const use2D =
    settings.prefer2DConstellation ||
    prefersReducedMotion ||
    force2D;

  useEffect(() => {
    if (!showConstellation || use2D || hasReachedViewport) {
      return;
    }

    const target = constellationViewportRef.current;

    if (!target) {
      return;
    }


    const observer = new IntersectionObserver(
      (entries) => {
        const isNearViewport = entries.some(
          (entry) => entry.isIntersecting
        );

        if (isNearViewport) {
          setHasReachedViewport(true);
          observer.disconnect();
        }
      },
      {
        root: null,
        rootMargin: "320px 0px",
        threshold: 0.01,
      }
    );

    observer.observe(target);

    return () => {
      observer.disconnect();
    };
  }, [showConstellation, use2D, hasReachedViewport]);

  const fallbackReason = prefersReducedMotion
    ? "Reduced Motion - 2D"
    : settings.prefer2DConstellation || force2D
      ? "2D Constellation"
      : "3D preview - loads near viewport";

  return (
    <div className="rt-stack-md">
      <div className="rt-row-between" style={{ flexWrap: "wrap" }}>
        <div>
          <span className="rt-kicker">TRACEABILITY LAYER</span>

          <h2
            style={{
              margin: "4px 0 4px",
              fontSize: "var(--rt-text-section)",
              fontWeight: 700,
            }}
          >
            {title}
          </h2>

          <p
            style={{
              margin: 0,
              fontSize: "var(--rt-text-sm)",
              color: "var(--rt-text-secondary)",
            }}
          >
            {subtitle}
          </p>
        </div>

        <div className="rt-row">
          <Badge tone="demo">ILLUSTRATIVE TRACE</Badge>

          {showConstellation && !prefersReducedMotion && (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setForce2D((previous) => !previous)}
            >
              {use2D ? "Switch to 3D View" : "Switch to 2D View"}
            </Button>
          )}
        </div>
      </div>

      {showConstellation && (
        <div
          ref={constellationViewportRef}
          className="rt-constellation-viewport"
        >
          {use2D ? (
            <EvidenceConstellationFallback
              steps={steps}
              activeStage={activeStage}
              onSelectStage={setActiveStage}
              reasonLabel={fallbackReason}
            />
          ) : hasReachedViewport ? (
            <Suspense
              fallback={
                <EvidenceConstellationFallback
                  steps={steps}
                  activeStage={activeStage}
                  onSelectStage={setActiveStage}
                  reasonLabel="Loading 3D Constellation..."
                />
              }
            >
              <EvidenceConstellation3D
                steps={steps}
                activeStage={activeStage}
                onSelectStage={setActiveStage}
              />
            </Suspense>
          ) : (
            <EvidenceConstellationFallback
              steps={steps}
              activeStage={activeStage}
              onSelectStage={setActiveStage}
              reasonLabel={fallbackReason}
            />
          )}
        </div>
      )}

      <div
        className="rt-trace-grid"
        role="tablist"
        aria-label="Reasoning trace stages"
      >
        {steps.map((step, index) => {
          const Icon = STAGE_ICONS[step.stage];
          const isActive = step.stage === activeStage;
          const isCompleted = index < activeIndex;

          return (
            <button
              key={step.stage}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={`rt-trace-step ${isActive ? "active" : ""} ${
                isCompleted ? "completed" : ""
              }`}
              onClick={() => setActiveStage(step.stage)}
            >
              <span className="rt-trace-step-top">
                <span className="rt-trace-step-icon">
                  <Icon size={16} aria-hidden="true" />
                </span>

                <span className="rt-trace-step-num">
                  0{step.order}
                </span>
              </span>

              <strong>{step.label}</strong>
              <small>{step.shortSummary}</small>
            </button>
          );
        })}
      </div>

      <div
        className="rt-trace-detail"
        role="tabpanel"
        aria-label={`Stage ${activeStep.order}: ${activeStep.label}`}
      >
        <div style={{ flex: 1, minWidth: "240px" }}>
          <div className="rt-kicker">
            STAGE 0{activeStep.order} - {activeStep.label.toUpperCase()}
          </div>

          <div
            style={{
              marginTop: "4px",
              fontSize: "var(--rt-text-card)",
              fontWeight: 700,
              color: "var(--rt-text-primary)",
            }}
          >
            {activeStep.resultHeadline}
          </div>

          <p
            style={{
              margin: "6px 0 0",
              fontSize: "var(--rt-text-sm)",
              color: "var(--rt-text-secondary)",
            }}
          >
            {activeStep.explanation}
          </p>
        </div>

        <div className="rt-stack-xs" style={{ alignItems: "flex-end" }}>
          <Badge
            tone={
              activeStep.verificationState === "Verified (Sample)"
                ? "success"
                : activeStep.verificationState === "Unavailable"
                  ? "warning"
                  : "neutral"
            }
          >
            {activeStep.verificationState}
          </Badge>

          <span
            className="rt-mono"
            style={{
              fontSize: "12px",
              color: "var(--rt-text-muted)",
            }}
          >
            {activeStep.evidenceRefLabel}
          </span>
        </div>
      </div>
    </div>
  );
}
