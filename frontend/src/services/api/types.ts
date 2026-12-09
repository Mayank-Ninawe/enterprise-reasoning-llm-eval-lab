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