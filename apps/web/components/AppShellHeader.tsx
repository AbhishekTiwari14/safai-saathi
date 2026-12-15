"use client";

import { LogOut } from "lucide-react";
import { formatRoleLabel, type MeProfile } from "../lib/api";

interface AppShellHeaderProps {
  profile: MeProfile | undefined;
  titleOverride?: string;
  signingOut: boolean;
  onSignOut: () => void;
}

export function AppShellHeader({
  profile,
  titleOverride,
  signingOut,
  onSignOut,
}: AppShellHeaderProps) {
  return (
    <header className="border-t-4 border-emerald-800 bg-white px-4 py-4 shadow-sm sm:px-7 sm:py-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-emerald-900">
              सफाई साथी
            </span>
            {profile ? (
              <span className="inline-flex items-center rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-950">
                {formatRoleLabel(profile.role)}
              </span>
            ) : null}
          </div>
          <h1 className="mt-1 text-xl font-bold leading-snug text-emerald-950 sm:text-2xl">
            {titleOverride ?? profile?.workspace.label ?? "कार्यक्षेत्र जाँच"}
          </h1>
          {profile ? (
            <p className="mt-0.5 text-sm text-emerald-950/75">
              {profile.displayName} · {profile.workspace.label}
            </p>
          ) : null}
        </div>

        <button
          type="button"
          onClick={onSignOut}
          disabled={signingOut}
          className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-md border border-emerald-900/30 bg-white px-3.5 py-2 text-sm font-semibold text-emerald-950 transition hover:bg-emerald-950/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900 disabled:opacity-50"
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
          <span>{signingOut ? "लॉगआउट..." : "लॉगआउट"}</span>
        </button>
      </div>

      <p
        role="note"
        className="mt-3 rounded border border-amber-200 bg-amber-50 px-3.5 py-2 text-sm leading-relaxed text-amber-950"
      >
        <strong>अभ्यास के लिए।</strong> यहाँ सिर्फ़ काल्पनिक (सिंथेटिक) जानकारी है।
      </p>
    </header>
  );
}
