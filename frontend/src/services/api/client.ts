import { ApiError } from "./errors";
import { firebaseAuth } from "../firebase";

const configuredMode = import.meta.env.VITE_DATA_MODE;
export const DATA_MODE = configuredMode === "api" ? "api" : "demo";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

interface ErrorEnvelope {
  error?: { code?: string; message?: string; request_id?: string };
}

async function createRequestHeaders(
  initialHeaders?: HeadersInit,
  accept = "application/json",
): Promise<Headers> {
  const headers = new Headers(initialHeaders);
  headers.set("Accept", accept);

  if (DATA_MODE === "api") {
    const user = firebaseAuth?.currentUser;

    if (!user) {
      throw new ApiError(
        "Sign in is required to access the RuleTrace API.",
        401,
        "AUTHENTICATION_REQUIRED",
      );
    }

    try {
      const token = await user.getIdToken();
      headers.set("Authorization", `Bearer ${token}`);
    } catch {
      throw new ApiError(
        "Your authentication session could not be refreshed. Sign in again.",
        401,
        "AUTHENTICATION_REQUIRED",
      );
    }
  }

  return headers;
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

  try {
    const headers = await createRequestHeaders(init.headers);
    const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;

    if (init.body && !isFormData && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }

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
      throw new ApiError(
        "The API request timed out or was cancelled.",
        0,
        "REQUEST_ABORTED",
      );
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

export async function apiBlobRequest(
  path: string,
  signal?: AbortSignal,
): Promise<Blob> {
  const timeoutController = new AbortController();
  const timeout = window.setTimeout(() => timeoutController.abort(), 20_000);
  const combinedSignal = signal
    ? AbortSignal.any([signal, timeoutController.signal])
    : timeoutController.signal;

  try {
    const headers = await createRequestHeaders(
      undefined,
      "application/octet-stream",
    );

    const response = await fetch(`${API_BASE_URL}${path}`, {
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

    return await response.blob();
  } catch (error) {
    if (error instanceof ApiError) throw error;

    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError(
        "The download timed out or was cancelled.",
        0,
        "REQUEST_ABORTED",
      );
    }

    throw new ApiError(
      "Cannot reach the RuleTrace API to download this document.",
      0,
      "NETWORK_ERROR",
    );
  } finally {
    window.clearTimeout(timeout);
  }
}
