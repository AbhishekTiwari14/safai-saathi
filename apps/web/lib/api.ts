export type Stage =
  | "NEW"
  | "WAITING"
  | "FIELD"
  | "REVIEW"
  | "RESOLVED"
  | "REJECTED";

export type UrgencyBucket = "OVERDUE" | "DUE_SOON" | "NORMAL" | "CLOSED";

export type CompletionStatus = "complete" | "partial" | "unknown";

export type RejectReasonCode =
  | "OUT_OF_SCOPE"
  | "UNVERIFIABLE_LOCATION"
  | "DUPLICATE_CONFIRMED"
  | "OTHER";

export interface WorkspaceSummary {
  id: string;
  label: string;
}

export interface MeProfile {
  userId: string;
  displayName: string;
  role: "inspector" | "field" | string;
  workspace: WorkspaceSummary;
}

export interface CaseSummary {
  id: string;
  docket: string;
  locality: string | null;
  landmark: string | null;
  issue: string;
  source: string;
  residentName: string;
  stage: Stage;
  urgency: UrgencyBucket;
  remainingSeconds: number;
  receivedAt: string;
  dueAt: string;
  version: number;
  feedback: string;
  reopenedCount: number;
  possibleDuplicateDocket: string | null;
}

export interface CaseDetailComplaint extends CaseSummary {
  originalText: string;
  updatedAt: string;
}

export interface CaseCounts {
  openTotal: number;
  overdue: number;
  dueSoon: number;
  newCount: number;
  waitingCount: number;
  fieldCount: number;
  reviewCount: number;
  resolvedCount: number;
  rejectedCount: number;
}

export interface CaseListResponse {
  serverTime: string;
  counts: CaseCounts;
  items: CaseSummary[];
}

export interface ReportItem {
  id: string;
  attempt: number;
  originalNote: string;
  confirmedSummary: string;
  completion: CompletionStatus | string;
  remainingWork: string | null;
  evidenceId: string | null;
  submittedBy: string;
  submittedAt: string;
}

export interface EventItem {
  id: string;
  seq: number;
  actorId: string;
  actorName: string;
  action: string;
  fromStage: string | null;
  toStage: string;
  reason: string | null;
  reportId: string | null;
  aiRunId: string | null;
  details: Record<string, unknown>;
  createdAt: string;
}

export interface CaseDetailResponse {
  complaint: CaseDetailComplaint;
  reports: ReportItem[];
  events: EventItem[];
  allowedActions: string[];
}

export interface EvidenceOut {
  id: string;
  complaintId: string;
  kind: string;
  mediaType: string;
  byteCount: number;
  sha256: string;
  createdAt: string;
}

export type CaseActionBody =
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "VERIFY";
      payload: { locality: string; landmark: string; issue: string };
    }
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "REQUEST_INFO";
      payload: { reason: string };
    }
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "ADD_INFO";
      payload: {
        additionalInfo: string;
        locality?: string | null;
        landmark?: string | null;
      };
    }
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "SUBMIT_REPORT";
      payload: {
        originalNote: string;
        confirmedSummary: string;
        completion: CompletionStatus;
        remainingWork?: string | null;
        evidenceId: string;
      };
    }
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "RETURN";
      payload: { reason: string; nextAction: string };
    }
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "APPROVE";
      payload: { confirmedComplete: boolean; resolutionMessage: string };
    }
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "REJECT";
      payload: { reasonCode: RejectReasonCode; explanation: string };
    }
  | {
      requestId: string;
      expectedVersion: number;
      aiRunId?: string | null;
      overrideReason?: string | null;
      action: "REOPEN";
      payload: { reason: string; disputedFeedback: string };
    };

export type AssistTask = "intake" | "field" | "review";
export type AssistStatus =
  | "ok"
  | "abstained"
  | "error"
  | "timeout"
  | "quota"
  | "disabled";

export interface SourceQuote {
  source: string;
  quote: string;
}

export interface IntakeAssistResult {
  locality: string | null;
  landmark: string | null;
  issue: string | null;
  durationDays: number | null;
  missingFields: string[];
  possibleRelatedId: string | null;
  uncertain: boolean;
  evidenceQuotes: SourceQuote[];
}

export interface FieldAssistResult {
  summary: string;
  completion: CompletionStatus;
  workDone: string | null;
  remainingWork: string | null;
  suggestedNextAction: string | null;
  missingOrUncertain: string[];
  fieldQuotes: string[];
}

export interface ReviewAssistResult {
  hasConcern: boolean;
  route: "concern" | "insufficient_evidence" | "no_concern";
  reportedCompletion: CompletionStatus;
  visualObservation: string | null;
  photoVisibility: "unavailable" | "limited" | "relevant";
  remainingWork: string | null;
  locationUncertainty: string | null;
  contradictions: string[];
  evidenceLimitations: string[];
  quotes: SourceQuote[];
  citizenMessageDraft: string | null;
}

export interface IntakeCandidate {
  id: string;
  docket: string;
  locality: string | null;
  landmark: string | null;
  snippet: string;
}

export interface AssistResponse {
  aiRunId: string | null;
  task: AssistTask;
  status: AssistStatus;
  cached: boolean;
  model: string;
  promptVersion: string;
  caseVersion: number;
  inputHash: string;
  latencyMs: number | null;
  inputTokens: number | null;
  outputTokens: number | null;
  graphTrace: string[];
  candidates: IntakeCandidate[];
  result: IntakeAssistResult | FieldAssistResult | ReviewAssistResult | null;
  message: string;
}

export interface ActionResponse {
  complaint: CaseDetailComplaint;
  event: EventItem;
  replayed: boolean;
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string) {
    super(code);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000")
    .trim()
    .replace(/\/+$/, "");
}

async function parseErrorResponse(response: Response): Promise<never> {
  let code = `http_${response.status}`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail) {
      code = body.detail;
    }
  } catch {
    // Ignore non-JSON error responses.
  }
  throw new ApiError(response.status, code);
}

async function requestJson<T>(
  path: string,
  accessToken: string,
  init?: RequestInit,
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${accessToken}`,
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "backend_unavailable");
  }

  if (!response.ok) {
    return parseErrorResponse(response);
  }
  return (await response.json()) as T;
}

export async function fetchMe(
  accessToken: string,
  signal?: AbortSignal,
): Promise<MeProfile> {
  return requestJson<MeProfile>("/v1/me", accessToken, { method: "GET", signal });
}

export async function fetchCases(
  accessToken: string,
  params: { q?: string; stage?: string; urgency?: string },
  signal?: AbortSignal,
): Promise<CaseListResponse> {
  const search = new URLSearchParams();
  if (params.stage) {
    search.set("stage", params.stage);
  }
  if (params.q && params.q.trim()) {
    search.set("q", params.q.trim());
  }
  if (params.urgency) {
    search.set("urgency", params.urgency);
  }
  const qs = search.toString();
  return requestJson<CaseListResponse>(
    `/v1/cases${qs ? `?${qs}` : ""}`,
    accessToken,
    { method: "GET", signal },
  );
}

export async function fetchCaseDetail(
  accessToken: string,
  caseId: string,
  signal?: AbortSignal,
): Promise<CaseDetailResponse> {
  return requestJson<CaseDetailResponse>(`/v1/cases/${caseId}`, accessToken, {
    method: "GET",
    signal,
  });
}

export async function postCaseAction(
  accessToken: string,
  caseId: string,
  body: CaseActionBody,
): Promise<ActionResponse> {
  return requestJson<ActionResponse>(`/v1/cases/${caseId}/actions`, accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function postCaseAssist(
  accessToken: string,
  caseId: string,
  body: {
    task: AssistTask;
    expectedVersion: number;
    draftNote?: string;
    additionalInfo?: string;
  },
): Promise<AssistResponse> {
  return requestJson<AssistResponse>(`/v1/cases/${caseId}/assist`, accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function uploadEvidence(
  accessToken: string,
  caseId: string,
  file: File,
  kind: "field" | "intake" = "field",
): Promise<EvidenceOut> {
  const baseUrl = getApiBaseUrl();
  const formData = new FormData();
  formData.append("file", file);
  formData.append("kind", kind);

  let response: Response;
  try {
    response = await fetch(`${baseUrl}/v1/cases/${caseId}/evidence`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
      body: formData,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "backend_unavailable");
  }
  if (!response.ok) {
    return parseErrorResponse(response);
  }
  return (await response.json()) as EvidenceOut;
}

export async function fetchEvidenceBlob(
  accessToken: string,
  caseId: string,
  evidenceId: string,
  signal?: AbortSignal,
): Promise<Blob> {
  const baseUrl = getApiBaseUrl();
  let response: Response;
  try {
    response = await fetch(
      `${baseUrl}/v1/cases/${caseId}/evidence/${evidenceId}`,
      {
        method: "GET",
        headers: { Authorization: `Bearer ${accessToken}` },
        cache: "no-store",
        signal,
      },
    );
  } catch {
    throw new ApiError(0, "backend_unavailable");
  }
  if (!response.ok) {
    return parseErrorResponse(response);
  }
  return response.blob();
}

export async function createDemoCase(
  accessToken: string,
  scenario: "temple_lane" | "overdue" | "missing_location" = "temple_lane",
): Promise<CaseDetailComplaint> {
  return requestJson<CaseDetailComplaint>("/v1/demo/cases", accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario }),
  });
}

export function formatRoleLabel(role: string): string {
  if (role === "inspector") {
    return "सफाई निरीक्षक";
  }
  if (role === "field") {
    return "फील्ड कर्मी";
  }
  return role;
}

export function formatStageLabel(stage: string): string {
  const labels: Record<string, string> = {
    NEW: "नया (जाँच बाकी)",
    WAITING: "जानकारी प्रतीक्षित",
    FIELD: "फील्ड में",
    REVIEW: "समीक्षा में",
    RESOLVED: "निस्तारित",
    REJECTED: "अस्वीकृत",
  };
  return labels[stage] ?? stage;
}

export function formatCompletionLabel(completion: string): string {
  if (completion === "complete") {
    return "पूरा हुआ";
  }
  if (completion === "partial") {
    return "आंशिक पूरा (कुछ बाकी)";
  }
  if (completion === "unknown") {
    return "नहीं हुआ / अस्पष्ट";
  }
  return completion;
}

export function formatFeedbackLabel(feedback: string): string {
  const labels: Record<string, string> = {
    NONE: "कोई प्रतिक्रिया नहीं",
    PENDING: "नागरिक पुष्टि लंबित",
    CONFIRMED: "नागरिक ने पुष्टि की",
    DISPUTED: "नागरिक असहमत — पुनः खोली गई",
  };
  return labels[feedback] ?? feedback;
}

export function formatActionLabel(action: string): string {
  const labels: Record<string, string> = {
    CREATED: "शिकायत दर्ज",
    VERIFY: "जाँच कर फील्ड पर भेजा",
    REQUEST_INFO: "अतिरिक्त जानकारी माँगी",
    ADD_INFO: "अतिरिक्त जानकारी जोड़ी",
    SUBMIT_REPORT: "फील्ड रिपोर्ट भेजी",
    RETURN: "पुनः कार्य के लिए लौटाया",
    APPROVE: "निस्तारण स्वीकृत किया",
    REJECT: "शिकायत अस्वीकार की",
    REOPEN: "शिकायत फिर से खोली",
  };
  return labels[action] ?? action;
}

export function formatRejectReasonLabel(code: RejectReasonCode): string {
  const labels: Record<RejectReasonCode, string> = {
    OUT_OF_SCOPE: "नगर निगम कार्यक्षेत्र से बाहर",
    UNVERIFIABLE_LOCATION: "जानकारी के बाद भी स्थान अस्पष्ट",
    DUPLICATE_CONFIRMED: "पुष्ट दोहरी शिकायत",
    OTHER: "अन्य कारण",
  };
  return labels[code];
}

export function formatRemainingTimeHindi(
  urgency: UrgencyBucket,
  remainingSeconds: number,
  stage: Stage,
): string {
  if (stage === "RESOLVED" || stage === "REJECTED" || urgency === "CLOSED") {
    return formatStageLabel(stage);
  }
  const absMins = Math.max(1, Math.round(Math.abs(remainingSeconds) / 60));
  const hours = Math.floor(absMins / 60);
  const mins = absMins % 60;
  const durationText =
    hours > 0
      ? mins > 0
        ? `${hours} घंटे ${mins} मिनट`
        : `${hours} घंटे`
      : `${mins} मिनट`;

  if (remainingSeconds <= 0 || urgency === "OVERDUE") {
    return `${durationText} देरी से`;
  }
  return `${durationText} बाकी`;
}

export function formatIstDateTime(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) {
    return iso;
  }
  const formatted = new Intl.DateTimeFormat("hi-IN-u-nu-latn", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(dt);
  return `${formatted} IST`;
}

export function mapLoginErrorToHindi(message: string): string {
  const lower = message.toLowerCase();
  if (lower.includes("missing_public_supabase_config")) {
    return "लॉगिन सेवा का सेटअप अधूरा है। व्यवस्थापक से संपर्क करें।";
  }
  if (
    lower.includes("invalid login credentials") ||
    lower.includes("invalid_credentials") ||
    lower.includes("email not confirmed")
  ) {
    return "ईमेल या पासवर्ड गलत है। कृपया दोबारा जाँचें।";
  }
  if (lower.includes("rate limit") || lower.includes("too many")) {
    return "बहुत अधिक प्रयास हुए हैं। कृपया एक मिनट बाद फिर प्रयास करें।";
  }
  return "लॉगिन सेवा से संपर्क नहीं हो पा रहा है। कृपया थोड़ी देर बाद प्रयास करें।";
}

export function mapApiErrorToHindi(error: unknown): {
  message: string;
  needsLogin: boolean;
  retryable: boolean;
  conflict: boolean;
} {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return {
        message: "आपका सत्र समाप्त हो गया है। कृपया फिर से लॉगिन करें।",
        needsLogin: true,
        retryable: false,
        conflict: false,
      };
    }
    if (error.status === 403) {
      return {
        message: "इस खाते के लिए यह कार्रवाई या कार्यक्षेत्र अनुमत नहीं है।",
        needsLogin: false,
        retryable: false,
        conflict: false,
      };
    }
    if (error.status === 404) {
      return {
        message: "यह शिकायत आपके कार्यक्षेत्र में नहीं मिली।",
        needsLogin: false,
        retryable: false,
        conflict: false,
      };
    }
    if (error.status === 409) {
      if (error.code === "demo_clone_limit_reached") {
        return {
          message: "अभ्यास के लिए अधिकतम नए केस पहले से जुड़े हुए हैं।",
          needsLogin: false,
          retryable: false,
          conflict: false,
        };
      }
      return {
        message:
          "यह शिकायत किसी अन्य कार्रवाई से अपडेट हो चुकी है। नया विवरण लोड कर दिया गया है—कृपया दोबारा जाँच कर पुष्टि करें।",
        needsLogin: false,
        retryable: false,
        conflict: true,
      };
    }
    if (error.status === 422) {
      const codeMessages: Record<string, string> = {
        image_too_large: "फ़ोटो का आकार 2 MB से अधिक है। कृपया छोटी फ़ोटो चुनें।",
        unsupported_image_format: "केवल JPEG, PNG या WebP फ़ोटो ही स्वीकार हैं।",
        corrupt_or_invalid_image: "यह फ़ाइल सही छवि नहीं है या खराब है। कृपया दूसरी फ़ोटो चुनें।",
        invalid_image_dimensions: "फ़ोटो का आकार बहुत छोटा या बहुत बड़ा है (कम से कम 120×120 px)।",
        incomplete_report_cannot_approve:
          "अधूरा कार्य वाली रिपोर्ट स्वीकृत नहीं की जा सकती—कृपया फिर से काम के लिए भेजें।",
        remaining_work_required: "अधूरे या अस्पष्ट काम के लिए बाकी काम लिखना अनिवार्य है।",
        evidence_required: "रिपोर्ट भेजने से पहले फ़ोटो अपलोड करना अनिवार्य है।",
        field_note_required:
          "AI रिपोर्ट ड्राफ्ट पाने के लिए पहले कम से कम 4 अक्षर का फील्ड नोट लिखें।",
        invalid_ai_run_reference:
          "चुना गया AI विश्लेषण इस केस की वर्तमान स्थिति से मेल नहीं खाता। कृपया बिना AI के या नया AI विश्लेषण लेकर भेजें।",
        invalid_ai_run_stage:
          "चुना गया AI विश्लेषण इस चरण के लिए मान्य नहीं है।",
        invalid_ai_run_input_mismatch:
          "AI ड्राफ्ट बनने के बाद मूल फील्ड टिप्पणी बदल गई है। कृपया नया AI ड्राफ्ट लें या बिना AI संदर्भ के सबमिट करें।",
        override_reason_required:
          "AI द्वारा संदेह चिह्नित होने पर निस्तारण स्वीकृत करने के लिए कारण लिखना अनिवार्य है।",
      };
      return {
        message:
          codeMessages[error.code] ??
          "दर्ज किया गया विवरण अधूरा या अमान्य है। कृपया सभी आवश्यक खाने भरें।",
        needsLogin: false,
        retryable: false,
        conflict: false,
      };
    }
    if (error.status === 429) {
      return {
        message:
          "AI अनुरोध सीमा अभी पूरी हो गई है। कृपया थोड़ी देर बाद प्रयास करें या सीधे मैनुअल फॉर्म भरकर आगे बढ़ें।",
        needsLogin: false,
        retryable: true,
        conflict: false,
      };
    }
  }
  return {
    message: "बैकएंड सेवा अभी उपलब्ध नहीं है। इंटरनेट जाँचें या फिर प्रयास करें।",
    needsLogin: false,
    retryable: true,
    conflict: false,
  };
}
