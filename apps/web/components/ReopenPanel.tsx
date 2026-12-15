"use client";

import { RotateCcw } from "lucide-react";
import { useState } from "react";
import {
  type CaseActionBody,
  type CaseDetailResponse,
  formatFeedbackLabel,
} from "../lib/api";

interface ReopenPanelProps {
  detail: CaseDetailResponse;
  isSubmitting: boolean;
  onReopen: (body: CaseActionBody) => void;
}

export function ReopenPanel({
  detail,
  isSubmitting,
  onReopen,
}: ReopenPanelProps) {
  const { complaint, events } = detail;
  const approveEvent = [...events]
    .reverse()
    .find((ev) => ev.action === "APPROVE");

  const [disputedFeedback, setDisputedFeedback] = useState("");
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);

  return (
    <div className="mt-4 space-y-4">
      <div className="rounded-md border border-emerald-900/15 bg-emerald-50/40 p-3.5 text-sm leading-relaxed text-emerald-950">
        <p>
          <strong>नागरिक प्रतिक्रिया स्थिति:</strong>{" "}
          {formatFeedbackLabel(complaint.feedback)}
        </p>
        {approveEvent?.reason ? (
          <p className="mt-1.5">
            <strong>दर्ज निस्तारण संदेश:</strong> {approveEvent.reason}
          </p>
        ) : null}
      </div>

      <form
        className="space-y-3.5 border-t border-emerald-950/10 pt-3.5"
        onSubmit={(e) => {
          e.preventDefault();
          if (!confirmed) {
            return;
          }
          onReopen({
            requestId: crypto.randomUUID(),
            expectedVersion: complaint.version,
            action: "REOPEN",
            payload: { reason, disputedFeedback },
          });
        }}
      >
        <h3 className="text-sm font-bold text-emerald-950">
          असहमति पर शिकायत फिर खोलें
        </h3>
        <div>
          <label
            htmlFor="reopen-feedback"
            className="block text-sm font-semibold text-emerald-950"
          >
            नागरिक की असहमति / प्रतिक्रिया (आवश्यक)
          </label>
          <textarea
            id="reopen-feedback"
            required
            minLength={4}
            rows={2}
            value={disputedFeedback}
            onChange={(e) => setDisputedFeedback(e.target.value)}
            placeholder="जैसे: निवासी ने बताया कि पीछे की गली के कोने में कचरा अभी शेष है।"
            className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
          />
        </div>
        <div>
          <label
            htmlFor="reopen-reason"
            className="block text-sm font-semibold text-emerald-950"
          >
            पुनः खोलने का कारण (आवश्यक)
          </label>
          <textarea
            id="reopen-reason"
            required
            minLength={4}
            rows={2}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="जैसे: नई फील्ड जाँच और साफ़ गली की पुष्टि आवश्यक है।"
            className="mt-1 w-full rounded-md border border-emerald-900/25 px-3 py-2 text-base"
          />
        </div>
        <label className="flex items-start gap-2.5 text-sm text-emerald-950">
          <input
            type="checkbox"
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
            className="mt-1 h-4 w-4 accent-amber-700"
          />
          <span>
            मैं मूल समय-सीमा और पिछले प्रयास सुरक्षित रखते हुए शिकायत को पुनः
            फील्ड जाँच में भेजने की पुष्टि करता/करती हूँ।
          </span>
        </label>
        <button
          type="submit"
          disabled={
            isSubmitting ||
            !confirmed ||
            disputedFeedback.trim().length < 4 ||
            reason.trim().length < 4
          }
          className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-md bg-amber-700 px-4 py-2.5 text-base font-semibold text-white transition hover:bg-amber-800 disabled:opacity-50"
        >
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
          <span>{isSubmitting ? "दर्ज हो रहा है..." : "शिकायत फिर खोलें"}</span>
        </button>
      </form>
    </div>
  );
}
