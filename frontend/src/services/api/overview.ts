import { apiRequest } from "./client";
import type { ApiOverview } from "./types";

export async function getOverview(signal?: AbortSignal) {
  const response = await apiRequest<{ data: ApiOverview }>("/api/v1/overview", {}, signal);
  return response.data;
}