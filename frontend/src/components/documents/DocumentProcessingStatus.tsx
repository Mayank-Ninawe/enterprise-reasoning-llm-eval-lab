import { Badge, type BadgeTone } from "../ui/Badge";
import { Button } from "../ui/Button";
import type { ApiProcessingStatusResponse } from "../../services/api/types";

interface DocumentProcessingStatusProps {
  status: ApiProcessingStatusResponse | null;
  error?: string | null;
  retrying?: boolean;
  onRetry?: () => void;
}

const LABELS: Record<ApiProcessingStatusResponse["status"], string> = {
  queued: "Queued",
  processing: "Processing document...",
  retry_wait: "Retry pending",
  succeeded: "Processed",
  partial: "Partially processed",
  failed: "Processing failed",
};

const TONES: Record<ApiProcessingStatusResponse["status"], BadgeTone> = {
  queued: "info",
  processing: "info",
  retry_wait: "warning",
  succeeded: "success",
  partial: "warning",
  failed: "error",
};

export function DocumentProcessingStatus({
  status,
  error,
  retrying = false,
  onRetry,
}: DocumentProcessingStatusProps) {
  if (!status) {
    return <p className="rt-page-desc">Processing status is unavailable.</p>;
  }
  return (
    <div className="rt-stack-xs" aria-live="polite">
      <div className="rt-row">
        <Badge tone={TONES[status.status]} dot>{LABELS[status.status]}</Badge>
        {status.page_count > 0 && <span className="rt-page-desc">{status.page_count} page(s)</span>}
        {status.ocr_engine && <span className="rt-page-desc">{status.ocr_engine}</span>}
      </div>
      {status.error_message && <p className="rt-field-error">{status.error_message}</p>}
      {error && <p className="rt-field-error">{error}</p>}
      {status.status === "failed" && onRetry && (
        <Button size="sm" variant="secondary" disabled={retrying} onClick={onRetry}>
          {retrying ? "Retrying..." : "Retry processing"}
        </Button>
      )}
    </div>
  );
}
