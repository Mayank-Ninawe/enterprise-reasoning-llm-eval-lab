import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { useAppContext } from "../app/appContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { buildDemoCaseFromWizard, formatCurrency } from "../data/demoCases";
import { createCase, submitCase } from "../services/api/cases";
import { getErrorMessage } from "../services/api/errors";
import { uploadCaseDocument } from "../services/api/documents";
import type { ApiDocument } from "../services/api/types";
import type { ClaimDetails, DocumentCategory, DocumentRecord } from "../types";
import "./pages.css";

interface StagedFile {
  id: string;
  file: File;
  category: DocumentCategory;
  fileType: DocumentRecord["fileType"];
  sizeLabel: string;
}

const ACCEPTED_EXT = new Set(["pdf", "csv", "xlsx", "xls", "png", "jpg", "jpeg"]);
const MAX_FILE_BYTES = 15 * 1024 * 1024; // 15 MB

const DOC_CATEGORIES: DocumentCategory[] = [
  "Expense Claim",
  "Invoice / Receipt",
  "Reimbursement Policy",
  "Supporting Spreadsheet",
  "Other Supporting Document",
];

const EXPENSE_CATEGORIES = [
  "Software & SaaS",
  "Travel & Accommodation",
  "Office Expenses",
  "Professional Services",
  "Hardware Purchases",
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function detectFileType(name: string): DocumentRecord["fileType"] {
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  if (ext === "csv") return "CSV";
  if (ext === "xlsx" || ext === "xls") return "XLSX";
  if (ext === "png") return "PNG";
  if (ext === "jpg" || ext === "jpeg") return "JPG";
  return "PDF";
}

export function NewAnalysisPage() {
  const navigate = useNavigate();
  const { addDemoCase, settings, notify, dataMode, refreshApiData } = useAppContext();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [dragging, setDragging] = useState(false);
  const [stagedFiles, setStagedFiles] = useState<StagedFile[]>([]);
  const [fileError, setFileError] = useState("");
  const [apiCaseId, setApiCaseId] = useState<string | null>(null);
  const [apiUploadStates, setApiUploadStates] = useState<Record<string, "uploading" | "uploaded" | "failed">>({});
  const [apiDocuments, setApiDocuments] = useState<Record<string, ApiDocument>>({});
  const [apiActionError, setApiActionError] = useState<string | null>(null);
  const [apiBusy, setApiBusy] = useState(false);

  const [claim, setClaim] = useState<ClaimDetails>({
    title: "",
    requester: "",
    department: "Operations",
    merchant: "",
    category: "Software & SaaS",
    amount: 0,
    currency: settings.defaultCurrency,
    expenseDate: new Date().toISOString().slice(0, 10),
    description: "",
  });
  const [amountInput, setAmountInput] = useState("");
  const [formErrors, setFormErrors] = useState<Partial<Record<keyof ClaimDetails, string>>>({});

  const handleFilesIncoming = (fileList: FileList | null) => {
    if (!fileList) return;
    setFileError("");
    const incoming = Array.from(fileList);
    const rejected: string[] = [];

    setStagedFiles((current) => {
      const existingNames = new Set(current.map((f) => f.file.name.toLowerCase()));
      const additions: StagedFile[] = [];

      for (const file of incoming) {
        const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
        if (!ACCEPTED_EXT.has(ext)) {
          rejected.push(`${file.name} (unsupported format)`);
          continue;
        }
        if (file.size > MAX_FILE_BYTES) {
          rejected.push(`${file.name} (exceeds 15 MB limit)`);
          continue;
        }
        if (existingNames.has(file.name.toLowerCase())) {
          rejected.push(`${file.name} (duplicate file)`);
          continue;
        }
        existingNames.add(file.name.toLowerCase());
        const fileType = detectFileType(file.name);
        additions.push({
          id: `file-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          file,
          fileType,
          sizeLabel: formatBytes(file.size),
          category:
            fileType === "CSV" || fileType === "XLSX"
              ? "Supporting Spreadsheet"
              : "Invoice / Receipt",
        });
      }

      if (rejected.length > 0) {
        setFileError(`Skipped: ${rejected.join(", ")}`);
      }
      return [...current, ...additions];
    });
  };

  const removeFile = (id: string) => {
    if (dataMode === "api" && apiUploadStates[id] === "uploaded") {
      notify("This file is already attached to the draft case.", "warning");
      return;
    }
    setStagedFiles((prev) => prev.filter((item) => item.id !== id));
    notify("File removed.", "info");
  };

  const updateFileCategory = (id: string, category: DocumentCategory) => {
    setStagedFiles((prev) =>
      prev.map((item) => (item.id === id ? { ...item, category } : item))
    );
  };

  const validateClaimForm = (): boolean => {
    const errors: Partial<Record<keyof ClaimDetails, string>> = {};
    if (!claim.title.trim()) errors.title = "Claim title is required.";
    if (!claim.requester.trim()) errors.requester = "Requester name is required.";
    if (!claim.merchant.trim()) errors.merchant = "Merchant name is required.";
    const parsedAmount = Number(amountInput);
    if (!amountInput.trim() || Number.isNaN(parsedAmount) || parsedAmount <= 0) {
      errors.amount = "Enter a valid positive claim amount.";
    }
    if (!claim.expenseDate) errors.expenseDate = "Expense date is required.";

    setFormErrors(errors);
    if (Object.keys(errors).length === 0) {
      setClaim((prev) => ({ ...prev, amount: parsedAmount }));
      return true;
    }
    return false;
  };

  const handleSubmitDemo = () => {
    if (stagedFiles.length === 0) {
      setStep(1);
      setFileError("Select at least one supporting document to continue.");
      return;
    }
    if (!validateClaimForm()) {
      setStep(2);
      return;
    }

    const parsedAmount = Number(amountInput);
    const finalClaim: ClaimDetails = { ...claim, amount: parsedAmount };
    const docRecords: DocumentRecord[] = stagedFiles.map((item) => ({
      id: item.id,
      name: item.file.name,
      fileType: item.fileType,
      sizeLabel: item.sizeLabel,
      category: item.category,
      status: "Local Demo",
    }));

    const caseId = `RT-DEMO-${String(Math.floor(1000 + Math.random() * 9000))}`;
    const newCase = buildDemoCaseFromWizard(caseId, finalClaim, docRecords);
    addDemoCase(newCase);
    notify(`Demo analysis ${caseId} created locally.`, "success");
    navigate(`/cases/${caseId}`);
  };

  const handleCreateDraftAndUpload = async () => {
    if (stagedFiles.length === 0) {
      setStep(1);
      setFileError("Select at least one supporting document before creating the case.");
      return;
    }
    if (!validateClaimForm()) {
      setStep(2);
      return;
    }

    setApiBusy(true);
    setApiActionError(null);
    try {
      let caseId = apiCaseId;
      if (!caseId) {
        const created = await createCase({
          title: claim.title.trim(),
          requester_name: claim.requester.trim(),
          merchant: claim.merchant.trim(),
          category: claim.category,
          amount: Number(amountInput).toFixed(2),
          currency: claim.currency,
          expense_date: claim.expenseDate,
          description: claim.description?.trim() || undefined,
        });
        caseId = created.id;
        setApiCaseId(caseId);
      }

      let hasFailures = false;
      for (const staged of stagedFiles) {
        if (apiUploadStates[staged.id] === "uploaded") continue;
        setApiUploadStates((current) => ({ ...current, [staged.id]: "uploading" }));
        const category =
          staged.category === "Invoice / Receipt"
            ? "invoice_receipt"
            : staged.category === "Expense Claim"
              ? "expense_claim"
              : staged.category === "Supporting Spreadsheet"
                ? "supporting_spreadsheet"
                : "other";
        try {
          const uploaded = await uploadCaseDocument(caseId, staged.file, category);
          setApiDocuments((current) => ({ ...current, [staged.id]: uploaded }));
          setApiUploadStates((current) => ({ ...current, [staged.id]: "uploaded" }));
        } catch {
          setApiUploadStates((current) => ({ ...current, [staged.id]: "failed" }));
          hasFailures = true;
        }
      }

      if (hasFailures) {
        setApiActionError("Some documents did not upload. The case remains a draft; retry the failed files to continue.");
        return;
      }
      await refreshApiData();
    } catch (error) {
      setApiActionError(getErrorMessage(error));
    } finally {
      setApiBusy(false);
    }
  };

  const handleSubmitApiCase = async () => {
    if (!apiCaseId) return;
    setApiBusy(true);
    setApiActionError(null);
    try {
      const submitted = await submitCase(apiCaseId);
      await refreshApiData();
      navigate(`/cases/${submitted.id}`);
    } catch (error) {
      setApiActionError(getErrorMessage(error));
    } finally {
      setApiBusy(false);
    }
  };

  const allApiFilesUploaded =
    dataMode === "api" &&
    apiCaseId !== null &&
    stagedFiles.length > 0 &&
    stagedFiles.every((item) => apiUploadStates[item.id] === "uploaded");

  return (
    <motion.div
      className="rt-stack-lg"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
    >
      <section className="rt-page-header" style={{ marginBottom: 0 }}>
        <div>
          <div className="rt-eyebrow">
            <span className="rt-eyebrow-line" aria-hidden="true" />
            DOCUMENT INTAKE WORKSPACE
          </div>
          <h1 className="rt-page-title">Start a new analysis</h1>
          <p className="rt-page-desc">
            Bring together a claim, its supporting documents and the policy that governs the decision.
          </p>
        </div>
        <Badge tone={dataMode === "api" ? "info" : "demo"}>
          {dataMode === "api" ? "API WORKSPACE INTAKE" : "LOCAL DEMO INTAKE"}
        </Badge>
      </section>

      {/* Stepper */}
      <div className="rt-wizard-steps" aria-label="Analysis workflow steps">
        {[
          { num: 1, label: "STEP 01", title: "Documents" },
          { num: 2, label: "STEP 02", title: "Claim Details" },
          { num: 3, label: "STEP 03", title: "Review" },
        ].map((item) => {
          const isActive = step === item.num;
          const isDone = step > item.num;
          return (
            <button
              key={item.num}
              type="button"
              className={`rt-wizard-step ${isActive ? "active" : ""} ${isDone ? "done" : ""}`}
              onClick={() => {
                if (item.num === 1) setStep(1);
                else if (item.num === 2 && stagedFiles.length > 0) setStep(2);
                else if (item.num === 3 && stagedFiles.length > 0 && validateClaimForm()) setStep(3);
              }}
              style={{ cursor: "pointer", textAlign: "left" }}
            >
              {isDone ? (
                <CheckCircle2 size={18} color="var(--rt-success-text)" />
              ) : (
                <span className="rt-kicker" style={{ color: isActive ? "var(--rt-green-800)" : undefined }}>
                  {item.label}
                </span>
              )}
              <strong style={{ fontSize: "var(--rt-text-sm)" }}>{item.title}</strong>
            </button>
          );
        })}
      </div>

      {/* Notice */}
      <div
        className="rt-card"
        style={{
          padding: "12px 16px",
          background: "var(--rt-info-bg)",
          borderColor: "var(--rt-info-border)",
          display: "flex",
          alignItems: "center",
          gap: "10px",
          fontSize: "var(--rt-text-sm)",
          color: "var(--rt-info-text)",
        }}
      >
        <AlertCircle size={17} style={{ flexShrink: 0 }} />
        <span>
          {dataMode === "api"
            ? "Files are stored locally and queued for asynchronous document extraction. Upload completion does not mean extraction is finished."
            : "Files are selected locally. Backend processing is not connected yet, and document contents are not persisted."}
        </span>
      </div>

      {dataMode === "api" && apiActionError && (
        <div role="alert" className="rt-card" style={{ color: "var(--rt-error-text)", borderColor: "var(--rt-error-border)" }}>
          {apiActionError}
        </div>
      )}

      {step === 1 && (
        <Card className="rt-stack-md">
          <div>
            <h2 style={{ margin: "0 0 4px", fontSize: "var(--rt-text-card)" }}>
              Select supporting documents
            </h2>
            <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
              Supported formats: PDF, CSV, XLSX, XLS, PNG, JPG, JPEG (up to 15 MB per file).
            </p>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.csv,.xlsx,.xls,.png,.jpg,.jpeg"
            className="visually-hidden"
            onChange={(e) => {
              handleFilesIncoming(e.target.files);
              e.currentTarget.value = "";
            }}
          />

          <button
            type="button"
            className={`rt-dropzone ${dragging ? "dragging" : ""}`}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              handleFilesIncoming(e.dataTransfer.files);
            }}
          >
            <div className="rt-dropzone-icon">
              <UploadCloud size={22} />
            </div>
            <strong style={{ fontSize: "var(--rt-text-base)" }}>
              Drop claim documents here or browse files
            </strong>
            <span style={{ fontSize: "var(--rt-text-sm)", color: "var(--rt-text-muted)" }}>
              Include the expense claim, vendor invoice/receipt, and applicable policy if available
            </span>
          </button>

          {fileError && (
            <div role="alert" style={{ color: "var(--rt-error-text)", fontSize: "var(--rt-text-sm)", fontWeight: 500 }}>
              {fileError}
            </div>
          )}

          {stagedFiles.length > 0 && (
            <div className="rt-stack-sm">
              <div className="rt-row-between">
                <strong style={{ fontSize: "var(--rt-text-sm)" }}>
                  Selected files ({stagedFiles.length})
                </strong>
              </div>

              {stagedFiles.map((item) => {
                const Icon =
                  item.fileType === "CSV" || item.fileType === "XLSX"
                    ? FileSpreadsheet
                    : item.fileType === "PNG" || item.fileType === "JPG"
                      ? ImageIcon
                      : FileText;

                return (
                  <div
                    key={item.id}
                    className="rt-card"
                    style={{
                      padding: "12px 14px",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: "12px",
                      flexWrap: "wrap",
                    }}
                  >
                    <div className="rt-row" style={{ minWidth: "200px", flex: 1 }}>
                      <Icon size={18} color="var(--rt-green-700)" />
                      <div>
                        <div style={{ fontSize: "var(--rt-text-sm)", fontWeight: 600 }}>
                          {item.file.name}
                        </div>
                        <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                          {item.fileType} · {item.sizeLabel} · {dataMode === "api" ? "Selected" : "Local Demo"}
                        </div>
                      </div>
                    </div>

                    <div className="rt-row">
                      <select
                        className="rt-select"
                        aria-label={`Document category for ${item.file.name}`}
                        value={item.category}
                        disabled={dataMode === "api" && apiUploadStates[item.id] === "uploaded"}
                        onChange={(e) =>
                          updateFileCategory(item.id, e.target.value as DocumentCategory)
                        }
                        style={{ width: "200px", minHeight: "36px" }}
                      >
                        {DOC_CATEGORIES.map((cat) => (
                          <option key={cat} value={cat}>
                            {cat}
                          </option>
                        ))}
                      </select>

                      <button
                        type="button"
                        className="rt-icon-btn"
                        aria-label={`Remove ${item.file.name}`}
                        onClick={() => removeFile(item.id)}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="rt-row-between" style={{ paddingTop: "8px" }}>
            <Button variant="secondary" onClick={() => navigate("/cases")}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                if (stagedFiles.length === 0) {
                  setFileError("Select at least one document before proceeding to claim details.");
                  return;
                }
                setStep(2);
              }}
            >
              Continue to Claim Details <ArrowRight size={16} />
            </Button>
          </div>
        </Card>
      )}

      {step === 2 && (
        <Card className="rt-stack-md">
          <div>
            <h2 style={{ margin: "0 0 4px", fontSize: "var(--rt-text-card)" }}>
              Claim details
            </h2>
            <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
              {dataMode === "api" ? "Enter claim metadata for the persisted draft case." : "Enter metadata for the demonstration case record."}
            </p>
          </div>

          <div className="rt-form-grid">
            <div className="rt-field">
              <label className="rt-label" htmlFor="claim-title">
                Claim title <span className="rt-required">*</span>
              </label>
              <input
                id="claim-title"
                className="rt-input"
                placeholder="e.g., Q4 Cloud Observability Renewal"
                value={claim.title}
                aria-invalid={Boolean(formErrors.title)}
                onChange={(e) => setClaim({ ...claim, title: e.target.value })}
              />
              {formErrors.title && <span className="rt-field-error">{formErrors.title}</span>}
            </div>

            <div className="rt-field">
              <label className="rt-label" htmlFor="claim-requester">
                Employee / requester <span className="rt-required">*</span>
              </label>
              <input
                id="claim-requester"
                className="rt-input"
                placeholder="e.g., Aarav Mehta"
                value={claim.requester}
                aria-invalid={Boolean(formErrors.requester)}
                onChange={(e) => setClaim({ ...claim, requester: e.target.value })}
              />
              {formErrors.requester && <span className="rt-field-error">{formErrors.requester}</span>}
            </div>

            <div className="rt-field">
              <label className="rt-label" htmlFor="claim-merchant">
                Merchant <span className="rt-required">*</span>
              </label>
              <input
                id="claim-merchant"
                className="rt-input"
                placeholder="e.g., Northstar Systems"
                value={claim.merchant}
                aria-invalid={Boolean(formErrors.merchant)}
                onChange={(e) => setClaim({ ...claim, merchant: e.target.value })}
              />
              {formErrors.merchant && <span className="rt-field-error">{formErrors.merchant}</span>}
            </div>

            <div className="rt-field">
              <label className="rt-label" htmlFor="claim-category">
                Expense category <span className="rt-required">*</span>
              </label>
              <select
                id="claim-category"
                className="rt-select"
                value={claim.category}
                onChange={(e) => setClaim({ ...claim, category: e.target.value })}
              >
                {EXPENSE_CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div className="rt-field">
              <label className="rt-label" htmlFor="claim-amount">
                Claimed amount <span className="rt-required">*</span>
              </label>
              <input
                id="claim-amount"
                type="number"
                min="1"
                step="any"
                className="rt-input"
                placeholder="24500"
                value={amountInput}
                aria-invalid={Boolean(formErrors.amount)}
                onChange={(e) => setAmountInput(e.target.value)}
              />
              {formErrors.amount && <span className="rt-field-error">{formErrors.amount}</span>}
            </div>

            <div className="rt-field">
              <label className="rt-label" htmlFor="claim-currency">
                Currency
              </label>
              <select
                id="claim-currency"
                className="rt-select"
                value={claim.currency}
                onChange={(e) =>
                  setClaim({ ...claim, currency: e.target.value as ClaimDetails["currency"] })
                }
              >
                <option value="INR">INR (₹)</option>
                <option value="USD">USD ($)</option>
                <option value="EUR">EUR (€)</option>
              </select>
            </div>

            <div className="rt-field">
              <label className="rt-label" htmlFor="claim-date">
                Expense date <span className="rt-required">*</span>
              </label>
              <input
                id="claim-date"
                type="date"
                className="rt-input"
                value={claim.expenseDate}
                aria-invalid={Boolean(formErrors.expenseDate)}
                onChange={(e) => setClaim({ ...claim, expenseDate: e.target.value })}
              />
              {formErrors.expenseDate && (
                <span className="rt-field-error">{formErrors.expenseDate}</span>
              )}
            </div>
          </div>

          <div className="rt-field">
            <label className="rt-label" htmlFor="claim-desc">
              Optional description
            </label>
            <textarea
              id="claim-desc"
              className="rt-textarea"
              placeholder="Business justification or context for reviewers..."
              value={claim.description}
              onChange={(e) => setClaim({ ...claim, description: e.target.value })}
            />
          </div>

          <div className="rt-row-between" style={{ paddingTop: "8px" }}>
            <Button variant="secondary" onClick={() => setStep(1)}>
              <ArrowLeft size={16} /> Back to Documents
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                if (validateClaimForm()) setStep(3);
              }}
            >
              Review Analysis <ArrowRight size={16} />
            </Button>
          </div>
        </Card>
      )}

      {step === 3 && (
        <Card className="rt-stack-md">
          <div>
            <h2 style={{ margin: "0 0 4px", fontSize: "var(--rt-text-card)" }}>
              {dataMode === "api" ? "Review and create case" : "Review and create demo analysis"}
            </h2>
            <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
              {dataMode === "api"
                ? "Create a persisted draft, upload each selected document, then submit the case for review."
                : "Confirm the staged documents and claim metadata before creating a local demonstration case."}
            </p>
          </div>

          <div className="rt-two-col-equal">
            <div className="rt-card" style={{ padding: "16px", background: "var(--rt-bg-muted)" }}>
              <div className="rt-kicker" style={{ marginBottom: "10px" }}>
                CLAIM SUMMARY
              </div>
              <div className="rt-stack-xs" style={{ fontSize: "var(--rt-text-sm)" }}>
                <div><strong>Title:</strong> {claim.title}</div>
                <div><strong>Requester:</strong> {claim.requester}</div>
                <div><strong>Merchant:</strong> {claim.merchant}</div>
                <div><strong>Category:</strong> {claim.category}</div>
                <div>
                  <strong>Amount:</strong>{" "}
                  {formatCurrency(Number(amountInput) || 0, claim.currency)}
                </div>
                <div><strong>Date:</strong> {claim.expenseDate}</div>
              </div>
            </div>

            <div className="rt-card" style={{ padding: "16px", background: "var(--rt-bg-muted)" }}>
              <div className="rt-kicker" style={{ marginBottom: "10px" }}>
                STAGED DOCUMENTS ({stagedFiles.length})
              </div>
              <div className="rt-stack-xs" style={{ fontSize: "var(--rt-text-sm)" }}>
                {stagedFiles.map((f) => (
                  <div key={f.id} className="rt-row-between">
                    <span>{f.file.name}</span>
                    <span className="rt-row">
                      <Badge tone="neutral">{f.category}</Badge>
                      {dataMode === "api" && apiUploadStates[f.id] && (
                        <Badge tone={apiUploadStates[f.id] === "uploaded" ? "success" : apiUploadStates[f.id] === "failed" ? "error" : "info"}>
                          {apiUploadStates[f.id]}
                        </Badge>
                      )}
                    </span>
                    {dataMode === "api" && apiDocuments[f.id] && (
                      <span className="rt-page-desc" style={{ display: "block", marginTop: "4px" }}>
                        Document ID: {apiDocuments[f.id].id} · Processing: {apiDocuments[f.id].processing_status ?? "queued"}
                      </span>
                    )}
                  </div>
                ))}
              </div>
              {dataMode === "api" && Object.keys(apiDocuments).length > 0 && (
                <p className="rt-page-desc" style={{ marginBottom: 0 }}>
                  Extraction runs asynchronously in the document worker; refresh the case detail to see results.
                </p>
              )}
            </div>
          </div>

          <div className="rt-row-between" style={{ paddingTop: "8px", flexWrap: "wrap" }}>
            <div className="rt-row">
              <Button variant="secondary" onClick={() => setStep(1)}>
                <ArrowLeft size={16} /> Back
              </Button>
              <Button variant="ghost" onClick={() => setStep(2)}>
                Edit Details
              </Button>
            </div>
            {dataMode === "api" ? (
              allApiFilesUploaded ? (
                <Button variant="primary" disabled={apiBusy} onClick={handleSubmitApiCase}>
                  Submit Case <ArrowRight size={16} />
                </Button>
              ) : (
                <Button variant="primary" disabled={apiBusy} onClick={handleCreateDraftAndUpload}>
                  {apiBusy ? "Saving…" : apiCaseId ? "Retry Failed Uploads" : "Create Draft & Upload"}
                  <ArrowRight size={16} />
                </Button>
              )
            ) : (
              <Button variant="primary" onClick={handleSubmitDemo}>
                Create Demo Analysis <ArrowRight size={16} />
              </Button>
            )}
          </div>
        </Card>
      )}
    </motion.div>
  );
}
