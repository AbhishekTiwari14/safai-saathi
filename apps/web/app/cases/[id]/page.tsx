"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  FileText,
  History,
  MapPin,
  ShieldAlert,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AiAssistContainer, QuoteList } from "../../../components/AiAssistPanel";
import { AppShellHeader } from "../../../components/AppShellHeader";
import { FieldReportPanel } from "../../../components/FieldReportPanel";
import { PrivateEvidenceImage } from "../../../components/PrivateEvidenceImage";
import { ReopenPanel } from "../../../components/ReopenPanel";
import { ReviewDecisionPanel } from "../../../components/ReviewDecisionPanel";
import {
  type AssistResponse,
  type CaseActionBody,
  fetchCaseDetail,
  fetchMe,
  formatActionLabel,
  formatCompletionLabel,
  formatFeedbackLabel,
  formatIstDateTime,
  formatRejectReasonLabel,
  formatRemainingTimeHindi,
  formatStageLabel,
  type IntakeAssistResult,
  mapApiErrorToHindi,
  postCaseAction,
  postCaseAssist,
  type RejectReasonCode,
} from "../../../lib/api";
import { useAuthSession } from "../../../lib/useAuthSession";

const REJECT_REASONS: RejectReasonCode[] = [
  "OUT_OF_SCOPE",
  "UNVERIFIABLE_LOCATION",
  "DUPLICATE_CONFIRMED",
  "OTHER",
];

type DecisionPanelMode = "VERIFY" | "REQUEST_INFO" | "REJECT";

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const caseId = typeof params.id === "string" ? params.id : "";
  const queryClient = useQueryClient();

  const { sessionState, refreshAccessToken, signOut } = useAuthSession();
  const token = sessionState.kind === "ready" ? sessionState.accessToken : "";

  const [signingOut, setSigningOut] = useState(false);
  const [panelMode, setPanelMode] = useState<DecisionPanelMode>("VERIFY");

  // Draft overrides (null = follow loaded case value; non-null preserves unsent edits across 409 conflicts).
  const [localityDraft, setLocalityDraft] = useState<string | null>(null);
  const [landmarkDraft, setLandmarkDraft] = useState<string | null>(null);
  const [issueDraft, setIssueDraft] = useState<string | null>(null);
  const [verifyConfirmed, setVerifyConfirmed] = useState(false);

  const [requestInfoReason, setRequestInfoReason] = useState("");
  const [additionalInfo, setAdditionalInfo] = useState("");

  const [rejectCode, setRejectCode] = useState<RejectReasonCode>("OUT_OF_SCOPE");
  const [rejectExplanation, setRejectExplanation] = useState("");
  const [rejectConfirmed, setRejectConfirmed] = useState(false);

  const [intakeAiLoading, setIntakeAiLoading] = useState(false);
  const [intakeAiError, setIntakeAiError] = useState<string | null>(null);
  const [intakeAiState, setIntakeAiState] = useState<{
    version: number;
    response: AssistResponse;
  } | null>(null);
  const [acceptedIntakeRun, setAcceptedIntakeRun] = useState<{
    id: string;
    version: number;
    locality: string | null;
    landmark: string | null;
    issue: string | null;
  } | null>(null);
  const [intakeOverrideReason, setIntakeOverrideReason] = useState("");

  const [feedbackBanner, setFeedbackBanner] = useState<{
    kind: "success" | "conflict" | "error";
    message: string;
  } | null>(null);

  const meQuery = useQuery({
    queryKey: ["me", token],
    queryFn: ({ signal }) => fetchMe(token, signal),
    enabled: Boolean(token),
  });

  const detailQuery = useQuery({
    queryKey: ["case", token, caseId],
    queryFn: ({ signal }) => fetchCaseDetail(token, caseId, signal),
    enabled: Boolean(token) && Boolean(caseId) && meQuery.isSuccess,
  });

  useEffect(() => {
    const err = meQuery.error ?? detailQuery.error;
    if (!err) {
      return;
    }
    const mapped = mapApiErrorToHindi(err);
    if (mapped.needsLogin) {
      void refreshAccessToken();
    }
  }, [detailQuery.error, meQuery.error, refreshAccessToken]);

  const actionMutation = useMutation({
    mutationFn: (body: CaseActionBody) => postCaseAction(token, caseId, body),
    onSuccess: async (res) => {
      setVerifyConfirmed(false);
      setRejectConfirmed(false);
      setFeedbackBanner({
        kind: "success",
        message: res.replayed
          ? "यह कार्रवाई पहले ही दर्ज हो चुकी थी।"
          : "कार्रवाई सफलतापूर्वक दर्ज हो गई।",
      });
      setLocalityDraft(null);
      setLandmarkDraft(null);
      setIssueDraft(null);
      setIntakeAiState(null);
      setAcceptedIntakeRun(null);
      setIntakeOverrideReason("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["case", token, caseId] }),
        queryClient.invalidateQueries({ queryKey: ["cases"] }),
      ]);
    },
    onError: async (err) => {
      const mapped = mapApiErrorToHindi(err);
      if (mapped.needsLogin) {
        await refreshAccessToken();
        return;
      }
      if (mapped.conflict) {
        setVerifyConfirmed(false);
        setRejectConfirmed(false);
        setFeedbackBanner({ kind: "conflict", message: mapped.message });
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ["case", token, caseId] }),
          queryClient.invalidateQueries({ queryKey: ["cases"] }),
        ]);
        return;
      }
      setFeedbackBanner({ kind: "error", message: mapped.message });
    },
  });

  function submitAction(body: CaseActionBody) {
    setFeedbackBanner(null);
    actionMutation.mutate(body);
  }

  async function handleSignOut() {
    setSigningOut(true);
    await signOut();
    setSigningOut(false);
  }

  const detail = detailQuery.data;
  const complaint = detail?.complaint;
  const locality = localityDraft ?? complaint?.locality ?? "";
  const landmark = landmarkDraft ?? complaint?.landmark ?? "";
  const issue = issueDraft ?? complaint?.issue ?? "";
  const isInspector = meQuery.data?.role === "inspector";
  const canVerify = Boolean(detail?.allowedActions.includes("VERIFY"));
  const canRequestInfo = Boolean(detail?.allowedActions.includes("REQUEST_INFO"));
  const canAddInfo = Boolean(detail?.allowedActions.includes("ADD_INFO"));
  const canReject = Boolean(detail?.allowedActions.includes("REJECT"));
  const canSubmitReport = Boolean(detail?.allowedActions.includes("SUBMIT_REPORT"));
  const canReopen = Boolean(detail?.allowedActions.includes("REOPEN"));

  const activeIntakeResponse =
    complaint && intakeAiState && intakeAiState.version === complaint.version
      ? intakeAiState.response
      : null;
  const activeIntakeResult =
    activeIntakeResponse?.result && "evidenceQuotes" in activeIntakeResponse.result
      ? (activeIntakeResponse.result as IntakeAssistResult)
      : null;
  const activeAcceptedIntake =
    complaint && acceptedIntakeRun && acceptedIntakeRun.version === complaint.version
      ? acceptedIntakeRun
      : null;
  const hasIntakeAiOverride = Boolean(
    activeAcceptedIntake &&
      ((activeAcceptedIntake.locality &&
        locality.trim() !== activeAcceptedIntake.locality.trim()) ||
        (activeAcceptedIntake.landmark &&
          landmark.trim() !== activeAcceptedIntake.landmark.trim()) ||
        (activeAcceptedIntake.issue &&
          issue.trim() !== activeAcceptedIntake.issue.trim())),
  );

  async function handleRunIntakeAi() {
    if (!complaint) {
      return;
    }
    setIntakeAiError(null);
    setIntakeAiLoading(true);
    try {
      const resp = await postCaseAssist(token, complaint.id, {
        task: "intake",
        expectedVersion: complaint.version,
      });
      setIntakeAiState({ version: complaint.version, response: resp });
    } catch (err) {
      const mapped = mapApiErrorToHindi(err);
      setIntakeAiError(mapped.message);
    } finally {
      setIntakeAiLoading(false);
    }
  }

  function handleApplyIntakeAi() {
    if (
      !complaint ||
      !activeIntakeResponse ||
      activeIntakeResponse.status !== "ok" ||
      !activeIntakeResult
    ) {
      return;
    }
    if (activeIntakeResult.locality) {
      setLocalityDraft(activeIntakeResult.locality);
    }
    if (activeIntakeResult.landmark) {
      setLandmarkDraft(activeIntakeResult.landmark);
    }
    if (activeIntakeResult.issue) {
      setIssueDraft(activeIntakeResult.issue);
    }
    if (activeIntakeResponse.aiRunId) {
      setAcceptedIntakeRun({
        id: activeIntakeResponse.aiRunId,
        version: complaint.version,
        locality: activeIntakeResult.locality,
        landmark: activeIntakeResult.landmark,
        issue: activeIntakeResult.issue,
      });
    }
  }

  const loadError =
    sessionState.kind === "error"
      ? { message: sessionState.message, retryable: false }
      : meQuery.error
        ? mapApiErrorToHindi(meQuery.error)
        : detailQuery.error
          ? mapApiErrorToHindi(detailQuery.error)
          : null;

  return (
    <main className="mx-auto min-h-svh max-w-5xl px-3.5 py-5 sm:px-8 sm:py-8">
      <div className="mb-3">
        <Link
          href="/cases"
          className="inline-flex min-h-10 items-center gap-1.5 text-sm font-semibold text-emerald-900 underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>शिकायत सूची पर वापस जाएँ</span>
        </Link>
      </div>

      <AppShellHeader
        profile={meQuery.data}
        titleOverride={
          complaint
            ? `${complaint.docket} · ${complaint.locality ?? "स्थान अधूरा"}`
            : "शिकायत विवरण"
        }
        signingOut={signingOut}
        onSignOut={() => void handleSignOut()}
      />

      {sessionState.kind === "loading" || meQuery.isLoading || detailQuery.isLoading ? (
        <section className="mt-4 rounded-md bg-white p-6 shadow-sm">
          <p className="text-base font-medium text-emerald-900" role="status">
            शिकायत का विवरण लोड हो रहा है...
          </p>
        </section>
      ) : loadError ? (
        <section className="mt-4 rounded-md bg-white p-6 shadow-sm">
          <div role="alert" aria-live="polite" className="space-y-3">
            <p className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-base font-medium text-red-950">
              {loadError.message}
            </p>
            {loadError.retryable ? (
              <button
                type="button"
                onClick={() => void detailQuery.refetch()}
                className="min-h-11 rounded-md bg-emerald-800 px-5 py-2.5 text-base font-semibold text-white hover:bg-emerald-900"
              >
                फिर से प्रयास करें
              </button>
            ) : null}
          </div>
        </section>
      ) : detail && complaint ? (
        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-7">
            <section className="rounded-md bg-white p-4 shadow-sm sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-emerald-950/10 pb-3.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-emerald-950/10 px-2.5 py-1 text-xs font-bold text-emerald-950">
                    {complaint.docket}
                  </span>
                  <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-950">
                    {formatStageLabel(complaint.stage)}
                  </span>
                  {complaint.reopenedCount > 0 ? (
                    <span className="rounded-full bg-purple-100 px-2.5 py-1 text-xs font-semibold text-purple-950">
                      पुनः खुली ({complaint.reopenedCount})
                    </span>
                  ) : null}
                  <span className="text-xs text-emerald-950/65">
                    संस्करण {complaint.version}
                  </span>
                </div>

                <span
                  className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold ${
                    complaint.urgency === "OVERDUE"
                      ? "bg-red-100 text-red-900"
                      : complaint.urgency === "DUE_SOON"
                        ? "bg-amber-100 text-amber-950"
                        : "bg-emerald-50 text-emerald-900"
                  }`}
                >
                  <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {formatRemainingTimeHindi(
                      complaint.urgency,
                      complaint.remainingSeconds,
                      complaint.stage,
                    )}
                  </span>
                </span>
              </div>

              <div className="mt-4 rounded-md border border-emerald-900/15 bg-stone-50 p-4">
                <div className="flex items-center gap-2 text-sm font-bold text-emerald-950">
                  <FileText className="h-4 w-4 text-emerald-800" aria-hidden="true" />
                  <h2>मूल शिकायत (निवासी के शब्द)</h2>
                </div>
                <p className="mt-2 text-base leading-relaxed text-emerald-950">
                  “{complaint.originalText}”
                </p>
                <p className="mt-2 text-xs text-emerald-950/75">
                  नागरिक: {complaint.residentName} · स्रोत: {complaint.source} ·
                  प्राप्त: {formatIstDateTime(complaint.receivedAt)}
                </p>
                <p className="mt-1 text-xs text-emerald-950/75">
                  24-घंटे की समय-सीमा: {formatIstDateTime(complaint.dueAt)} ·
                  प्रतिक्रिया: {formatFeedbackLabel(complaint.feedback)}
                </p>
              </div>

              {complaint.possibleDuplicateDocket ? (
                <div className="mt-3 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950">
                  <strong>संभावित जुड़ी शिकायत:</strong> डॉकेट{" "}
                  {complaint.possibleDuplicateDocket} के आसपास का स्थान है—दोनों
                  गलियाँ अलग होने पर अस्वीकार न करें।
                </div>
              ) : null}

              <div className="mt-4 rounded-md border border-emerald-900/15 bg-white p-4">
                <div className="flex items-center gap-2 text-sm font-bold text-emerald-950">
                  <MapPin className="h-4 w-4 text-emerald-800" aria-hidden="true" />
                  <h2>अधिकारी द्वारा दर्ज स्थान और विवरण</h2>
                </div>
                <dl className="mt-2.5 grid grid-cols-1 gap-2.5 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="font-semibold text-emerald-950/70">मोहल्ला</dt>
                    <dd className="mt-0.5 font-medium text-emerald-950">
                      {complaint.locality ?? "दर्ज नहीं (पुष्टि बाकी)"}
                    </dd>
                  </div>
                  <div>
                    <dt className="font-semibold text-emerald-950/70">
                      पहचान चिह्न / गली
                    </dt>
                    <dd className="mt-0.5 font-medium text-emerald-950">
                      {complaint.landmark ?? "दर्ज नहीं (पुष्टि बाकी)"}
                    </dd>
                  </div>
                  <div className="sm:col-span-2">
                    <dt className="font-semibold text-emerald-950/70">मुख्य समस्या</dt>
                    <dd className="mt-0.5 font-medium text-emerald-950">
                      {complaint.issue}
                    </dd>
                  </div>
                </dl>
              </div>
            </section>

            {detail.reports.length > 0 ? (
              <section className="rounded-md bg-white p-4 shadow-sm sm:p-6">
                <h2 className="text-base font-bold text-emerald-950">
                  दर्ज फील्ड रिपोर्ट ({detail.reports.length})
                </h2>
                <ul className="mt-3 space-y-4">
                  {detail.reports.map((rep) => (
                    <li
                      key={rep.id}
                      className="space-y-2.5 rounded border border-emerald-900/15 bg-emerald-50/30 p-3.5 text-sm"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-emerald-950">
                        <span>
                          प्रयास #{rep.attempt} · {formatIstDateTime(rep.submittedAt)}
                        </span>
                        <span className="rounded-full bg-white px-2.5 py-0.5 text-xs font-bold">
                          {formatCompletionLabel(rep.completion)}
                        </span>
                      </div>
                      <p className="text-emerald-950">
                        <strong>मूल फील्ड टिप्पणी:</strong> {rep.originalNote}
                      </p>
                      <p className="text-emerald-950/85">
                        <strong>पुष्ट सारांश:</strong> {rep.confirmedSummary}
                      </p>
                      {rep.remainingWork ? (
                        <p className="text-red-900">
                          <strong>बाकी काम:</strong> {rep.remainingWork}
                        </p>
                      ) : null}
                      {rep.evidenceId ? (
                        <PrivateEvidenceImage
                          accessToken={token}
                          caseId={complaint.id}
                          evidenceId={rep.evidenceId}
                          alt={`प्रयास ${rep.attempt} की साक्ष्य फ़ोटो`}
                          caption={`प्रयास #${rep.attempt} की साक्ष्य फ़ोटो`}
                        />
                      ) : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            <section className="rounded-md bg-white p-4 shadow-sm sm:p-6">
              <div className="flex items-center gap-2 text-base font-bold text-emerald-950">
                <History className="h-4 w-4 text-emerald-800" aria-hidden="true" />
                <h2>कार्रवाई इतिहास ({detail.events.length})</h2>
              </div>
              <ol className="mt-3 space-y-3">
                {detail.events.map((ev) => (
                  <li
                    key={ev.id}
                    className="border-l-2 border-emerald-800/40 pl-3.5 text-sm"
                  >
                    <p className="font-bold text-emerald-950">
                      #{ev.seq} · {formatActionLabel(ev.action)}
                    </p>
                    <p className="text-xs text-emerald-950/75">
                      {ev.actorName} · {formatIstDateTime(ev.createdAt)} ·{" "}
                      {ev.fromStage
                        ? `${formatStageLabel(ev.fromStage)} → ${formatStageLabel(ev.toStage)}`
                        : formatStageLabel(ev.toStage)}
                    </p>
                    {ev.reason ? (
                      <p className="mt-1 rounded bg-stone-50 px-2.5 py-1.5 text-emerald-950">
                        {ev.reason}
                      </p>
                    ) : null}
                    {ev.aiRunId ? (
                      <p className="mt-1 text-xs font-medium text-emerald-900">
                        AI सहायता संदर्भ दर्ज (रन आईडी: {ev.aiRunId.slice(0, 8)}…)
                        {ev.details?.aiOverride
                          ? ` · अधिकारी संशोधन${
                              typeof ev.details?.overrideReason === "string"
                                ? `: ${ev.details.overrideReason}`
                                : ""
                            }`
                          : ""}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ol>
            </section>
          </div>

          <aside className="lg:col-span-5">
            <section className="rounded-md bg-white p-4 shadow-sm sm:p-6">
              <h2 className="text-lg font-bold text-emerald-950">
                {complaint.stage === "FIELD"
                  ? "फील्ड रिपोर्ट दर्ज करें"
                  : complaint.stage === "REVIEW"
                    ? "निस्तारण की समीक्षा"
                    : "निरीक्षक कार्रवाई"}
              </h2>

              {feedbackBanner ? (
                <div
                  role="alert"
                  aria-live="polite"
                  className={`mt-3 rounded-md border px-3.5 py-3 text-sm font-medium leading-relaxed ${
                    feedbackBanner.kind === "success"
                      ? "border-emerald-300 bg-emerald-50 text-emerald-950"
                      : feedbackBanner.kind === "conflict"
                        ? "border-amber-300 bg-amber-50 text-amber-950"
                        : "border-red-300 bg-red-50 text-red-950"
                  }`}
                >
                  <div className="flex items-start gap-2">
                    {feedbackBanner.kind === "success" ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                    ) : (
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                    )}
                    <span>{feedbackBanner.message}</span>
                  </div>
                </div>
              ) : null}

              {complaint.stage === "FIELD" && canSubmitReport ? (
                <FieldReportPanel
                  key={`${complaint.id}:${complaint.version}`}
                  accessToken={token}
                  detail={detail}
                  isSubmitting={actionMutation.isPending}
                  onSubmitReport={submitAction}
                />
              ) : !isInspector ? (
                <p className="mt-3 rounded border border-emerald-900/15 bg-stone-50 p-3 text-sm text-emerald-950">
                  निर्णय लेने का अधिकार केवल सफाई निरीक्षक को है।
                </p>
              ) : complaint.stage === "NEW" &&
                (canVerify || canRequestInfo || canReject) ? (
                <div className="mt-4 space-y-4">
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 lg:grid-cols-1">
                    {canVerify ? (
                      <button
                        type="button"
                        aria-pressed={panelMode === "VERIFY"}
                        onClick={() => setPanelMode("VERIFY")}
                        className={`min-h-11 rounded-md px-3 py-2 text-left text-sm font-semibold ${
                          panelMode === "VERIFY"
                            ? "bg-emerald-800 text-white"
                            : "border border-emerald-900/20 text-emerald-950"
                        }`}
                      >
                        1. जाँच कर फील्ड पर भेजें
                      </button>
                    ) : null}
                    {canRequestInfo ? (
                      <button
                        type="button"
                        aria-pressed={panelMode === "REQUEST_INFO"}
                        onClick={() => setPanelMode("REQUEST_INFO")}
                        className={`min-h-11 rounded-md px-3 py-2 text-left text-sm font-semibold ${
                          panelMode === "REQUEST_INFO"
                            ? "bg-amber-700 text-white"
                            : "border border-emerald-900/20 text-emerald-950"
                        }`}
                      >
                        2. अतिरिक्त जानकारी माँगें
                      </button>
                    ) : null}
                    {canReject ? (
                      <button
                        type="button"
                        aria-pressed={panelMode === "REJECT"}
                        onClick={() => setPanelMode("REJECT")}
                        className={`min-h-11 rounded-md px-3 py-2 text-left text-sm font-semibold ${
                          panelMode === "REJECT"
                            ? "bg-red-800 text-white"
                            : "border border-emerald-900/20 text-emerald-950"
                        }`}
                      >
                        3. कारण देकर अस्वीकार करें
                      </button>
                    ) : null}
                  </div>

                  {panelMode === "VERIFY" ? (
                    <div className="space-y-3.5 border-t border-emerald-950/10 pt-3.5">
                      <AiAssistContainer
                        buttonLabel="AI से शिकायत समझें"
                        helperNote="मूल शिकायत और अतिरिक्त जानकारी से मोहल्ला, पहचान चिह्न, समस्या, कमियाँ व संभावित पुरानी शिकायत निकालता है। निर्णय केवल आप लेंगे।"
                        loading={intakeAiLoading}
                        staleNotice={Boolean(
                          complaint &&
                            intakeAiState &&
                            intakeAiState.version !== complaint.version,
                        )}
                        errorMessage={intakeAiError}
                        assist={activeIntakeResponse}
                        onRun={() => void handleRunIntakeAi()}
                        onApply={
                          activeIntakeResponse?.status === "ok" &&
                          activeIntakeResult
                            ? handleApplyIntakeAi
                            : undefined
                        }
                        applied={Boolean(activeAcceptedIntake)}
                      >
                        {activeIntakeResult ? (
                          <div className="space-y-2 text-xs text-emerald-950">
                            <dl className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                              <div>
                                <dt className="font-semibold text-emerald-950/75">
                                  मोहल्ला:
                                </dt>
                                <dd>{activeIntakeResult.locality ?? "अस्पष्ट"}</dd>
                              </div>
                              <div>
                                <dt className="font-semibold text-emerald-950/75">
                                  पहचान चिह्न:
                                </dt>
                                <dd>{activeIntakeResult.landmark ?? "अस्पष्ट"}</dd>
                              </div>
                              <div>
                                <dt className="font-semibold text-emerald-950/75">
                                  समस्या:
                                </dt>
                                <dd>{activeIntakeResult.issue ?? "अस्पष्ट"}</dd>
                              </div>
                              <div>
                                <dt className="font-semibold text-emerald-950/75">
                                  अवधि:
                                </dt>
                                <dd>
                                  {activeIntakeResult.durationDays !== null
                                    ? `${activeIntakeResult.durationDays} दिन`
                                    : "उल्लेख नहीं"}
                                </dd>
                              </div>
                            </dl>

                            {activeIntakeResult.missingFields.length > 0 ? (
                              <p className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1.5 font-medium text-amber-950">
                                <strong>कमी / अस्पष्टता:</strong>{" "}
                                {activeIntakeResult.missingFields.join(" · ")}
                              </p>
                            ) : null}

                            {activeIntakeResult.possibleRelatedId ? (
                              <p className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1.5 font-medium text-amber-950">
                                <strong>संभावित संबंधित डॉकेट:</strong>{" "}
                                {(() => {
                                  const match =
                                    activeIntakeResponse?.candidates.find(
                                      (c) =>
                                        c.docket ===
                                          activeIntakeResult.possibleRelatedId ||
                                        c.id ===
                                          activeIntakeResult.possibleRelatedId,
                                    );
                                  return match
                                    ? `${match.docket} (${match.landmark ?? match.locality ?? "स्थान देखें"}) — स्वतः मर्ज नहीं होगा`
                                    : `${activeIntakeResult.possibleRelatedId} — कृपया दोनों स्थान अलग से जाँचें`;
                                })()}
                              </p>
                            ) : null}

                            <QuoteList quotes={activeIntakeResult.evidenceQuotes} />
                          </div>
                        ) : null}
                      </AiAssistContainer>

                      <form
                        className="space-y-3.5"
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (!verifyConfirmed) {
                            return;
                          }
                          submitAction({
                            requestId: crypto.randomUUID(),
                            expectedVersion: complaint.version,
                            aiRunId: activeAcceptedIntake?.id ?? null,
                            overrideReason:
                              activeAcceptedIntake &&
                              intakeOverrideReason.trim().length > 0
                                ? intakeOverrideReason.trim()
                                : null,
                            action: "VERIFY",
                            payload: { locality, landmark, issue },
                          });
                        }}
                      >
                      <div>
                        <label
                          htmlFor="verify-locality"
                          className="block text-sm font-semibold text-emerald-950"
                        >
                          मोहल्ला (आवश्यक)
                        </label>
                        <input
                          id="verify-locality"
                          required
                          minLength={2}
                          value={locality}
                          onChange={(e) => setLocalityDraft(e.target.value)}
                          className="mt-1 min-h-11 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="verify-landmark"
                          className="block text-sm font-semibold text-emerald-950"
                        >
                          पहचान चिह्न / गली (आवश्यक)
                        </label>
                        <input
                          id="verify-landmark"
                          required
                          minLength={2}
                          value={landmark}
                          onChange={(e) => setLandmarkDraft(e.target.value)}
                          className="mt-1 min-h-11 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="verify-issue"
                          className="block text-sm font-semibold text-emerald-950"
                        >
                          मुख्य समस्या
                        </label>
                        <input
                          id="verify-issue"
                          required
                          minLength={2}
                          value={issue}
                          onChange={(e) => setIssueDraft(e.target.value)}
                          className="mt-1 min-h-11 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                        />
                      </div>
                      <label className="flex items-start gap-2.5 text-sm text-emerald-950">
                        <input
                          type="checkbox"
                          checked={verifyConfirmed}
                          onChange={(e) => setVerifyConfirmed(e.target.checked)}
                          className="mt-1 h-4 w-4 accent-emerald-800"
                        />
                        <span>
                          मैं पुष्टि करता/करती हूँ कि स्थान स्पष्ट है और यह शिकायत
                          फील्ड जाँच के लिए भेजनी है।
                        </span>
                      </label>
                      {hasIntakeAiOverride ? (
                        <div>
                          <label
                            htmlFor="verify-ai-override"
                            className="block text-sm font-semibold text-emerald-950"
                          >
                            AI सुझाव में संशोधन का कारण (वैकल्पिक)
                          </label>
                          <input
                            id="verify-ai-override"
                            value={intakeOverrideReason}
                            onChange={(e) => setIntakeOverrideReason(e.target.value)}
                            placeholder="जैसे: सटीक गली या पहचान चिह्न स्पष्ट किया गया।"
                            className="mt-1 min-h-11 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                          />
                        </div>
                      ) : null}
                      <button
                        type="submit"
                        disabled={
                          actionMutation.isPending ||
                          !verifyConfirmed ||
                          locality.trim().length < 2 ||
                          landmark.trim().length < 2 ||
                          issue.trim().length < 2
                        }
                        className="min-h-12 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-emerald-900 disabled:opacity-50"
                      >
                        {actionMutation.isPending
                          ? "कार्रवाई दर्ज हो रही है..."
                          : "कार्रवाई शुरू करें"}
                      </button>
                    </form>
                    </div>
                  ) : null}

                  {panelMode === "REQUEST_INFO" ? (
                    <form
                      className="space-y-3.5 border-t border-emerald-950/10 pt-3.5"
                      onSubmit={(e) => {
                        e.preventDefault();
                        submitAction({
                          requestId: crypto.randomUUID(),
                          expectedVersion: complaint.version,
                          action: "REQUEST_INFO",
                          payload: { reason: requestInfoReason },
                        });
                      }}
                    >
                      <div>
                        <label
                          htmlFor="request-info-reason"
                          className="block text-sm font-semibold text-emerald-950"
                        >
                          कौन-सी जानकारी अधूरी है? (आवश्यक)
                        </label>
                        <textarea
                          id="request-info-reason"
                          required
                          minLength={4}
                          rows={3}
                          value={requestInfoReason}
                          onChange={(e) => setRequestInfoReason(e.target.value)}
                          placeholder="जैसे: कृपया मोहल्ला और नज़दीकी मंदिर/स्कूल के पास की गली बताएँ।"
                          className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={
                          actionMutation.isPending ||
                          requestInfoReason.trim().length < 4
                        }
                        className="min-h-12 w-full rounded-md bg-amber-700 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-amber-800 disabled:opacity-50"
                      >
                        {actionMutation.isPending
                          ? "दर्ज हो रहा है..."
                          : "अतिरिक्त जानकारी माँगें"}
                      </button>
                    </form>
                  ) : null}

                  {panelMode === "REJECT" ? (
                    <form
                      className="space-y-3.5 border-t border-emerald-950/10 pt-3.5"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!rejectConfirmed) {
                          return;
                        }
                        submitAction({
                          requestId: crypto.randomUUID(),
                          expectedVersion: complaint.version,
                          action: "REJECT",
                          payload: {
                            reasonCode: rejectCode,
                            explanation: rejectExplanation,
                          },
                        });
                      }}
                    >
                      <div>
                        <label
                          htmlFor="reject-code"
                          className="block text-sm font-semibold text-emerald-950"
                        >
                          अस्वीकार करने का कारण श्रेणी
                        </label>
                        <select
                          id="reject-code"
                          value={rejectCode}
                          onChange={(e) =>
                            setRejectCode(e.target.value as RejectReasonCode)
                          }
                          className="mt-1 min-h-11 w-full rounded-md border border-emerald-900/25 bg-white px-3 py-2 text-base"
                        >
                          {REJECT_REASONS.map((code) => (
                            <option key={code} value={code}>
                              {formatRejectReasonLabel(code)}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label
                          htmlFor="reject-explanation"
                          className="block text-sm font-semibold text-emerald-950"
                        >
                          स्पष्टीकरण (आवश्यक)
                        </label>
                        <textarea
                          id="reject-explanation"
                          required
                          minLength={5}
                          rows={3}
                          value={rejectExplanation}
                          onChange={(e) => setRejectExplanation(e.target.value)}
                          placeholder="विस्तार से कारण लिखें..."
                          className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                        />
                      </div>
                      <label className="flex items-start gap-2.5 text-sm text-emerald-950">
                        <input
                          type="checkbox"
                          checked={rejectConfirmed}
                          onChange={(e) => setRejectConfirmed(e.target.checked)}
                          className="mt-1 h-4 w-4 accent-red-800"
                        />
                        <span>
                          मैं इस शिकायत को अस्वीकार करने की पुष्टि करता/करती हूँ।
                        </span>
                      </label>
                      <button
                        type="submit"
                        disabled={
                          actionMutation.isPending ||
                          !rejectConfirmed ||
                          rejectExplanation.trim().length < 5
                        }
                        className="min-h-12 w-full rounded-md bg-red-800 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-red-900 disabled:opacity-50"
                      >
                        {actionMutation.isPending
                          ? "दर्ज हो रहा है..."
                          : "कारण देकर अस्वीकार करें"}
                      </button>
                    </form>
                  ) : null}
                </div>
              ) : complaint.stage === "WAITING" && canAddInfo ? (
                <form
                  className="mt-4 space-y-3.5"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submitAction({
                      requestId: crypto.randomUUID(),
                      expectedVersion: complaint.version,
                      action: "ADD_INFO",
                      payload: {
                        additionalInfo,
                        locality: locality.trim() || null,
                        landmark: landmark.trim() || null,
                      },
                    });
                  }}
                >
                  <div>
                    <label
                      htmlFor="add-info-text"
                      className="block text-sm font-semibold text-emerald-950"
                    >
                      मिली अतिरिक्त जानकारी (आवश्यक)
                    </label>
                    <textarea
                      id="add-info-text"
                      required
                      minLength={4}
                      rows={3}
                      value={additionalInfo}
                      onChange={(e) => setAdditionalInfo(e.target.value)}
                      placeholder="निवासी से मिली नई जानकारी लिखें..."
                      className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="add-info-locality"
                      className="block text-sm font-semibold text-emerald-950"
                    >
                      अद्यतन मोहल्ला (वैकल्पिक)
                    </label>
                    <input
                      id="add-info-locality"
                      value={locality}
                      onChange={(e) => setLocalityDraft(e.target.value)}
                      className="mt-1 min-h-11 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="add-info-landmark"
                      className="block text-sm font-semibold text-emerald-950"
                    >
                      अद्यतन पहचान चिह्न (वैकल्पिक)
                    </label>
                    <input
                      id="add-info-landmark"
                      value={landmark}
                      onChange={(e) => setLandmarkDraft(e.target.value)}
                      className="mt-1 min-h-11 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={
                      actionMutation.isPending || additionalInfo.trim().length < 4
                    }
                    className="min-h-12 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-emerald-900 disabled:opacity-50"
                  >
                    {actionMutation.isPending
                      ? "दर्ज हो रहा है..."
                      : "जानकारी जोड़ें और पुनः जाँच में लाएँ"}
                  </button>
                </form>
              ) : complaint.stage === "REVIEW" ? (
                <ReviewDecisionPanel
                  key={`${complaint.id}:${complaint.version}`}
                  accessToken={token}
                  detail={detail}
                  isSubmitting={actionMutation.isPending}
                  onSubmitDecision={submitAction}
                />
              ) : complaint.stage === "RESOLVED" && canReopen ? (
                <ReopenPanel
                  key={`${complaint.id}:${complaint.version}`}
                  detail={detail}
                  isSubmitting={actionMutation.isPending}
                  onReopen={submitAction}
                />
              ) : (
                <div className="mt-4 rounded-md border border-emerald-900/15 bg-emerald-50/40 p-4 text-sm leading-relaxed text-emerald-950">
                  <div className="flex items-start gap-2">
                    <ShieldAlert
                      className="mt-0.5 h-4 w-4 shrink-0 text-emerald-800"
                      aria-hidden="true"
                    />
                    <p>
                      वर्तमान अवस्था:{" "}
                      <strong>{formatStageLabel(complaint.stage)}</strong>। इस
                      अवस्था में कोई लंबित कार्रवाई शेष नहीं है।
                    </p>
                  </div>
                </div>
              )}
            </section>
          </aside>
        </div>
      ) : null}
    </main>
  );
}
