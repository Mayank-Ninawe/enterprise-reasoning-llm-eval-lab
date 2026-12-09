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