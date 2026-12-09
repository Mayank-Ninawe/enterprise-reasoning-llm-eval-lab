import { apiRequest } from "./client";
import type { ApiCase, ApiPage, CreateCaseRequest } from "./types";

interface DataEnvelope<T> {
  data: T;
}

export interface ListCasesQuery {
  page?: number;
  pageSize?: number;
  search?: string;
  status?: ApiCase["status"];
  category?: string;
  sortBy?: "created_at" | "amount" | "merchant";
  sortDirection?: "asc" | "desc";
}

export function listCases(query: ListCasesQuery = {}, signal?: AbortSignal) {
  const params = new URLSearchParams({
    page: String(query.page ?? 1),
    page_size: String(query.pageSize ?? 100),
    sort_by: query.sortBy ?? "created_at",
    sort_direction: query.sortDirection ?? "desc",
  });
  if (query.search) params.set("search", query.search);
  if (query.status) params.set("status", query.status);
  if (query.category && query.category !== "All") params.set("category", query.category);
  return apiRequest<ApiPage<ApiCase>>(`/api/v1/cases?${params.toString()}`, {}, signal);
}

export async function getCase(caseId: string, signal?: AbortSignal) {
  const response = await apiRequest<DataEnvelope<ApiCase>>(
    `/api/v1/cases/${encodeURIComponent(caseId)}`,
    {},
    signal,
  );
  return response.data;
}

export async function createCase(payload: CreateCaseRequest) {
  const response = await apiRequest<DataEnvelope<ApiCase>>("/api/v1/cases", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return response.data;
}

export async function submitCase(caseId: string) {
  const response = await apiRequest<DataEnvelope<ApiCase>>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/submit`,
    { method: "POST" },
  );
  return response.data;
}