"use client";

import { Camera, CheckCircle2, RotateCcw, Upload } from "lucide-react";
import { type ChangeEvent, useRef, useState } from "react";
import {
  type CaseActionBody,
  type CaseDetailResponse,
  type CompletionStatus,
  type EvidenceOut,
  mapApiErrorToHindi,
  uploadEvidence,
} from "../lib/api";
import { compressEvidenceImage } from "../lib/imageCompression";
import { PrivateEvidenceImage } from "./PrivateEvidenceImage";

interface FieldReportPanelProps {
  accessToken: string;
  detail: CaseDetailResponse;
  isSubmitting: boolean;
  onSubmitReport: (body: CaseActionBody) => void;
}

export function FieldReportPanel({
  accessToken,
  detail,
  isSubmitting,
  onSubmitReport,
}: FieldReportPanelProps) {
  const { complaint, events } = detail;
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [originalNote, setOriginalNote] = useState("");
  const [confirmedSummary, setConfirmedSummary] = useState("");
  const [completion, setCompletion] = useState<CompletionStatus | "">("");
  const [remainingWork, setRemainingWork] = useState("");

  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadedEvidence, setUploadedEvidence] = useState<EvidenceOut | null>(null);
  const [usedSampleLabel, setUsedSampleLabel] = useState<string | null>(null);
  const [lastFile, setLastFile] = useState<{ file: File; sampleLabel: string | null } | null>(
    null,
  );

  // Surface latest RETURN reason & nextAction prominently for field crew.
  const latestReturnEvent = [...events]
    .reverse()
    .find((ev) => ev.action === "RETURN");
  const nextActionHint =
    typeof latestReturnEvent?.details?.nextAction === "string"
      ? latestReturnEvent.details.nextAction
      : null;

  async function processAndUpload(file: File, sampleLabel: string | null) {
    setLastFile({ file, sampleLabel });
    setUploadError(null);
    setUploading(true);
    try {
      const compressed = await compressEvidenceImage(file);
      const saved = await uploadEvidence(accessToken, complaint.id, compressed, "field");
      setUploadedEvidence(saved);
      setUsedSampleLabel(sampleLabel);
    } catch (err) {
      const mapped = mapApiErrorToHindi(err);
      setUploadError(mapped.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    await processAndUpload(file, null);
    event.target.value = "";
  }

  async function handleStagedSample(samplePath: string, sampleLabel: string) {
    setUploadError(null);
    setUploading(true);
    try {
      const resp = await fetch(samplePath, { cache: "no-store" });
      if (!resp.ok) {
        throw new Error("sample_fetch_failed");
      }
      const blob = await resp.blob();
      const file = new File([blob], samplePath.split("/").pop() ?? "sample.jpg", {
        type: "image/jpeg",
      });
      await processAndUpload(file, sampleLabel);
    } catch {
      setUploading(false);
      setUploadError("नमूना फ़ोटो लोड नहीं हो सकी। कृपया फिर प्रयास करें।");
    }
  }

  const needsRemainingWork = completion === "partial" || completion === "unknown";
  const canSubmit =
    !isSubmitting &&
    !uploading &&
    Boolean(uploadedEvidence) &&
    originalNote.trim().length >= 4 &&
    confirmedSummary.trim().length >= 4 &&
    completion !== "" &&
    (!needsRemainingWork || remainingWork.trim().length >= 4);

  return (
    <div className="mt-4 space-y-4">
      {latestReturnEvent ? (
        <div
          role="note"
          className="rounded-md border border-amber-300 bg-amber-50 p-3.5 text-sm leading-relaxed text-amber-950"
        >
          <p className="font-bold">पिछली वापसी के निर्देश</p>
          {latestReturnEvent.reason ? (
            <p className="mt-1">
              <strong>कारण:</strong> {latestReturnEvent.reason}
            </p>
          ) : null}
          {nextActionHint ? (
            <p className="mt-1">
              <strong>अगला कदम:</strong> {nextActionHint}
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="space-y-3 rounded-md border border-emerald-900/15 bg-stone-50 p-3.5">
        <p className="text-sm font-bold text-emerald-950">
          मौके की फ़ोटो (JPEG, PNG या WebP · अधिकतम 2 MB)
        </p>

        <input
          ref={fileInputRef}
          id="field-photo-input"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          onChange={(e) => void handleFileChange(e)}
          className="sr-only"
        />

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={uploading || isSubmitting}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex min-h-11 items-center gap-2 rounded-md border border-emerald-800 bg-white px-3.5 py-2 text-sm font-semibold text-emerald-900 transition hover:bg-emerald-50 disabled:opacity-50"
          >
            <Camera className="h-4 w-4" aria-hidden="true" />
            <span>कैमरा / गैलरी से फ़ोटो चुनें</span>
          </button>
        </div>

        <div className="border-t border-emerald-900/10 pt-2.5">
          <p className="text-xs font-semibold text-emerald-950/75">
            डेस्कटॉप अभ्यास के लिए लेबल की गई नमूना फ़ोटो (अभ्यास मात्र):
          </p>
          <div className="mt-1.5 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={uploading || isSubmitting}
              onClick={() =>
                void handleStagedSample(
                  "/samples/partial-lane.jpg",
                  "नमूना फ़ोटो: आधा काम (मेन रोड साफ़, गली बाकी)",
                )
              }
              className="min-h-10 rounded border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-950 transition hover:bg-amber-100 disabled:opacity-50"
            >
              नमूना 1: आधा काम (गली बाकी)
            </button>
            <button
              type="button"
              disabled={uploading || isSubmitting}
              onClick={() =>
                void handleStagedSample(
                  "/samples/clean-lane.jpg",
                  "नमूना फ़ोटो: पूरा काम (गली साफ़)",
                )
              }
              className="min-h-10 rounded border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-950 transition hover:bg-emerald-100 disabled:opacity-50"
            >
              नमूना 2: पूरा काम (गली साफ़)
            </button>
          </div>
        </div>

        {uploading ? (
          <p className="flex items-center gap-2 text-sm font-medium text-emerald-900" role="status">
            <Upload className="h-4 w-4 animate-pulse" aria-hidden="true" />
            <span>फ़ोटो संपीड़ित और सुरक्षित रूप से अपलोड हो रही है...</span>
          </p>
        ) : null}

        {uploadError ? (
          <div
            role="alert"
            aria-live="polite"
            className="space-y-2 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-950"
          >
            <p>{uploadError}</p>
            {lastFile ? (
              <button
                type="button"
                onClick={() => void processAndUpload(lastFile.file, lastFile.sampleLabel)}
                className="inline-flex min-h-10 items-center gap-1.5 rounded bg-red-800 px-3 py-1.5 text-xs font-semibold text-white"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>अपलोड फिर से प्रयास करें</span>
              </button>
            ) : null}
          </div>
        ) : null}

        {uploadedEvidence ? (
          <div className="space-y-2">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-emerald-900">
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              <span>
                फ़ोटो सुरक्षित रूप से अपलोड हो गई (
                {Math.round(uploadedEvidence.byteCount / 1024)} KB)
              </span>
            </p>
            <PrivateEvidenceImage
              accessToken={accessToken}
              caseId={complaint.id}
              evidenceId={uploadedEvidence.id}
              alt="अपलोड की गई फील्ड साक्ष्य फ़ोटो"
              caption={usedSampleLabel ?? "अपलोड की गई नई फील्ड फ़ोटो"}
              isSample={Boolean(usedSampleLabel)}
            />
          </div>
        ) : null}
      </div>

      <form
        className="space-y-3.5"
        onSubmit={(e) => {
          e.preventDefault();
          if (!uploadedEvidence || completion === "") {
            return;
          }
          onSubmitReport({
            requestId: crypto.randomUUID(),
            expectedVersion: complaint.version,
            action: "SUBMIT_REPORT",
            payload: {
              originalNote,
              confirmedSummary,
              completion,
              remainingWork: needsRemainingWork ? remainingWork : null,
              evidenceId: uploadedEvidence.id,
            },
          });
        }}
      >
        <div>
          <label
            htmlFor="field-original-note"
            className="block text-sm font-semibold text-emerald-950"
          >
            मूल फील्ड टिप्पणी (टीम का अवलोकन)
          </label>
          <textarea
            id="field-original-note"
            required
            minLength={4}
            rows={3}
            value={originalNote}
            onChange={(e) => setOriginalNote(e.target.value)}
            placeholder="जैसे: मेन रोड साफ़ कर दी है, मंदिर के पीछे वाली गली में छोटी गाड़ी कल भेजनी होगी।"
            className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
          />
        </div>

        <div>
          <label
            htmlFor="field-confirmed-summary"
            className="block text-sm font-semibold text-emerald-950"
          >
            अधिकारी द्वारा पुष्ट सारांश
          </label>
          <textarea
            id="field-confirmed-summary"
            required
            minLength={4}
            rows={2}
            value={confirmedSummary}
            onChange={(e) => setConfirmedSummary(e.target.value)}
            placeholder="जो काम मौके पर देखा गया उसका स्पष्ट सारांश लिखें..."
            className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
          />
        </div>

        <fieldset className="space-y-2">
          <legend className="text-sm font-semibold text-emerald-950">
            काम की वास्तविक स्थिति चुनें (आवश्यक)
          </legend>
          <div className="space-y-2">
            {(
              [
                ["complete", "पूरा हुआ (पूरी गली साफ़)"],
                ["partial", "आंशिक पूरा (कुछ काम बाकी है)"],
                ["unknown", "नहीं हुआ / स्थिति अस्पष्ट"],
              ] as const
            ).map(([val, label]) => (
              <label
                key={val}
                className={`flex min-h-11 cursor-pointer items-center gap-2.5 rounded-md border px-3 py-2 text-sm font-medium ${
                  completion === val
                    ? "border-emerald-800 bg-emerald-50 text-emerald-950"
                    : "border-emerald-900/20 bg-white text-emerald-950"
                }`}
              >
                <input
                  type="radio"
                  name="completion-status"
                  value={val}
                  checked={completion === val}
                  onChange={() => setCompletion(val)}
                  className="h-4 w-4 accent-emerald-800"
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </fieldset>

        {needsRemainingWork ? (
          <div>
            <label
              htmlFor="field-remaining-work"
              className="block text-sm font-semibold text-red-950"
            >
              बाकी काम का स्पष्ट विवरण (आवश्यक)
            </label>
            <textarea
              id="field-remaining-work"
              required
              minLength={4}
              rows={2}
              value={remainingWork}
              onChange={(e) => setRemainingWork(e.target.value)}
              placeholder="कौन-सी गली या हिस्सा अभी साफ़ होना बाकी है?"
              className="mt-1 w-full rounded-md border border-red-300 bg-red-50/30 px-3 py-2 text-base"
            />
          </div>
        ) : null}

        <button
          type="submit"
          disabled={!canSubmit}
          className="min-h-12 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-emerald-900 disabled:opacity-50"
        >
          {isSubmitting ? "रिपोर्ट भेजी जा रही है..." : "जाँच के लिए भेजें"}
        </button>
      </form>
    </div>
  );
}
