"use client";

import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { fetchEvidenceBlob } from "../lib/api";

interface PrivateEvidenceImageProps {
  accessToken: string;
  caseId: string;
  evidenceId: string;
  alt: string;
  caption?: string;
  isSample?: boolean;
}

export function PrivateEvidenceImage({
  accessToken,
  caseId,
  evidenceId,
  alt,
  caption,
  isSample = false,
}: PrivateEvidenceImageProps) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [reloadNonce, setReloadNonce] = useState(0);

  const load = useCallback(() => {
    setLoading(true);
    setFailed(false);
    setReloadNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    if (!accessToken || !caseId || !evidenceId) {
      return;
    }
    const controller = new AbortController();
    let createdUrl: string | null = null;

    async function fetchImage() {
      try {
        const blob = await fetchEvidenceBlob(
          accessToken,
          caseId,
          evidenceId,
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        createdUrl = URL.createObjectURL(blob);
        setObjectUrl(createdUrl);
        setLoading(false);
        setFailed(false);
      } catch {
        if (!controller.signal.aborted) {
          setLoading(false);
          setFailed(true);
        }
      }
    }

    void fetchImage();
    return () => {
      controller.abort();
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [accessToken, caseId, evidenceId, reloadNonce]);

  return (
    <figure className="overflow-hidden rounded-md border border-emerald-900/20 bg-stone-100">
      {loading ? (
        <div className="flex h-48 items-center justify-center text-sm font-medium text-emerald-900">
          फ़ोटो लोड हो रही है...
        </div>
      ) : failed || !objectUrl ? (
        <div className="flex h-48 flex-col items-center justify-center gap-2 p-4 text-center">
          <p className="text-sm font-medium text-red-900">
            साक्ष्य फ़ोटो लोड नहीं हो सकी।
          </p>
          <button
            type="button"
            onClick={load}
            className="inline-flex min-h-10 items-center gap-1.5 rounded border border-emerald-900/30 bg-white px-3 py-1.5 text-xs font-semibold text-emerald-950"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>पुनः लोड करें</span>
          </button>
        </div>
      ) : (
        /* eslint-disable-next-line @next/next/no-img-element */
        <img
          src={objectUrl}
          alt={alt}
          className="max-h-72 w-full object-cover"
        />
      )}
      {caption || isSample ? (
        <figcaption className="flex flex-wrap items-center justify-between gap-2 border-t border-emerald-900/10 bg-white px-3 py-2 text-xs text-emerald-950/80">
          <span>{caption ?? "फ़ील्ड साक्ष्य फ़ोटो"}</span>
          {isSample ? (
            <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-950">
              अभ्यास नमूना फ़ोटो
            </span>
          ) : null}
        </figcaption>
      ) : null}
    </figure>
  );
}
