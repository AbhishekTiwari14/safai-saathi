"use client";

import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { useState } from "react";
import {
  type AssistResponse,
  type CaseActionBody,
  type CaseDetailResponse,
  formatCompletionLabel,
  formatRejectReasonLabel,
  mapApiErrorToHindi,
  postCaseAssist,
  type RejectReasonCode,
  type ReviewAssistResult,
} from "../lib/api";
import { AiAssistContainer, QuoteList } from "./AiAssistPanel";
import { PrivateEvidenceImage } from "./PrivateEvidenceImage";

const REJECT_REASONS: RejectReasonCode[] = [
  "OUT_OF_SCOPE",
  "UNVERIFIABLE_LOCATION",
  "DUPLICATE_CONFIRMED",
  "OTHER",
];

type ReviewMode = "APPROVE" | "RETURN" | "REJECT";

interface ReviewDecisionPanelProps {
  accessToken: string;
  detail: CaseDetailResponse;
  isSubmitting: boolean;
  onSubmitDecision: (body: CaseActionBody) => void;
}

export function ReviewDecisionPanel({
  accessToken,
  detail,
  isSubmitting,
  onSubmitDecision,
}: ReviewDecisionPanelProps) {
  const { complaint, reports } = detail;
  const latestReport = reports.length > 0 ? reports[reports.length - 1] : null;
  const previousReport = reports.length > 1 ? reports[reports.length - 2] : null;
  const canApproveLatest =
    Boolean(latestReport) &&
    latestReport?.completion === "complete" &&
    Boolean(latestReport?.evidenceId);

  const [mode, setMode] = useState<ReviewMode>(canApproveLatest ? "APPROVE" : "RETURN");
  const [confirmedComplete, setConfirmedComplete] = useState(false);
  const [resolutionMessage, setResolutionMessage] = useState("");
  const [returnReason, setReturnReason] = useState("");
  const [returnNextAction, setReturnNextAction] = useState("");
  const [rejectCode, setRejectCode] = useState<RejectReasonCode>("OUT_OF_SCOPE");
  const [rejectExplanation, setRejectExplanation] = useState("");
  const [rejectConfirmed, setRejectConfirmed] = useState(false);

  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [aiResponse, setAiResponse] = useState<AssistResponse | null>(null);
  const [acceptedAiRun, setAcceptedAiRun] = useState<{
    id: string;
    hasConcern: boolean;
  } | null>(null);
  const [overrideReason, setOverrideReason] = useState("");

  const reviewResult =
    aiResponse?.result && "route" in aiResponse.result
      ? (aiResponse.result as ReviewAssistResult)
      : null;
  const requiresApproveOverride = Boolean(acceptedAiRun?.hasConcern);

  async function handleRunReviewAi() {
    setAiError(null);
    setAiLoading(true);
    try {
      const resp = await postCaseAssist(accessToken, complaint.id, {
        task: "review",
        expectedVersion: complaint.version,
      });
      setAiResponse(resp);
    } catch (err) {
      const mapped = mapApiErrorToHindi(err);
      setAiError(mapped.message);
    } finally {
      setAiLoading(false);
    }
  }

  function handleApplyReviewAi() {
    if (!aiResponse || aiResponse.status !== "ok" || !reviewResult) {
      return;
    }
    if (aiResponse.aiRunId) {
      setAcceptedAiRun({
        id: aiResponse.aiRunId,
        hasConcern: reviewResult.hasConcern,
      });
    }
    if (reviewResult.route !== "no_concern") {
      setMode("RETURN");
      const reasonParts = [
        ...reviewResult.contradictions,
        reviewResult.remainingWork,
      ].filter((v): v is string => Boolean(v && v.trim()));
      if (reasonParts.length > 0) {
        setReturnReason(reasonParts.join(" · "));
      }
      if (reviewResult.remainingWork) {
        setReturnNextAction(`${reviewResult.remainingWork} और नई फ़ोटो लगाएँ।`);
      } else if (reviewResult.locationUncertainty) {
        setReturnNextAction(reviewResult.locationUncertainty);
      }
    } else if (canApproveLatest && reviewResult.citizenMessageDraft) {
      setMode("APPROVE");
      setResolutionMessage(reviewResult.citizenMessageDraft);
    }
  }

  return (
    <div className="mt-4 space-y-4">
      {latestReport ? (
        <div className="space-y-3 rounded-md border border-emerald-900/15 bg-stone-50 p-3.5 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold text-emerald-950">
              नवीनतम रिपोर्ट (प्रयास #{latestReport.attempt})
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                latestReport.completion === "complete"
                  ? "bg-emerald-100 text-emerald-950"
                  : "bg-amber-100 text-amber-950"
              }`}
            >
              {formatCompletionLabel(latestReport.completion)}
            </span>
          </div>
          <p>
            <strong>फील्ड नोट:</strong> {latestReport.originalNote}
          </p>
          <p>
            <strong>पुष्ट सारांश:</strong> {latestReport.confirmedSummary}
          </p>
          {latestReport.remainingWork ? (
            <p className="rounded border border-red-300 bg-red-50 px-3 py-2 font-medium text-red-950">
              <strong>बाकी काम:</strong> {latestReport.remainingWork}
            </p>
          ) : null}

          {previousReport?.evidenceId && latestReport.evidenceId ? (
            <div className="grid grid-cols-1 gap-3 pt-1 sm:grid-cols-2 lg:grid-cols-1">
              <PrivateEvidenceImage
                accessToken={accessToken}
                caseId={complaint.id}
                evidenceId={previousReport.evidenceId}
                alt={`प्रयास ${previousReport.attempt} की फ़ोटो`}
                caption={`पहले (प्रयास #${previousReport.attempt})`}
              />
              <PrivateEvidenceImage
                accessToken={accessToken}
                caseId={complaint.id}
                evidenceId={latestReport.evidenceId}
                alt={`प्रयास ${latestReport.attempt} की फ़ोटो`}
                caption={`नवीनतम (प्रयास #${latestReport.attempt})`}
              />
            </div>
          ) : latestReport.evidenceId ? (
            <PrivateEvidenceImage
              accessToken={accessToken}
              caseId={complaint.id}
              evidenceId={latestReport.evidenceId}
              alt={`प्रयास ${latestReport.attempt} की साक्ष्य फ़ोटो`}
              caption={`प्रयास #${latestReport.attempt} की फ़ोटो`}
            />
          ) : null}
        </div>
      ) : null}

      <AiAssistContainer
        buttonLabel="AI से समाधान की समीक्षा करें"
        helperNote="AI मूल शिकायत, फील्ड रिपोर्ट और उपलब्ध नमूना फ़ोटो की तुलना कर संभावित विरोधाभास या अधूरे काम को चिह्नित करती है।"
        loading={aiLoading}
        staleNotice={false}
        errorMessage={aiError}
        assist={aiResponse}
        onRun={() => void handleRunReviewAi()}
        onApply={
          aiResponse?.status === "ok" && reviewResult ? handleApplyReviewAi : undefined
        }
        applyLabel={
          reviewResult?.route === "no_concern"
            ? "निस्तारण संदेश मसौदा भरें"
            : "वापसी कारण फॉर्म में भरें"
        }
        applied={Boolean(acceptedAiRun)}
      >
        {reviewResult ? (
          <div className="space-y-2 text-xs text-emerald-950">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full px-2.5 py-0.5 font-bold ${
                  reviewResult.route === "concern"
                    ? "bg-red-100 text-red-950"
                    : reviewResult.route === "insufficient_evidence"
                      ? "bg-amber-100 text-amber-950"
                      : "bg-emerald-100 text-emerald-950"
                }`}
              >
                {reviewResult.route === "concern"
                  ? "संदेह / अधूरा काम"
                  : reviewResult.route === "insufficient_evidence"
                    ? "अपर्याप्त साक्ष्य"
                    : "कोई स्पष्ट विरोधाभास नहीं"}
              </span>
              <span className="rounded bg-white px-2 py-0.5 font-medium text-emerald-900">
                फ़ोटो विश्लेषण:{" "}
                {reviewResult.photoVisibility === "unavailable"
                  ? "उपलब्ध नहीं"
                  : reviewResult.photoVisibility === "limited"
                    ? "सीमित दृश्यता"
                    : "समीक्षित"}
              </span>
            </div>

            {reviewResult.visualObservation ? (
              <p>
                <strong>फ़ोटो अवलोकन:</strong> {reviewResult.visualObservation}
              </p>
            ) : null}

            {reviewResult.contradictions.length > 0 ? (
              <div className="rounded border border-red-300 bg-red-50 px-2.5 py-2 text-red-950">
                <strong>विरोधाभास / संदेह:</strong>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {reviewResult.contradictions.map((c, idx) => (
                    <li key={idx}>{c}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            {reviewResult.remainingWork ? (
              <p className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1.5 font-medium text-amber-950">
                <strong>अधूरा / बाकी काम:</strong> {reviewResult.remainingWork}
              </p>
            ) : null}

            {reviewResult.locationUncertainty ? (
              <p>
                <strong>स्थान अनिश्चितता:</strong> {reviewResult.locationUncertainty}
              </p>
            ) : null}

            {reviewResult.evidenceLimitations.length > 0 ? (
              <p className="text-emerald-950/85">
                <strong>साक्ष्य सीमाएँ:</strong>{" "}
                {reviewResult.evidenceLimitations.join(" · ")}
              </p>
            ) : null}

            {reviewResult.citizenMessageDraft ? (
              <p className="rounded border border-emerald-300 bg-white px-2.5 py-1.5">
                <strong>नागरिक संदेश मसौदा:</strong> {reviewResult.citizenMessageDraft}
              </p>
            ) : null}

            <QuoteList quotes={reviewResult.quotes} />
          </div>
        ) : null}
      </AiAssistContainer>

      {!canApproveLatest ? (
        <div
          role="note"
          className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm font-medium text-amber-950"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            अधूरे काम या बिना फ़ोटो वाली रिपोर्ट को निस्तारित नहीं किया जा सकता—कृपया
            काम पूरा कराने के लिए वापस भेजें।
          </span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-2">
        <button
          type="button"
          aria-pressed={mode === "APPROVE"}
          onClick={() => setMode("APPROVE")}
          className={`min-h-11 rounded-md px-3 py-2 text-left text-sm font-semibold ${
            mode === "APPROVE"
              ? "bg-emerald-800 text-white"
              : "border border-emerald-900/20 text-emerald-950"
          }`}
        >
          1. निस्तारण स्वीकृत करें
        </button>
        <button
          type="button"
          aria-pressed={mode === "RETURN"}
          onClick={() => setMode("RETURN")}
          className={`min-h-11 rounded-md px-3 py-2 text-left text-sm font-semibold ${
            mode === "RETURN"
              ? "bg-amber-700 text-white"
              : "border border-emerald-900/20 text-emerald-950"
          }`}
        >
          2. फिर से काम के लिए भेजें
        </button>
        <button
          type="button"
          aria-pressed={mode === "REJECT"}
          onClick={() => setMode("REJECT")}
          className={`min-h-11 rounded-md px-3 py-2 text-left text-sm font-semibold ${
            mode === "REJECT"
              ? "bg-red-800 text-white"
              : "border border-emerald-900/20 text-emerald-950"
          }`}
        >
          3. कारण देकर अस्वीकार करें
        </button>
      </div>

      {mode === "APPROVE" ? (
        <form
          className="space-y-3.5 border-t border-emerald-950/10 pt-3.5"
          onSubmit={(e) => {
            e.preventDefault();
            if (!canApproveLatest || !confirmedComplete) {
              return;
            }
            onSubmitDecision({
              requestId: crypto.randomUUID(),
              expectedVersion: complaint.version,
              aiRunId: acceptedAiRun?.id ?? null,
              overrideReason:
                requiresApproveOverride && overrideReason.trim().length > 0
                  ? overrideReason.trim()
                  : null,
              action: "APPROVE",
              payload: { confirmedComplete: true, resolutionMessage },
            });
          }}
        >
          {requiresApproveOverride ? (
            <div className="rounded-md border border-amber-300 bg-amber-50 p-3">
              <label
                htmlFor="approve-override-reason"
                className="block text-sm font-semibold text-amber-950"
              >
                AI संदेह के बावजूद स्वीकृति का कारण (आवश्यक)
              </label>
              <textarea
                id="approve-override-reason"
                required
                minLength={4}
                rows={2}
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
                placeholder="बताएँ कि आपने मौके या फ़ोटो से स्वयं क्या सत्यापित किया..."
                className="mt-1 w-full rounded-md border border-amber-400 bg-white px-3 py-2 text-sm"
              />
            </div>
          ) : null}
          <div>
            <label
              htmlFor="approve-message"
              className="block text-sm font-semibold text-emerald-950"
            >
              नागरिक के लिए निस्तारण संदेश (आवश्यक)
            </label>
            <textarea
              id="approve-message"
              required
              minLength={4}
              rows={3}
              disabled={!canApproveLatest}
              value={resolutionMessage}
              onChange={(e) => setResolutionMessage(e.target.value)}
              placeholder="जैसे: मंदिर के पीछे वाली गली से कूड़ा उठवा कर सफ़ाई पूरी कर दी गई है।"
              className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base disabled:bg-stone-100"
            />
            <p className="mt-1 text-xs text-emerald-950/70">
              नोट: यह संदेश केवल जाँच रिकॉर्ड में दर्ज होता है; यह डेमो नागरिक को वास्तविक SMS या कॉल नहीं भेजता।
            </p>
          </div>
          <label className="flex items-start gap-2.5 text-sm text-emerald-950">
            <input
              type="checkbox"
              disabled={!canApproveLatest}
              checked={confirmedComplete}
              onChange={(e) => setConfirmedComplete(e.target.checked)}
              className="mt-1 h-4 w-4 accent-emerald-800"
            />
            <span>
              मैं साक्ष्य फ़ोटो और रिपोर्ट के आधार पर पुष्टि करता/करती हूँ कि पूरा कार्य समाप्त हो चुका है।
            </span>
          </label>
          <button
            type="submit"
            disabled={
              isSubmitting ||
              !canApproveLatest ||
              !confirmedComplete ||
              resolutionMessage.trim().length < 4 ||
              (requiresApproveOverride && overrideReason.trim().length < 4)
            }
            className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-md bg-emerald-800 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-emerald-900 disabled:opacity-50"
          >
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            <span>{isSubmitting ? "दर्ज हो रहा है..." : "निस्तारण स्वीकृत करें"}</span>
          </button>
        </form>
      ) : null}

      {mode === "RETURN" ? (
        <form
          className="space-y-3.5 border-t border-emerald-950/10 pt-3.5"
          onSubmit={(e) => {
            e.preventDefault();
            onSubmitDecision({
              requestId: crypto.randomUUID(),
              expectedVersion: complaint.version,
              aiRunId: acceptedAiRun?.id ?? null,
              action: "RETURN",
              payload: { reason: returnReason, nextAction: returnNextAction },
            });
          }}
        >
          <div>
            <label
              htmlFor="return-reason"
              className="block text-sm font-semibold text-emerald-950"
            >
              वापस भेजने का कारण (आवश्यक)
            </label>
            <textarea
              id="return-reason"
              required
              minLength={4}
              rows={2}
              value={returnReason}
              onChange={(e) => setReturnReason(e.target.value)}
              placeholder="जैसे: मंदिर के पीछे वाली गली से कूड़ा उठाना अभी बाकी है।"
              className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
            />
          </div>
          <div>
            <label
              htmlFor="return-next-action"
              className="block text-sm font-semibold text-emerald-950"
            >
              अगला आवश्यक कदम (आवश्यक)
            </label>
            <textarea
              id="return-next-action"
              required
              minLength={4}
              rows={2}
              value={returnNextAction}
              onChange={(e) => setReturnNextAction(e.target.value)}
              placeholder="जैसे: छोटी गाड़ी भेजें और पीछे की गली की नई फ़ोटो लगाएँ।"
              className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
            />
          </div>
          <button
            type="submit"
            disabled={
              isSubmitting ||
              returnReason.trim().length < 4 ||
              returnNextAction.trim().length < 4
            }
            className="min-h-12 w-full rounded-md bg-amber-700 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-amber-800 disabled:opacity-50"
          >
            {isSubmitting ? "दर्ज हो रहा है..." : "फिर से काम के लिए भेजें"}
          </button>
        </form>
      ) : null}

      {mode === "REJECT" ? (
        <form
          className="space-y-3.5 border-t border-emerald-950/10 pt-3.5"
          onSubmit={(e) => {
            e.preventDefault();
            if (!rejectConfirmed) {
              return;
            }
            onSubmitDecision({
              requestId: crypto.randomUUID(),
              expectedVersion: complaint.version,
              action: "REJECT",
              payload: { reasonCode: rejectCode, explanation: rejectExplanation },
            });
          }}
        >
          <div>
            <label
              htmlFor="review-reject-code"
              className="block text-sm font-semibold text-emerald-950"
            >
              अस्वीकार करने का कारण श्रेणी
            </label>
            <select
              id="review-reject-code"
              value={rejectCode}
              onChange={(e) => setRejectCode(e.target.value as RejectReasonCode)}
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
              htmlFor="review-reject-explanation"
              className="block text-sm font-semibold text-emerald-950"
            >
              स्पष्टीकरण (आवश्यक)
            </label>
            <textarea
              id="review-reject-explanation"
              required
              minLength={5}
              rows={3}
              value={rejectExplanation}
              onChange={(e) => setRejectExplanation(e.target.value)}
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
            <span>मैं इस शिकायत को अस्वीकार करने की पुष्टि करता/करती हूँ।</span>
          </label>
          <button
            type="submit"
            disabled={
              isSubmitting || !rejectConfirmed || rejectExplanation.trim().length < 5
            }
            className="min-h-12 w-full rounded-md bg-red-800 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-red-900 disabled:opacity-50"
          >
            {isSubmitting ? "दर्ज हो रहा है..." : "कारण देकर अस्वीकार करें"}
          </button>
        </form>
      ) : null}
    </div>
  );
}
