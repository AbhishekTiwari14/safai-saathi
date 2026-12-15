import { afterEach, describe, expect, test, vi } from "vitest";
import {
  ApiError,
  fetchMe,
  formatRoleLabel,
  mapApiErrorToHindi,
  mapLoginErrorToHindi,
} from "../lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("API client and Hindi error mapping", () => {
  test("fetchMe sends bearer token with no-store and parses profile", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          userId: "u-1",
          displayName: "निरीक्षक राजेश शर्मा",
          role: "inspector",
          workspace: { id: "w-1", label: "गोमती नगर · वार्ड 14" },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const profile = await fetchMe("tok-123");
    expect(profile.workspace.label).toBe("गोमती नगर · वार्ड 14");
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/v1/me",
      expect.objectContaining({
        method: "GET",
        cache: "no-store",
        headers: { Authorization: "Bearer tok-123" },
      }),
    );
  });

  test("fetchMe maps HTTP errors and network failures into ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "membership_not_provisioned" }), {
          status: 403,
        }),
      ),
    );
    await expect(fetchMe("tok")).rejects.toMatchObject({
      status: 403,
      code: "membership_not_provisioned",
    });

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network")));
    await expect(fetchMe("tok")).rejects.toMatchObject({
      status: 0,
      code: "backend_unavailable",
    });
  });

  test("maps auth, API errors, and roles into everyday Hindi", () => {
    expect(formatRoleLabel("inspector")).toBe("सफाई निरीक्षक");
    expect(formatRoleLabel("field")).toBe("फील्ड कर्मी");
    expect(mapLoginErrorToHindi("Invalid login credentials")).toContain(
      "ईमेल या पासवर्ड गलत",
    );
    expect(mapApiErrorToHindi(new ApiError(401, "token_expired"))).toMatchObject({
      needsLogin: true,
      retryable: false,
    });
    expect(mapApiErrorToHindi(new ApiError(403, "membership_inactive"))).toMatchObject({
      needsLogin: false,
      retryable: false,
    });
    expect(mapApiErrorToHindi(new ApiError(0, "backend_unavailable"))).toMatchObject({
      needsLogin: false,
      retryable: true,
    });
  });
});
