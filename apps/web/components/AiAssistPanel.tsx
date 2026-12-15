"use client";

import { AlertTriangle, CheckCircle2, Sparkles } from "lucide-react";
import type { AssistResponse } from "../lib/api";

const SOURCE_LABELS: Record<string, string> = {
  resident_original: "मूल शिकायत",
  additional_info: "अतिरिक्त जानकारी",
  field_note: "फील्ड नोट",
  report_summary: "रिपोर्ट सारांश",
  prior_return: "पिछला वापसी निर्देश",
};

interface AiAssistContainerProps {
  buttonLabel: string;
  helperNote: string;
  loading: boolean;
  disabled?: boolean;
  staleNotice: boolean;
  errorMessage: string | null;
  assist: AssistResponse | null;
  onRun: () => void;
  onApply?: () => void;
  applyLabel?: string;
  applied?: boolean;
  children?: React.ReactNode;
}

export function AiAssistContainer({
  buttonLabel,
  helperNote,
  loading,
  disabled = false,
  staleNotice,
  errorMessage,
  assist,
  onRun,
  onApply,
  applyLabel = "सुझाव फॉर्म में भरें",
  applied = false,
  children,
}: AiAssistContainerProps) {
  const canApply = Boolean(
    onApply &&
      assist &&
      assist.result &&
      (assist.status === "ok" || assist.status === "abstained"),
  );

  return (
    <section
      aria-label="AI सहायक"
      className="rounded-md border border-emerald-800/25 bg-emerald-50/50 p-3.5 text-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-bold text-emerald-950">
          <Sparkles className="h-4 w-4 text-emerald-800" aria-hidden="true" />
          <span>AI सुझाव (निर्णय अधिकारी का)</span>
        </div>
        {assist ? (
          <span className="rounded-full bg-white px-2 py-0.5 text-xs font-medium text-emerald-900">
            {assist.cached ? "कैश से" : assist.model}
          </span>
        ) : null}
      </div>

      <p className="mt-1 text-xs leading-relaxed text-emerald-950/80">
        {helperNote}
      </p>

      <div className="mt-2.5 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={onRun}
          disabled={loading || disabled}
          className="inline-flex min-h-11 items-center gap-2 rounded-md border border-emerald-800 bg-white px-3.5 py-2 text-sm font-semibold text-emerald-950 transition hover:bg-emerald-100/70 disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4 text-emerald-800" aria-hidden="true" />
          <span>{loading ? "AI विश्लेषण चल रहा है..." : buttonLabel}</span>
        </button>

        {canApply ? (
          <button
            type="button"
            onClick={onApply}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-md bg-emerald-800 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-emerald-900"
          >
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            <span>{applied ? "पुनः फॉर्म में भरें" : applyLabel}</span>
          </button>
        ) : null}
      </div>

      {staleNotice ? (
        <p className="mt-2.5 rounded border border-amber-300 bg-amber-50 px-2.5 py-2 text-xs font-medium text-amber-950">
          इनपुट या शिकायत अवस्था बदलने से पिछला AI सुझाव हटा दिया गया है—चाहें तो नया विश्लेषण चलाएँ या सीधे मैनुअल भरें।
        </p>
      ) : null}

      {errorMessage ? (
        <div
          role="status"
          className="mt-2.5 flex items-start gap-2 rounded border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-950"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      ) : null}

      {assist && assist.status !== "ok" ? (
        <div
          role="status"
          className="mt-2.5 flex items-start gap-2 rounded border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-950"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{assist.message}</span>
        </div>
      ) : null}

      {assist && assist.result ? (
        <div className="mt-3 space-y-2.5 border-t border-emerald-900/15 pt-2.5">
          {assist.status === "ok" ? (
            <p className="text-xs font-medium text-emerald-900">{assist.message}</p>
          ) : null}
          {children}
          {applied ? (
            <p className="text-xs font-semibold text-emerald-900">
              ✓ AI सुझाव फॉर्म में भरा गया (AI रन रिकॉर्ड संलग्न)—सबमिट करने से पहले आवश्यकतानुसार सुधारें।
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

export function QuoteList({
  quotes,
}: {
  quotes: Array<{ source: string; quote: string }>;
}) {
  if (!quotes || quotes.length === 0) {
    return null;
  }
  return (
    <div className="space-y-1">
      <p className="text-xs font-bold text-emerald-950/80">स्रोत उद्धरण:</p>
      <ul className="space-y-1">
        {quotes.map((q, idx) => (
          <li
            key={`${q.source}-${idx}`}
            className="rounded border border-emerald-900/15 bg-white px-2.5 py-1.5 text-xs text-emerald-950"
          >
            <span className="font-semibold text-emerald-900">
              [{SOURCE_LABELS[q.source] ?? q.source}]{" "}
            </span>
            “{q.quote}”
          </li>
        ))}
      </ul>
    </div>
  );
}
