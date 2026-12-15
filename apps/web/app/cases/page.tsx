"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  fetchMe,
  formatRoleLabel,
  mapApiErrorToHindi,
  type MeProfile,
} from "../../lib/api";
import { getSupabaseBrowserClient } from "../../lib/supabase";

type LoadState =
  | { kind: "loading" }
  | { kind: "ready"; profile: MeProfile }
  | { kind: "error"; message: string; retryable: boolean };

async function resolveWorkspaceState(
  signal?: AbortSignal,
): Promise<LoadState | "redirect_login"> {
  try {
    const supabase = getSupabaseBrowserClient();
    const { data } = await supabase.auth.getSession();
    const session = data.session;
    if (!session) {
      return "redirect_login";
    }

    try {
      const profile = await fetchMe(session.access_token, signal);
      return { kind: "ready", profile };
    } catch (err) {
      if (signal?.aborted) {
        return { kind: "loading" };
      }
      const mapped = mapApiErrorToHindi(err);
      if (mapped.needsLogin) {
        const refreshed = await supabase.auth.refreshSession();
        const freshToken = refreshed.data.session?.access_token;
        if (freshToken) {
          try {
            const profile = await fetchMe(freshToken, signal);
            return { kind: "ready", profile };
          } catch (retryErr) {
            if (signal?.aborted) {
              return { kind: "loading" };
            }
            const retryMapped = mapApiErrorToHindi(retryErr);
            if (!retryMapped.needsLogin) {
              return {
                kind: "error",
                message: retryMapped.message,
                retryable: retryMapped.retryable,
              };
            }
          }
        }
        await supabase.auth.signOut();
        return "redirect_login";
      }
      return {
        kind: "error",
        message: mapped.message,
        retryable: mapped.retryable,
      };
    }
  } catch {
    return {
      kind: "error",
      message: "सत्र की जाँच नहीं हो सकी। कृपया फिर से लॉगिन करें।",
      retryable: false,
    };
  }
}

export default function CasesShellPage() {
  const router = useRouter();
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [signingOut, setSigningOut] = useState(false);

  const applyResolvedState = useCallback(
    (next: LoadState | "redirect_login") => {
      if (next === "redirect_login") {
        setState({ kind: "loading" });
        router.replace("/login");
        return;
      }
      setState(next);
    },
    [router],
  );

  useEffect(() => {
    const controller = new AbortController();

    async function syncWorkspace() {
      const next = await resolveWorkspaceState(controller.signal);
      if (!controller.signal.aborted) {
        applyResolvedState(next);
      }
    }

    void syncWorkspace();

    let unsubscribe: (() => void) | undefined;
    try {
      const supabase = getSupabaseBrowserClient();
      const {
        data: { subscription },
      } = supabase.auth.onAuthStateChange((event, session) => {
        if (event === "SIGNED_OUT" || !session) {
          setState({ kind: "loading" });
          router.replace("/login");
        }
      });
      unsubscribe = () => subscription.unsubscribe();
    } catch {
      // Missing config handled by resolveWorkspaceState.
    }

    function handlePageShow(event: PageTransitionEvent) {
      if (event.persisted) {
        void syncWorkspace();
      }
    }
    window.addEventListener("pageshow", handlePageShow);

    return () => {
      controller.abort();
      unsubscribe?.();
      window.removeEventListener("pageshow", handlePageShow);
    };
  }, [applyResolvedState, router]);

  async function handleRetry() {
    setState({ kind: "loading" });
    const next = await resolveWorkspaceState();
    applyResolvedState(next);
  }

  async function handleSignOut() {
    if (signingOut) {
      return;
    }
    setSigningOut(true);
    setState({ kind: "loading" });
    try {
      const supabase = getSupabaseBrowserClient();
      await supabase.auth.signOut();
    } finally {
      setSigningOut(false);
      router.replace("/login");
    }
  }

  return (
    <main className="mx-auto min-h-svh max-w-3xl px-4 py-6 sm:px-10 sm:py-10">
      <header className="border-t-4 border-emerald-800 bg-white px-5 py-5 shadow-sm sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-emerald-900">सफाई साथी</p>
            <h1 className="mt-1 text-2xl font-bold sm:text-3xl">
              {state.kind === "ready"
                ? state.profile.workspace.label
                : "कार्यक्षेत्र जाँच"}
            </h1>
          </div>

          <button
            type="button"
            onClick={handleSignOut}
            disabled={signingOut}
            className="min-h-11 rounded-md border border-emerald-900/30 bg-white px-4 py-2 text-sm font-semibold text-emerald-950 transition hover:bg-emerald-950/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900 disabled:opacity-50"
          >
            {signingOut ? "लॉगआउट हो रहा है..." : "लॉगआउट"}
          </button>
        </div>

        <p
          role="note"
          className="mt-4 rounded border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm leading-relaxed text-amber-950"
        >
          <strong>अभ्यास के लिए।</strong> यहाँ सिर्फ़ काल्पनिक जानकारी है।
        </p>
      </header>

      <section className="mt-5 bg-white px-5 py-6 shadow-sm sm:px-8">
        {state.kind === "loading" ? (
          <p className="text-base font-medium text-emerald-900" role="status">
            खाता और कार्यक्षेत्र जाँचा जा रहा है...
          </p>
        ) : null}

        {state.kind === "error" ? (
          <div role="alert" aria-live="polite" className="space-y-4">
            <p className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-base font-medium leading-relaxed text-red-950">
              {state.message}
            </p>
            {state.retryable ? (
              <button
                type="button"
                onClick={() => void handleRetry()}
                className="min-h-11 rounded-md bg-emerald-800 px-5 py-2.5 text-base font-semibold text-white transition hover:bg-emerald-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900"
              >
                फिर से प्रयास करें
              </button>
            ) : null}
          </div>
        ) : null}

        {state.kind === "ready" ? (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-emerald-950/10 pb-4">
              <div>
                <p className="text-sm text-emerald-950/70">सक्रिय अधिकारी</p>
                <p className="mt-0.5 text-lg font-bold text-emerald-950">
                  {state.profile.displayName}
                </p>
              </div>
              <span className="inline-flex items-center rounded-full bg-emerald-100 px-3.5 py-1.5 text-sm font-semibold text-emerald-950">
                {formatRoleLabel(state.profile.role)}
              </span>
            </div>

            <div className="rounded-md border border-emerald-900/15 bg-emerald-50/40 p-4">
              <h2 className="text-base font-bold text-emerald-950">
                शिकायत सूची (अगला चरण)
              </h2>
              <p className="mt-1.5 text-base leading-relaxed text-emerald-950/85">
                आपका वार्ड कार्यक्षेत्र सुरक्षित रूप से जुड़ गया है। अगले चरण में यहाँ
                कूड़ा न उठने की प्राथमिकता सूची और जाँच कार्रवाई दिखेगी।
              </p>
            </div>
          </div>
        ) : null}
      </section>
    </main>
  );
}
