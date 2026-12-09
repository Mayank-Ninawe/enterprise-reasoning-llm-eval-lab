import type { CaseStatus } from "../../types";
import { Badge, type BadgeTone } from "./Badge";

export function StatusBadge({ status }: { status: CaseStatus }) {
  const tone: BadgeTone =
    status === "draft"
      ? "neutral"
      : status === "submitted"
        ? "info"
        : status === "awaiting_analysis"
          ? "warning"
          : status === "Approved (Sample)"
      ? "success"
      : status === "Needs Review"
        ? "warning"
        : status === "Insufficient Evidence"
          ? "error"
          : "info";

  return (
    <Badge tone={tone} dot>
      {status}
    </Badge>
  );
}
