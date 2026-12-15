"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Inbox,
  Plus,
  Search,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { AppShellHeader } from "../../components/AppShellHeader";
import {
  createDemoCase,
  fetchCases,
  fetchMe,
  formatIstDateTime,
  formatRemainingTimeHindi,
  formatStageLabel,
  mapApiErrorToHindi,
  type CaseSummary,
} from "../../lib/api";
import { useAuthSession } from "../../lib/useAuthSession";

const STAGE_FILTERS: Array<{ value: string; label: string }> = [
  { value: "OPEN", label: "लंबित (सभी)" },
  { value: "NEW", label: "नया (जाँच बाकी)" },
  { value: "WAITING", label: "जानकारी प्रतीक्षित" },
  { value: "FIELD", label: "फील्ड में" },
  { value: "REVIEW", label: "समीक्षा में" },
  { value: "RESOLVED", label: "निस्तारित" },
  { value: "REJECTED", label: "अस्वीकृत" },
];

function UrgencyBadge({ item }: { item: CaseSummary }) {
  const label = formatRemainingTimeHindi(
    item.urgency,
    item.remainingSeconds,
    item.stage,
  );
  if (item.urgency === "OVERDUE") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-1 text-xs font-bold text-red-900">
        <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{label}</span>
      </span>
    );
  }
  if (item.urgency === "DUE_SOON") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-950">
        <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{label}</span>
      </span>
    );
  }
  if (item.stage === "RESOLVED") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-900">
        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{label}</span>
      </span>
    );
  }
  if (item.stage === "REJECTED") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-stone-200 px-2.5 py-1 text-xs font-semibold text-stone-800">
        <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{label}</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-900">
      <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

function CasesDashboardContent() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const stageParam = (searchParams.get("stage") ?? "OPEN").toUpperCase();
  const queryParam = searchParams.get("q") ?? "";

  const [searchInput, setSearchInput] = useState(queryParam);
  const [signingOut, setSigningOut] = useState(false);
  const [demoNotice, setDemoNotice] = useState<string | null>(null);

  const { sessionState, refreshAccessToken, signOut } = useAuthSession();
  const token = sessionState.kind === "ready" ? sessionState.accessToken : "";

  const meQuery = useQuery({
    queryKey: ["me", token],
    queryFn: ({ signal }) => fetchMe(token, signal),
    enabled: Boolean(token),
  });

  const casesQuery = useQuery({
    queryKey: ["cases", token, stageParam, queryParam],
    queryFn: ({ signal }) =>
      fetchCases(token, { stage: stageParam, q: queryParam }, signal),
    enabled: Boolean(token) && meQuery.isSuccess,
  });

  const addDemoMutation = useMutation({
    mutationFn: () => createDemoCase(token, "temple_lane"),
    onSuccess: async (created) => {
      setDemoNotice(null);
      await queryClient.invalidateQueries({ queryKey: ["cases"] });
      router.push(`/cases/${created.id}`);
    },
    onError: (err) => {
      setDemoNotice(mapApiErrorToHindi(err).message);
    },
  });

  useEffect(() => {
    const err = meQuery.error ?? casesQuery.error;
    if (!err) {
      return;
    }
    const mapped = mapApiErrorToHindi(err);
    if (mapped.needsLogin) {
      void refreshAccessToken();
    }
  }, [casesQuery.error, meQuery.error, refreshAccessToken]);

  function updateFilters(nextStage: string, nextQuery: string) {
    const params = new URLSearchParams();
    if (nextStage && nextStage !== "OPEN") {
      params.set("stage", nextStage);
    }
    if (nextQuery.trim()) {
      params.set("q", nextQuery.trim());
    }
    const qs = params.toString();
    router.replace(qs ? `/cases?${qs}` : "/cases");
  }

  async function handleSignOut() {
    setSigningOut(true);
    await signOut();
    setSigningOut(false);
  }

  const activeError =
    sessionState.kind === "error"
      ? { message: sessionState.message, retryable: false }
      : meQuery.error
        ? mapApiErrorToHindi(meQuery.error)
        : casesQuery.error
          ? mapApiErrorToHindi(casesQuery.error)
          : null;

  const isLoading =
    sessionState.kind === "loading" ||
    meQuery.isLoading ||
    (meQuery.isSuccess && casesQuery.isLoading);

  const counts = casesQuery.data?.counts;
  const items = casesQuery.data?.items ?? [];

  return (
    <main className="mx-auto min-h-svh max-w-4xl px-3.5 py-5 sm:px-8 sm:py-8">
      <AppShellHeader
        profile={meQuery.data}
        titleOverride="आज का काम · शिकायत सूची"
        signingOut={signingOut}
        onSignOut={() => void handleSignOut()}
      />

      {counts ? (
        <section
          aria-label="प्राथमिकता सारांश"
          className="mt-4 grid grid-cols-3 gap-2.5 sm:gap-4"
        >
          <div className="rounded-md border border-red-200 bg-white p-3 shadow-xs sm:p-4">
            <p className="text-xs font-semibold text-red-900 sm:text-sm">
              समय पार
            </p>
            <p className="mt-1 text-2xl font-bold text-red-700 sm:text-3xl">
              {counts.overdue}
            </p>
          </div>
          <div className="rounded-md border border-amber-200 bg-white p-3 shadow-xs sm:p-4">
            <p className="text-xs font-semibold text-amber-950 sm:text-sm">
              2 घंटे में देय
            </p>
            <p className="mt-1 text-2xl font-bold text-amber-800 sm:text-3xl">
              {counts.dueSoon}
            </p>
          </div>
          <div className="rounded-md border border-emerald-200 bg-white p-3 shadow-xs sm:p-4">
            <p className="text-xs font-semibold text-emerald-950 sm:text-sm">
              कुल लंबित
            </p>
            <p className="mt-1 text-2xl font-bold text-emerald-900 sm:text-3xl">
              {counts.openTotal}
            </p>
          </div>
        </section>
      ) : null}

      <section className="mt-4 rounded-md bg-white p-4 shadow-sm sm:p-6">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            updateFilters(stageParam, searchInput);
          }}
          className="flex flex-col gap-2.5 sm:flex-row"
        >
          <div className="relative flex-1">
            <label htmlFor="case-search" className="sr-only">
              डॉकेट या मोहल्ला खोजें
            </label>
            <Search
              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-emerald-950/50"
              aria-hidden="true"
            />
            <input
              id="case-search"
              type="search"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                if (!e.target.value.trim() && queryParam) {
                  updateFilters(stageParam, "");
                }
              }}
              placeholder="डॉकेट (SS-104) या मोहल्ला खोजें"
              className="min-h-11 w-full rounded-md border border-emerald-900/25 bg-white pr-3 pl-9 text-base text-emerald-950 placeholder:text-emerald-950/45 focus:border-emerald-800 focus:outline-2 focus:outline-offset-1 focus:outline-emerald-800"
            />
          </div>
          <button
            type="submit"
            className="min-h-11 shrink-0 rounded-md bg-emerald-800 px-5 py-2.5 text-base font-semibold text-white transition hover:bg-emerald-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900"
          >
            खोजें
          </button>
        </form>

        <div
          role="group"
          aria-label="स्थिति फ़िल्टर"
          className="mt-3.5 flex flex-wrap items-center justify-between gap-2"
        >
          <div className="flex flex-wrap gap-2">
            {STAGE_FILTERS.map((f) => {
              const active = stageParam === f.value;
              return (
                <button
                  key={f.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => updateFilters(f.value, searchInput)}
                  className={`min-h-10 rounded-full px-3.5 py-1.5 text-sm font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900 ${
                    active
                      ? "bg-emerald-800 text-white"
                      : "border border-emerald-900/20 bg-emerald-50/40 text-emerald-950 hover:bg-emerald-100/70"
                  }`}
                >
                  {f.label}
                </button>
              );
            })}
          </div>
          {meQuery.data?.role === "inspector" ? (
            <button
              type="button"
              disabled={addDemoMutation.isPending}
              onClick={() => void addDemoMutation.mutate()}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-md border border-emerald-800/40 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-950 transition hover:bg-emerald-100 disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                {addDemoMutation.isPending
                  ? "नया केस जुड़ रहा है..."
                  : "नया अभ्यास केस जोड़ें"}
              </span>
            </button>
          ) : null}
        </div>
        {demoNotice ? (
          <p role="alert" className="mt-2.5 text-sm font-medium text-red-900">
            {demoNotice}
          </p>
        ) : null}

        <div className="mt-5">
          {isLoading ? (
            <p className="py-6 text-base font-medium text-emerald-900" role="status">
              शिकायतें लोड हो रही हैं...
            </p>
          ) : activeError ? (
            <div role="alert" aria-live="polite" className="space-y-3 py-2">
              <p className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-base font-medium text-red-950">
                {activeError.message}
              </p>
              {activeError.retryable ? (
                <button
                  type="button"
                  onClick={() => {
                    void meQuery.refetch();
                    void casesQuery.refetch();
                  }}
                  className="min-h-11 rounded-md bg-emerald-800 px-5 py-2.5 text-base font-semibold text-white hover:bg-emerald-900"
                >
                  फिर से प्रयास करें
                </button>
              ) : null}
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-md border border-emerald-900/15 bg-emerald-50/30 px-4 py-8 text-center">
              <Inbox
                className="mx-auto h-7 w-7 text-emerald-900/60"
                aria-hidden="true"
              />
              <p className="mt-2 text-base font-semibold text-emerald-950">
                इस फ़िल्टर में कोई शिकायत नहीं मिली।
              </p>
            </div>
          ) : (
            <ul className="space-y-3">
              {items.map((item) => (
                <li
                  key={item.id}
                  className={`rounded-md border p-4 transition ${
                    item.urgency === "OVERDUE"
                      ? "border-red-300 bg-red-50/30"
                      : item.urgency === "DUE_SOON"
                        ? "border-amber-300 bg-amber-50/30"
                        : "border-emerald-900/15 bg-white"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-bold tracking-wide text-emerald-900">
                          {item.docket}
                        </span>
                        <span className="rounded bg-emerald-950/10 px-2 py-0.5 text-xs font-semibold text-emerald-950">
                          {formatStageLabel(item.stage)}
                        </span>
                        {item.reopenedCount > 0 ? (
                          <span className="rounded bg-purple-100 px-2 py-0.5 text-xs font-semibold text-purple-950">
                            पुनः खुली
                          </span>
                        ) : null}
                      </div>

                      <h2 className="mt-1.5 text-lg font-bold leading-snug text-emerald-950">
                        {item.locality ?? "स्थान अधूरा — पुष्टि बाकी"}
                        {item.landmark ? ` · ${item.landmark}` : ""}
                      </h2>

                      <p className="mt-1 text-base leading-relaxed text-emerald-950/85">
                        {item.issue}
                      </p>
                      <p className="mt-1.5 text-xs text-emerald-950/65">
                        स्रोत: {item.source} · प्राप्त: {formatIstDateTime(item.receivedAt)}
                      </p>
                    </div>

                    <UrgencyBadge item={item} />
                  </div>

                  <div className="mt-3.5 flex justify-end">
                    <Link
                      href={`/cases/${item.id}`}
                      className="inline-flex min-h-11 items-center gap-1.5 rounded-md bg-emerald-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900"
                    >
                      <span>
                        {item.stage === "NEW" || item.stage === "WAITING"
                          ? "जाँच करें"
                          : "विवरण देखें"}
                      </span>
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </main>
  );
}

export default function CasesPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto min-h-svh max-w-4xl px-4 py-8">
          <p className="text-base font-medium text-emerald-900" role="status">
            कार्यक्षेत्र लोड हो रहा है...
          </p>
        </main>
      }
    >
      <CasesDashboardContent />
    </Suspense>
  );
}
