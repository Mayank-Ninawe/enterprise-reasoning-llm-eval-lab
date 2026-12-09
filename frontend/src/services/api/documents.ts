import { apiBlobRequest, apiRequest } from "./client";
import type {
  ApiDocument,
  ApiExtractionResponse,
  ApiProcessingState,
  ApiProcessingStatusResponse,
} from "./types";

interface DataEnvelope<T> {
  data: T;
}

export async function uploadCaseDocument(
  caseId: string,
  file: File,
  category: string,
): Promise<ApiDocument> {
  const body = new FormData();
  body.append("file", file);
  body.append("category", category);
  const response = await apiRequest<DataEnvelope<ApiDocument>>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/documents`,
    { method: "POST", body },
  );
  return response.data;
}

export async function downloadDocument(documentId: string, filename: string): Promise<void> {
  const blob = await apiBlobRequest(
    `/api/v1/documents/${encodeURIComponent(documentId)}/download`,
  );
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function getDocumentProcessingStatus(
  documentId: string,
  signal?: AbortSignal,
): Promise<ApiProcessingStatusResponse> {
  const response = await apiRequest<DataEnvelope<ApiProcessingStatusResponse>>(
    `/api/v1/documents/${encodeURIComponent(documentId)}/processing`,
    {},
    signal,
  );
  return response.data;
}

export async function getDocumentExtraction(
  documentId: string,
  signal?: AbortSignal,
): Promise<ApiExtractionResponse> {
  const response = await apiRequest<DataEnvelope<ApiExtractionResponse>>(
    `/api/v1/documents/${encodeURIComponent(documentId)}/extraction`,
    {},
    signal,
  );
  return response.data;
}

export async function requestDocumentProcessing(
  documentId: string,
  options: { retryFailed?: boolean; reprocess?: boolean } = {},
): Promise<{ document_id: string; job_id: string; status: ApiProcessingState }> {
  const response = await apiRequest<
    DataEnvelope<{ document_id: string; job_id: string; status: ApiProcessingState }>
  >(`/api/v1/documents/${encodeURIComponent(documentId)}/process`, {
    method: "POST",
    body: JSON.stringify({
      retry_failed: options.retryFailed ?? false,
      reprocess: options.reprocess ?? false,
    }),
  });
  return response.data;
}