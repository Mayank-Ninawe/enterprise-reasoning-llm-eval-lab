import { ApiError } from "./errors";

const configuredMode = import.meta.env.VITE_DATA_MODE;

export const DATA_MODE = configuredMode === "api" ? "api" : "demo";
export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

interface ErrorEnvelope {
  error?: { code?: string; message?: string; request_id?: string };
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
  signal?: AbortSignal,
): Promise<T> {
  const timeoutController = new AbortController();
  const timeout = window.setTimeout(() => timeoutController.abort(), 20_000);
  const combinedSignal = signal
    ? AbortSignal.any([signal, timeoutController.signal])
    : timeoutController.signal;
  const isFormData = init.body instanceof FormData;
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      signal: combinedSignal,
    });
    if (!response.ok) {
      let payload: ErrorEnvelope = {};
      try {
        payload = (await response.json()) as ErrorEnvelope;
      } catch {
        payload = {};
      }
      const error = payload.error;
      throw new ApiError(
        error?.message ?? `The API request failed with status ${response.status}.`,
        response.status,
        error?.code ?? "HTTP_ERROR",
        error?.request_id ?? response.headers.get("X-Request-ID") ?? undefined,
      );
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The API request timed out or was cancelled.", 0, "REQUEST_ABORTED");
    }
    throw new ApiError(
      "Cannot reach the RuleTrace API. Check the backend connection and retry.",
      0,
      "NETWORK_ERROR",
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

export async function apiBlobRequest(path: string, signal?: AbortSignal): Promise<Blob> {
  const timeoutController = new AbortController();
  const timeout = window.setTimeout(() => timeoutController.abort(), 20_000);
  const combinedSignal = signal
    ? AbortSignal.any([signal, timeoutController.signal])
    : timeoutController.signal;
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      headers: { Accept: "application/octet-stream" },
      signal: combinedSignal,
    });
    if (!response.ok) {
      let payload: ErrorEnvelope = {};
      try {
        payload = (await response.json()) as ErrorEnvelope;
      } catch {
        payload = {};
      }
      const error = payload.error;
      throw new ApiError(
        error?.message ?? `The API request failed with status ${response.status}.`,
        response.status,
        error?.code ?? "HTTP_ERROR",
        error?.request_id ?? response.headers.get("X-Request-ID") ?? undefined,
      );
    }
    return await response.blob();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The download timed out or was cancelled.", 0, "REQUEST_ABORTED");
    }
    throw new ApiError("Cannot reach the RuleTrace API to download this document.", 0, "NETWORK_ERROR");
  } finally {
    window.clearTimeout(timeout);
  }
}