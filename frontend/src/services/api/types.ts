export type ApiCaseStatus = "draft" | "submitted" | "awaiting_analysis";

export interface ApiClaim {
  requester_name: string;
  merchant: string;
  category: string;
  amount: string;
  currency: string;
  expense_date: string;
  description: string | null;
}

export interface ApiDocument {
  id: string;
  safe_display_filename: string;
  content_type_detected: string;
  file_extension: string;
  file_size_bytes: number;
  sha256_hash: string;
  category: string;
  storage_status: string;
  malware_scan_status: string;
  created_at: string;
  processing_status?: ApiProcessingState;
}

export type ApiProcessingState =
  | "queued"
  | "processing"
  | "retry_wait"
  | "succeeded"
  | "partial"
  | "failed";

export interface ApiEvidence {
  document_id: string;
  page_number: number;
  source_type: "ocr" | "digital_text" | "spreadsheet";
  source_quote: string;
  character_start: number | null;
  character_end: number | null;
  bounding_box: number[] | null;
  sheet_name: string | null;
  row_number: number | null;
  column_name: string | null;
  cell_reference: string | null;
}

export interface ApiExtractionField {
  value: string | string[] | null;
  normalized_value: string | null;
  status: "extracted" | "not_found" | "needs_review" | "conflicting" | "invalid";
  confidence_score: number | null;
  confidence_type: "heuristic" | "ocr" | "calibrated" | null;
  evidence: ApiEvidence[];
}

export interface ApiDocumentExtraction {
  schema_version: string;
  document_type: string | null;
  document_language: string | null;
  page_count: number;
  processing_method: string;
  fields: Record<string, ApiExtractionField>;
  line_items: Array<Record<string, ApiExtractionField>>;
}

export interface ApiProcessingStatusResponse {
  document_id: string;
  job_id: string;
  status: ApiProcessingState;
  attempt_count: number;
  maximum_attempts: number;
  page_count: number;
  pipeline_version: string;
  ocr_engine: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  next_attempt_at: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface ApiExtractionResponse {
  document_id: string;
  processing_job_id: string;
  status: "succeeded" | "partial";
  extraction: ApiDocumentExtraction;
  validation_results: Array<{ code: string; field: string | null; status: "invalid" | "needs_review" }>;
  created_at: string;
}

export interface ApiCase {
  id: string;
  case_number: string;
  title: string;
  status: ApiCaseStatus;
  created_at: string;
  updated_at: string;
  version: number;
  claim: ApiClaim;
  documents: ApiDocument[];
  events: Array<{
    event_type: string;
    created_at: string;
    actor_subject_id: string;
  }>;
}

export interface ApiPolicyRule {
  id: string;
  rule_code: string;
  title: string;
  description: string;
  rule_type: string;
  rule_configuration: Record<string, unknown>;
  priority: number;
}

export interface ApiPolicyVersion {
  id: string;
  version_number: number;
  effective_from: string;
  effective_until: string | null;
  summary: string;
  status: string;
  created_at: string;
  rules: ApiPolicyRule[];
  ast_rules?: ApiPolicyRule[];
}

export interface ApiPolicy {
  id: string;
  name: string;
  category: string;
  status: "draft" | "published" | "archived";
  current_version_id: string | null;
  created_at: string;
  updated_at: string;
  versions: ApiPolicyVersion[];
}

export interface ApiReasoningRun {
  run_id: string;
  status: "queued" | "running" | "completed" | "failed";
  outcome: "eligible" | "ineligible" | "needs_review" | null;
  reason_codes: string[];
  warnings: string[];
  verification_state: "passed" | "failed" | "unknown";
  created_at: string;
}

export interface ApiPolicyCandidate {
  policy_id: string;
  version_id: string;
  effective_from: string;
  effective_until: string | null;
  scope_key: string;
  history_hash: string;
  match_reasons: string[];
  clauses: Array<Record<string, unknown>>;
}

export interface ApiOverview {
  total_cases: number;
  draft_cases: number;
  submitted_cases: number;
  awaiting_analysis_cases: number;
  total_documents: number;
  total_policies: number;
  evidence_accuracy: number | null;
  exact_match_accuracy: number | null;
}

export interface ApiPage<T> {
  data: T[];
  meta: { page: number; page_size: number; total: number };
}

export interface CreateCaseRequest {
  title: string;
  requester_name: string;
  merchant: string;
  category: string;
  amount: string;
  currency: string;
  expense_date: string;
  description?: string;
}

export interface CreatePolicyRequest {
  name: string;
  category: string;
  summary: string;
  effective_from: string;
  rules: Array<{
    rule_code: string;
    title: string;
    description: string;
    rule_type: "threshold" | "required_evidence" | "categorical" | "informational";
    rule_configuration: Record<string, unknown>;
    priority: number;
  }>;
}

export interface CreatePolicyVersionRequest {
  summary: string;
  effective_from: string;
  rules: CreatePolicyRequest["rules"];
}