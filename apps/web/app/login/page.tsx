"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { mapLoginErrorToHindi } from "../../lib/api";
import { getSupabaseBrowserClient } from "../../lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function restoreSession() {
      try {
        const supabase = getSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (active && data.session) {
          router.replace("/cases");
          return;
        }
      } catch (err) {
        if (active && err instanceof Error) {
          setErrorMessage(mapLoginErrorToHindi(err.message));
        }
      } finally {
        if (active) {
          setCheckingSession(false);
        }
      }
    }

    void restoreSession();
    return () => {
      active = false;
    };
  }, [router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) {
      return;
    }

    setErrorMessage(null);
    setSubmitting(true);
    try {
      const supabase = getSupabaseBrowserClient();
      const { data, error } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (error) {
        setErrorMessage(mapLoginErrorToHindi(error.message));
        return;
      }
      if (!data.session) {
        setErrorMessage("सत्र शुरू नहीं हो सका। कृपया फिर से प्रयास करें।");
        return;
      }
      router.replace("/cases");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "unknown_error";
      setErrorMessage(mapLoginErrorToHindi(msg));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-svh max-w-3xl items-center px-4 py-8 sm:px-10 sm:py-12">
      <section className="w-full border-t-4 border-emerald-800 bg-white px-5 py-8 shadow-sm sm:px-10 sm:py-12">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="text-sm font-semibold text-emerald-900">सफाई साथी · लखनऊ</p>
          <Link
            href="/"
            className="text-sm font-medium text-emerald-900 underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900"
          >
            मुख्य पृष्ठ
          </Link>
        </div>

        <h1 className="mt-3 text-3xl leading-tight font-bold sm:text-4xl">
          कार्यक्षेत्र में लॉगिन करें
        </h1>
        <p className="mt-2 text-base leading-relaxed text-emerald-950/80">
          केवल पहले से तय निरीक्षक और फील्ड खातों के लिए। नया पंजीकरण बंद है।
        </p>

        <p
          role="note"
          className="mt-5 rounded border border-amber-200 bg-amber-50 px-4 py-3 text-sm leading-relaxed text-amber-950"
        >
          <strong>अभ्यास के लिए।</strong> यहाँ सिर्फ़ काल्पनिक जानकारी है।
        </p>

        {checkingSession ? (
          <p className="mt-6 text-base font-medium text-emerald-900" role="status">
            मौजूदा सत्र जाँचा जा रहा है...
          </p>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-5" noValidate>
            <div>
              <label
                htmlFor="login-email"
                className="block text-base font-semibold text-emerald-950"
              >
                ईमेल
              </label>
              <input
                id="login-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={submitting}
                placeholder="inspector@safai-saathi.example"
                className="mt-1.5 block min-h-11 w-full rounded-md border border-emerald-900/25 bg-white px-3.5 py-2.5 text-base text-emerald-950 placeholder:text-emerald-950/45 focus:border-emerald-800 focus:outline-2 focus:outline-offset-1 focus:outline-emerald-800 disabled:bg-emerald-950/5"
              />
            </div>

            <div>
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="login-password"
                  className="block text-base font-semibold text-emerald-950"
                >
                  पासवर्ड
                </label>
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="min-h-9 rounded px-2 text-sm font-medium text-emerald-900 underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900"
                >
                  {showPassword ? "पासवर्ड छिपाएँ" : "पासवर्ड दिखाएँ"}
                </button>
              </div>
              <input
                id="login-password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={submitting}
                className="mt-1.5 block min-h-11 w-full rounded-md border border-emerald-900/25 bg-white px-3.5 py-2.5 text-base text-emerald-950 focus:border-emerald-800 focus:outline-2 focus:outline-offset-1 focus:outline-emerald-800 disabled:bg-emerald-950/5"
              />
            </div>

            {errorMessage ? (
              <div
                role="alert"
                aria-live="polite"
                className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm font-medium leading-relaxed text-red-950"
              >
                {errorMessage}
              </div>
            ) : null}

            <button
              type="submit"
              disabled={submitting || !email.trim() || !password}
              className="flex min-h-11 w-full items-center justify-center rounded-md bg-emerald-800 px-5 py-3 text-base font-semibold text-white transition hover:bg-emerald-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900 disabled:cursor-not-allowed disabled:bg-emerald-800/50"
            >
              {submitting ? "जाँच हो रही है..." : "लॉगिन करें"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
