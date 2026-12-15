import { afterEach, describe, expect, test, vi } from "vitest";
import {
  ApiError,
  createDemoCase,
  fetchCaseDetail,
  fetchCases,
  fetchMe,
  formatActionLabel,
  formatCompletionLabel,
  formatFeedbackLabel,
  formatIstDateTime,
  formatRemainingTimeHindi,
  formatRoleLabel,
  formatStageLabel,
  mapApiErrorToHindi,
  mapLoginErrorToHindi,
  postCaseAction,
  postCaseAssist,
  uploadEvidence,
} from "../lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("API client and Hindi formatters", () => {
  test("fetchMe, fetchCases, fetchCaseDetail and postCaseAction work with bearer token", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            userId: "u-1",
            displayName: "निरीक्षक राजेश शर्मा",
            role: "inspector",
            workspace: { id: "w-1", label: "गोमती नगर · वार्ड 14" },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            serverTime: "2026-12-15T12:00:00Z",
            counts: {
              openTotal: 1,
              overdue: 0,
              dueSoon: 1,
              newCount: 1,
              waitingCount: 0,
              fieldCount: 0,
              reviewCount: 0,
              resolvedCount: 0,
              rejectedCount: 0,
            },
            items: [],
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            complaint: { id: "c-1", docket: "SS-104" },
            reports: [],
            events: [],
            allowedActions: ["VERIFY"],
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            complaint: { id: "c-1", stage: "FIELD", version: 2 },
            event: { id: "e-1", action: "VERIFY" },
            replayed: false,
          }),
          { status: 200 },
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    const profile = await fetchMe("tok-123");
    expect(profile.workspace.label).toBe("गोमती नगर · वार्ड 14");

    const list = await fetchCases("tok-123", { stage: "NEW", q: "SS-104" });
    expect(list.counts.dueSoon).toBe(1);
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/v1/cases?stage=NEW&q=SS-104",
      expect.objectContaining({ method: "GET", cache: "no-store" }),
    );

    const detail = await fetchCaseDetail("tok-123", "c-1");
    expect(detail.allowedActions).toEqual(["VERIFY"]);

    const act = await postCaseAction("tok-123", "c-1", {
      requestId: "req-1",
      expectedVersion: 1,
      action: "VERIFY",
      payload: {
        locality: "राजाजीपुरम",
        landmark: "शिव मंदिर के पीछे",
        issue: "कूड़ा उठाव बाकी",
      },
    });
    expect(act.replayed).toBe(false);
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

  test("maps errors, stages, actions, and IST SLA times into Hindi", () => {
    expect(formatRoleLabel("inspector")).toBe("सफाई निरीक्षक");
    expect(formatStageLabel("WAITING")).toBe("जानकारी प्रतीक्षित");
    expect(formatActionLabel("VERIFY")).toBe("जाँच कर फील्ड पर भेजा");
    expect(formatRemainingTimeHindi("DUE_SOON", 2100, "NEW")).toBe("35 मिनट बाकी");
    expect(formatRemainingTimeHindi("OVERDUE", -5400, "NEW")).toBe(
      "1 घंटे 30 मिनट देरी से",
    );
    expect(formatIstDateTime("2026-12-15T12:00:00Z")).toContain("IST");

    expect(mapLoginErrorToHindi("Invalid login credentials")).toContain(
      "ईमेल या पासवर्ड गलत",
    );
    expect(mapApiErrorToHindi(new ApiError(409, "stale_version"))).toMatchObject({
      conflict: true,
      retryable: false,
    });
    expect(mapApiErrorToHindi(new ApiError(401, "token_expired"))).toMatchObject({
      needsLogin: true,
    });
    expect(mapApiErrorToHindi(new ApiError(0, "backend_unavailable"))).toMatchObject({
      retryable: true,
    });
    expect(formatCompletionLabel("partial")).toContain("आंशिक");
    expect(formatFeedbackLabel("DISPUTED")).toContain("असहमत");
    expect(mapApiErrorToHindi(new ApiError(422, "image_too_large")).message).toContain(
      "2 MB",
    );
    expect(
      mapApiErrorToHindi(new ApiError(422, "incomplete_report_cannot_approve")).message,
    ).toContain("स्वीकृत नहीं");
  });

  test("uploadEvidence and createDemoCase send bearer token and parse JSON", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "ev-1",
            complaintId: "c-1",
            kind: "field",
            mediaType: "image/jpeg",
            byteCount: 12000,
            sha256: "abc",
            createdAt: "2026-12-15T12:00:00Z",
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: "c-201", docket: "SS-201" }), {
          status: 200,
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const file = new File([new Uint8Array([1, 2, 3])], "lane.jpg", {
      type: "image/jpeg",
    });
    const ev = await uploadEvidence("tok-1", "c-1", file, "field");
    expect(ev.id).toBe("ev-1");

    const demo = await createDemoCase("tok-1", "temple_lane");
    expect(demo.docket).toBe("SS-201");
  });

  test("postCaseAssist sends task/version and maps AI error codes to Hindi", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          aiRunId: "run-1",
          task: "intake",
          status: "ok",
          cached: false,
          model: "gemini-3.5-flash-lite",
          promptVersion: "intake-v1",
          caseVersion: 1,
          inputHash: "h1",
          latencyMs: 520,
          inputTokens: 200,
          outputTokens: 80,
          graphTrace: ["intake_extract", "grounding_verified"],
          candidates: [],
          result: {
            locality: "राजाजीपुरम",
            landmark: "मंदिर के पीछे गली",
            issue: "कूड़ा उठाव लंबित",
            durationDays: 3,
            missingFields: [],
            possibleRelatedId: null,
            uncertain: false,
            evidenceQuotes: [{ source: "resident_original", quote: "मंदिर के पीछे गली" }],
          },
          message: "तथ्य निकाले गए।",
        }),
        { status: 200 },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const res = await postCaseAssist("tok-1", "c-1", {
      task: "intake",
      expectedVersion: 1,
    });
    expect(res.aiRunId).toBe("run-1");
    expect(res.status).toBe("ok");

    expect(mapApiErrorToHindi(new ApiError(429, "ai_rate_limited")).message).toContain(
      "AI अनुरोध सीमा",
    );
    expect(
      mapApiErrorToHindi(new ApiError(422, "override_reason_required")).message,
    ).toContain("AI द्वारा संदेह");
    expect(
      mapApiErrorToHindi(new ApiError(422, "field_note_required")).message,
    ).toContain("4 अक्षर का फील्ड नोट");
  });
});
