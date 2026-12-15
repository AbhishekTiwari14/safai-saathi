"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { getSupabaseBrowserClient } from "./supabase";

export type SessionStatus =
  | { kind: "loading" }
  | { kind: "ready"; accessToken: string }
  | { kind: "error"; message: string };

export function useAuthSession() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [sessionState, setSessionState] = useState<SessionStatus>({
    kind: "loading",
  });

  const redirectToLogin = useCallback(() => {
    queryClient.clear();
    setSessionState({ kind: "loading" });
    router.replace("/login");
  }, [queryClient, router]);

  useEffect(() => {
    let active = true;

    async function syncSession() {
      try {
        const supabase = getSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!active) {
          return;
        }
        if (!data.session) {
          redirectToLogin();
          return;
        }
        setSessionState({
          kind: "ready",
          accessToken: data.session.access_token,
        });
      } catch {
        if (active) {
          setSessionState({
            kind: "error",
            message: "सत्र की जाँच नहीं हो सकी। कृपया फिर से लॉगिन करें।",
          });
        }
      }
    }

    void syncSession();

    let unsubscribe: (() => void) | undefined;
    try {
      const supabase = getSupabaseBrowserClient();
      const {
        data: { subscription },
      } = supabase.auth.onAuthStateChange((event, session) => {
        if (event === "SIGNED_OUT" || !session) {
          redirectToLogin();
        } else {
          setSessionState({
            kind: "ready",
            accessToken: session.access_token,
          });
        }
      });
      unsubscribe = () => subscription.unsubscribe();
    } catch {
      // Handled above.
    }

    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) {
        void syncSession();
      }
    }
    window.addEventListener("pageshow", onPageShow);

    return () => {
      active = false;
      unsubscribe?.();
      window.removeEventListener("pageshow", onPageShow);
    };
  }, [redirectToLogin]);

  const refreshAccessToken = useCallback(async (): Promise<string | null> => {
    try {
      const supabase = getSupabaseBrowserClient();
      const { data } = await supabase.auth.refreshSession();
      const token = data.session?.access_token ?? null;
      if (token) {
        setSessionState({ kind: "ready", accessToken: token });
        return token;
      }
      await supabase.auth.signOut();
      redirectToLogin();
      return null;
    } catch {
      redirectToLogin();
      return null;
    }
  }, [redirectToLogin]);

  const signOut = useCallback(async () => {
    queryClient.clear();
    setSessionState({ kind: "loading" });
    try {
      const supabase = getSupabaseBrowserClient();
      await supabase.auth.signOut();
    } finally {
      router.replace("/login");
    }
  }, [queryClient, router]);

  return { sessionState, refreshAccessToken, signOut, redirectToLogin };
}
