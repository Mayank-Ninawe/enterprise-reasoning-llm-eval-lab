import type {
  ApiDocumentExtraction,
  ApiExtractionResponse,
  ApiExtractionField,
} from "../../services/api/types";
import { Badge } from "../ui/Badge";

const FIELD_LABELS: Array<[string, string]> = [
  ["merchant_name", "Merchant / supplier"],
  ["invoice_number", "Invoice number"],
  ["receipt_number", "Receipt number"],
  ["transaction_date", "Transaction date"],
  ["invoice_date", "Invoice date"],
  ["due_date", "Due date"],
  ["currency", "Currency"],
  ["subtotal", "Subtotal"],
  ["tax_amount", "Tax"],
  ["tip_amount", "Tip"],
  ["total_amount", "Total"],
];

function fieldValue(field: ApiExtractionField) {
  if (field.status === "not_found" || field.value === null) return "Not found in document";
  if (Array.isArray(field.value)) return field.value.join(" · ");
  return field.normalized_value ?? field.value;
}

function statusLabel(status: ApiExtractionField["status"]) {
  if (status === "needs_review") return "Needs review";
  if (status === "conflicting") return "Conflicting values detected";
  if (status === "invalid") return "Invalid value";
  if (status === "not_found") return "Not found in document";
  return "Extracted";
}

export function DocumentExtractionPanel({
  extraction,
  validationResults = [],
}: {
  extraction: ApiDocumentExtraction | null;
  validationResults?: ApiExtractionResponse["validation_results"];
}) {
  if (!extraction) {
    return <p className="rt-page-desc">Extraction details are not available yet.</p>;
  }
  return (
    <div className="rt-stack-sm">
      <div className="rt-row">
        <Badge tone="neutral">{extraction.document_type ?? "Document type not found"}</Badge>
        <span className="rt-page-desc">
          {extraction.page_count} page(s) · {extraction.processing_method}
        </span>
      </div>
      {FIELD_LABELS.map(([key, label]) => {
        const field = extraction.fields[key];
        if (!field) return null;
        return (
          <div className="rt-card" key={key} style={{ padding: "12px 14px" }}>
            <div className="rt-row-between" style={{ alignItems: "flex-start", gap: "12px" }}>
              <strong>{label}</strong>
              <span>{fieldValue(field)}</span>
              {field.status !== "extracted" && (
                <Badge tone={field.status === "conflicting" || field.status === "invalid" ? "error" : "warning"}>
                  {statusLabel(field.status)}
                </Badge>
              )}
            </div>
            {field.confidence_score !== null && field.confidence_type === "heuristic" && (
              <p className="rt-page-desc" style={{ margin: "6px 0 0" }}>
                Heuristic confidence indicator: {Math.round(field.confidence_score * 100)}% (not calibrated accuracy)
              </p>
            )}
            {field.evidence.map((evidence, index) => (
              <blockquote
                key={`${evidence.page_number}-${evidence.character_start}-${index}`}
                style={{
                  margin: "8px 0 0",
                  paddingLeft: "10px",
                  borderLeft: "2px solid var(--rt-green-700)",
                  color: "var(--rt-text-secondary)",
                }}
              >
                <p style={{ margin: 0 }}>&quot;{evidence.source_quote}&quot;</p>
                <small>
                  {evidence.source_type} · page {evidence.page_number}
                  {evidence.sheet_name && ` · ${evidence.sheet_name}`}
                  {evidence.row_number && ` · row ${evidence.row_number}`}
                  {evidence.cell_reference && ` · ${evidence.cell_reference}`}
                </small>
              </blockquote>
            ))}
          </div>
        );
      })}
      {extraction.line_items.length > 0 && (
        <section>
          <h3>Line items</h3>
          {extraction.line_items.map((item, index) => (
            <p key={index}>{String(item.description?.normalized_value ?? "Not found in document")}</p>
          ))}
        </section>
      )}
      {validationResults.length > 0 && (
        <div role="status" className="rt-card" style={{ padding: "12px 14px" }}>
          <strong>Extraction warnings</strong>
          <ul>
            {validationResults.map((item, index) => (
              <li key={`${item.code}-${index}`}>{item.code.replaceAll("_", " ")}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
