import { apiBlobRequest, apiRequest } from "./client";
import type { ApiDocument } from "./types";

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