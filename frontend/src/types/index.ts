export type ReasoningStageKey =
  | "documents"
  | "facts"
  | "policy"
  | "calculation"
  | "verification"
  | "decision";

export type CaseStatus =
  | "draft"
  | "submitted"
  | "awaiting_analysis"
  | "Approved (Sample)"
  | "Needs Review"
  | "In Progress"
  | "Insufficient Evidence";

export type DecisionOutcome =
  | "Eligible under supplied rules"
  | "Needs Human Review"
  | "Insufficient Evidence"
  | "Not Eligible under supplied rules";

export type DocumentCategory =
  | "Expense Claim"
  | "Invoice / Receipt"
  | "Reimbursement Policy"
  | "Supporting Spreadsheet"
  | "Other Supporting Document";

export interface DocumentRecord {
  id: string;
  name: string;
  fileType: "PDF" | "CSV" | "XLSX" | "PNG" | "JPG";
  sizeLabel: string;
  category: DocumentCategory;
  status: "Local Demo" | "Indexed (Sample)" | "Missing";
  notes?: string;
}

export interface ClaimDetails {
  title: string;
  requester: string;
  department: string;
  merchant: string;
  category: string;
  amount: number;
  currency: "INR" | "USD" | "EUR";
  expenseDate: string;
  description?: string;
}

export interface ExtractedFact {
  id: string;
  label: string;
  value: string;
  sourceDocumentId: string;
  sourceDocumentName: string;
  confidenceLabel: string;
  isSample: true;
}

export interface EvidenceReference {
  id: string;
  sourceDocumentId: string;
  sourceDocumentName: string;
  sectionLabel: string;
  excerpt: string;
  supportReason: string;
  policyRuleId: string;
  policyRuleTitle: string;
  isIllustrative: true;
}

export interface CalculationResult {
  ruleLimit: number;
  claimedAmount: number;
  remainingHeadroom: number;
  currency: "INR" | "USD" | "EUR";
  formulaText: string;
  passed: boolean;
  note: string;
}

export interface ReasoningStep {
  stage: ReasoningStageKey;
  order: number;
  label: string;
  shortSummary: string;
  resultHeadline: string;
  explanation: string;
  evidenceRefLabel: string;
  verificationState: "Sample" | "Verified (Sample)" | "Pending" | "Unavailable";
}

export interface DecisionResult {
  outcome: DecisionOutcome;
  summary: string;
  humanReviewRequired: boolean;
  missingEvidence: string[];
  warnings: string[];
  confidenceDisplay: string;
  isDemonstration: true;
}

export interface CaseRecord {
  id: string;
  merchant: string;
  requester: string;
  category: string;
  submittedDate: string;
  submittedRelative: string;
  lastUpdated: string;
  amount: number;
  currency: "INR" | "USD" | "EUR";
  status: CaseStatus;
  confidence: string;
  isUserCreatedDemo?: boolean;
  claimDetails: ClaimDetails;
  documents: DocumentRecord[];
  extractedFacts: ExtractedFact[];
  evidenceReferences: EvidenceReference[];
  matchedPolicyId: string;
  matchedPolicyName: string;
  matchedRuleTitle: string;
  calculation: CalculationResult;
  reasoningSteps: ReasoningStep[];
  decision: DecisionResult;
}

export interface PolicyRule {
  id: string;
  title: string;
  condition: string;
  limitText: string;
  limitAmount?: number;
  requiredEvidence: string[];
  exceptions: string;
}

export interface PolicyVersion {
  version: string;
  effectiveDate: string;
  summary: string;
  author: string;
}

export interface PolicyRecord {
  id: string;
  name: string;
  category: string;
  version: string;
  effectiveDate: string;
  lastUpdated: string;
  status: "Illustrative" | "Draft (Local)";
  overview: string;
  rules: PolicyRule[];
  versions: PolicyVersion[];
}

export interface EvaluationMetric {
  key:
    | "exactMatchAccuracy"
    | "evidenceCorrectness"
    | "numericalAccuracy"
    | "abstentionAccuracy"
    | "toolExecutionSuccess"
    | "averageLatencyMs";
  label: string;
  unit: "%" | "ms";
  definition: string;
  higherIsBetter: boolean;
}

export interface ExperimentRecord {
  id: string;
  groupCode: "A" | "B" | "C" | "D";
  name: string;
  shortName: string;
  status: "Planned" | "Illustrative Benchmark";
  description: string;
  modelRefId: string;
  metrics: {
    exactMatchAccuracy: number | null;
    evidenceCorrectness: number | null;
    numericalAccuracy: number | null;
    abstentionAccuracy: number | null;
    toolExecutionSuccess: number | null;
    averageLatencyMs: number | null;
  };
  notes: string;
}

export interface ModelConfiguration {
  id: string;
  name: string;
  purpose: string;
  modelFamily: string;
  implementationState:
    | "Not Connected"
    | "Demo Configuration"
    | "Planned"
    | "Available for Evaluation";
  supportedWorkflow: string;
  experimentRefId: string;
  experimentRefLabel: string;
  architecture: string;
  inferenceApproach: string;
  retrievalConfig: string;
  fineTuningMethod: string;
  evaluationMetricsSummary: string;
  limitations: string[];
}

export interface NotificationRecord {
  id: string;
  title: string;
  description: string;
  timestampLabel: string;
  read: boolean;
  targetRoute?: string;
}

export interface WorkspaceSettings {
  workspaceName: string;
  defaultCurrency: "INR" | "USD" | "EUR";
  compactTables: boolean;
  showIllustrativeBadges: boolean;
  prefer2DConstellation: boolean;
  notifyOnDemoCreation: boolean;
  notifyOnPolicyUpdates: boolean;
  localPersistenceEnabled: boolean;
}

export type ToastTone = "success" | "info" | "warning" | "error";

export interface ToastMessage {
  id: string;
  message: string;
  tone: ToastTone;
}
