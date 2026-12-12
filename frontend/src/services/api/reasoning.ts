import { apiRequest } from "./client";
import type { ApiReasoningRun } from "./types";

export async function requestReasoningRun(caseId: string, expectedCaseVersion: number, idempotencyKey: string) {
  return apiRequest<{ data: { run_id: string; status: "queued" } }>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/reasoning-runs`,
    {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify({ expected_case_version: expectedCaseVersion }),
    },
  ).then((response) => response.data);
}

export async function getReasoningRun(caseId: string, runId: string) {
  return apiRequest<{ data: ApiReasoningRun }>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/reasoning-runs/${encodeURIComponent(runId)}`,
  ).then((response) => response.data);
}

export async function getReasoningTrace(caseId: string, runId: string) {
  return apiRequest<{ data: Record<string, unknown> }>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/reasoning-runs/${encodeURIComponent(runId)}/trace`,
  ).then((response) => response.data);
}

export async function addReviewAction(caseId: string, runId: string, action: "accept" | "reject" | "request_information", rationale: string) {
  return apiRequest<{ data: Record<string, unknown> }>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/reasoning-runs/${encodeURIComponent(runId)}/review-actions`,
    {
      method: "POST",
      body: JSON.stringify({ action, rationale }),
    },
  ).then((response) => response.data);
}
