import type { ReasoningStageKey, ReasoningStep } from "../../types";
import "./constellation.css";

interface ConstellationProps {
  steps: ReasoningStep[];
  activeStage: ReasoningStageKey;
  onSelectStage: (stage: ReasoningStageKey) => void;
  reasonLabel?: string;
}

const NODE_POSITIONS: { x: number; y: number }[] = [
  { x: 160, y: 48 },
  { x: 266, y: 98 },
  { x: 266, y: 192 },
  { x: 160, y: 242 },
  { x: 54, y: 192 },
  { x: 54, y: 98 },
];

export function EvidenceConstellationFallback({
  steps,
  activeStage,
  onSelectStage,
  reasonLabel = "2D Accessible View",
}: ConstellationProps) {
  const cx = 160;
  const cy = 145;

  return (
    <div className="rt-constellation-shell" role="region" aria-label="RuleTrace Evidence Constellation (2D)">
      <div className="rt-constellation-hud">
        <span className="rt-constellation-tag">EVIDENCE CONSTELLATION</span>
        <span className="rt-constellation-tag">{reasonLabel}</span>
      </div>

      <div className="rt-constellation-fallback">
        <svg
          viewBox="0 0 320 290"
          style={{ width: "100%", height: "100%", maxWidth: "420px" }}
          role="group"
          aria-label="Six connected reasoning stages"
        >
          {/* Ring */}
          <polygon
            points={NODE_POSITIONS.map((p) => `${p.x},${p.y}`).join(" ")}
            fill="none"
            stroke="rgba(255,255,255,0.14)"
            strokeWidth="1"
          />

          {/* Spokes from center */}
          {steps.map((step, idx) => {
            const pos = NODE_POSITIONS[idx] ?? { x: cx, y: cy };
            const isActive = step.stage === activeStage;
            return (
              <line
                key={`spoke-${step.stage}`}
                x1={cx}
                y1={cy}
                x2={pos.x}
                y2={pos.y}
                stroke={isActive ? "#C5ED86" : "rgba(255,255,255,0.2)"}
                strokeWidth={isActive ? 2 : 1}
              />
            );
          })}

          {/* Central core */}
          <polygon
            points={`${cx},${cy - 22} ${cx + 20},${cy} ${cx},${cy + 22} ${cx - 20},${cy}`}
            fill="rgba(197, 237, 134, 0.14)"
            stroke="#8CAF63"
            strokeWidth="1.5"
          />

          {/* Stage Nodes */}
          {steps.map((step, idx) => {
            const pos = NODE_POSITIONS[idx] ?? { x: cx, y: cy };
            const isActive = step.stage === activeStage;
            return (
              <g
                key={step.stage}
                style={{ cursor: "pointer" }}
                tabIndex={0}
                role="button"
                aria-label={`Select ${step.label} stage`}
                aria-pressed={isActive}
                onClick={() => onSelectStage(step.stage)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectStage(step.stage);
                  }
                }}
              >
                <circle
                  cx={pos.x}
                  cy={pos.y}
                  r={isActive ? 16 : 12}
                  fill={isActive ? "#C5ED86" : "#24354c"}
                  stroke={isActive ? "#ffffff" : "#8CAF63"}
                  strokeWidth={isActive ? 2 : 1.2}
                />
                <text
                  x={pos.x}
                  y={pos.y + 4}
                  textAnchor="middle"
                  fill={isActive ? "#101A2A" : "#EEF2F7"}
                  fontSize="10"
                  fontWeight="700"
                >
                  0{step.order}
                </text>
                <text
                  x={pos.x}
                  y={pos.y + (idx === 0 ? -22 : 28)}
                  textAnchor="middle"
                  fill={isActive ? "#C5ED86" : "#CBD5E1"}
                  fontSize="11"
                  fontWeight={isActive ? "700" : "500"}
                >
                  {step.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
