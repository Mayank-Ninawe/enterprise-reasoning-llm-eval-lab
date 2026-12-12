import { apiRequest } from "./client";
import type {
  ApiPolicy,
  ApiPolicyVersion,
  CreatePolicyRequest,
  CreatePolicyVersionRequest,
} from "./types";

interface DataEnvelope<T> {
  data: T;
}

export async function listPolicies(signal?: AbortSignal) {
  const response = await apiRequest<DataEnvelope<ApiPolicy[]>>("/api/v1/policies", {}, signal);
  return response.data;
}

export async function createPolicy(payload: CreatePolicyRequest) {
  const response = await apiRequest<DataEnvelope<ApiPolicy>>("/api/v1/policies", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return response.data;
}

export async function updatePolicy(
  policyId: string,
  payload: { name?: string; category?: string; status?: "draft" | "published" | "archived" },
) {
  const response = await apiRequest<DataEnvelope<ApiPolicy>>(
    `/api/v1/policies/${encodeURIComponent(policyId)}`,
    { method: "PATCH", body: JSON.stringify(payload) },
  );
  return response.data;
}

export async function createPolicyVersion(
  policyId: string,
  payload: CreatePolicyVersionRequest,
) {
  const response = await apiRequest<{ data: ApiPolicyVersion }>(
    `/api/v1/policies/${encodeURIComponent(policyId)}/versions`,
    { method: "POST", body: JSON.stringify(payload) },
  );
  return response.data;
}

export async function transitionPolicyLifecycle(
  policyId: string,
  versionId: string,
  payload: {
    action: "submit_review" | "return_to_draft" | "publish" | "archive";
    reason?: string;
  },
) {
  const response = await apiRequest<{ data: unknown }>(
    `/api/v1/policies/${encodeURIComponent(policyId)}/versions/${encodeURIComponent(versionId)}/lifecycle`,
    { method: "POST", body: JSON.stringify(payload) },
  );
  return response.data;
}

export async function validateCanonicalAst(policyId: string, versionId: string, ruleConfiguration: Record<string, unknown>) {
  const response = await apiRequest<{ data: Record<string, unknown> }>(
    `/api/v1/policies/${encodeURIComponent(policyId)}/versions/${encodeURIComponent(versionId)}/rules/validate-ast`,
    { method: "POST", body: JSON.stringify({ rule_configuration: ruleConfiguration }) },
  );
  return response.data;
}

export async function createCanonicalAstRule(
  policyId: string,
  versionId: string,
  payload: { rule_code: string; title: string; description: string; rule_configuration: Record<string, unknown>; priority: number },
) {
  const response = await apiRequest<{ data: Record<string, unknown> }>(
    `/api/v1/policies/${encodeURIComponent(policyId)}/versions/${encodeURIComponent(versionId)}/rules/ast`,
    { method: "POST", body: JSON.stringify(payload) },
  );
  return response.data;
}

export async function listPolicyClauses(policyId: string, versionId: string) {
  const response = await apiRequest<{ data: unknown[] }>(
    `/api/v1/policies/${encodeURIComponent(policyId)}/versions/${encodeURIComponent(versionId)}/clauses`,
  );
  return response.data;
}