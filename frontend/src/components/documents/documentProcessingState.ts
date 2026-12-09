import type { ApiProcessingState } from "../../services/api/types";

export function getProcessingAvailabilityMessage(
  statuses: readonly (ApiProcessingState | undefined)[],
  hasDocuments: boolean,
): string {
  if (!hasDocuments) {
    return "No supporting documents are attached. Policy retrieval, model reasoning, and reimbursement decision are not available yet.";
  }
  if (statuses.includes("failed")) {
    return "At least one document failed processing. OCR and field extraction may be incomplete. Policy retrieval, model reasoning, and reimbursement decision are not available yet.";
  }
  if (statuses.some((status) => status === undefined)) {
    return "Document processing status is not available for every document yet. Policy retrieval, model reasoning, and reimbursement decision are not available yet.";
  }
  if (
    statuses.some(
      (status) =>
        status === "queued" || status === "processing" || status === "retry_wait",
    )
  ) {
    return "Document processing is queued or in progress. OCR and available field extraction results will appear above when processing completes. Policy retrieval, model reasoning, and reimbursement decision are not available yet.";
  }
  if (
    statuses.length > 0 &&
    statuses.every((status) => status === "succeeded" || status === "partial")
  ) {
    return "Document processing is complete. OCR and available field extraction results are shown above. Policy retrieval, model reasoning, and reimbursement decision are not available yet.";
  }
  return "Document processing status is not available yet. Policy retrieval, model reasoning, and reimbursement decision are not available yet.";
}

const SECURITY_SCAN_LABELS: Record<string, string> = {
  not_scanned: "Not scanned",
  clean: "Clean",
  threat_detected: "Threat detected",
  scan_failed: "Scan failed",
};

export function getSecurityScanLabel(status: string): string {
  const label =
    SECURITY_SCAN_LABELS[status] ?? status.replaceAll("_", " ");
  return `Security scan: ${label}`;
}
