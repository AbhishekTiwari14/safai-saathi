import { expect, test } from "@playwright/test";

const MOCK_JWT =
  "eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI2MjVlMTAwYS02YjQzLTQxNTItOWZlMi00MGFjZmJmY2M1NDMifQ.sig";

const MOCK_CASE_ID = "11111111-1111-4111-8111-111111111201";

// 1x1 JPEG bytes for mocked evidence retrieval rendering in browser.
const TINY_JPEG_BYTES = Buffer.from(
  "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=",
  "base64",
);

test("full P4 browser journey NEW -> FIELD -> REVIEW -> FIELD -> REVIEW -> RESOLVED -> FIELD with logout and Back check", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });

  await page.route("**/auth/v1/token?grant_type=password", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        access_token: MOCK_JWT,
        token_type: "bearer",
        expires_in: 3600,
        refresh_token: "mock-refresh",
        user: {
          id: "625e100a-6b43-4152-9fe2-40acfbfcc543",
          email: "inspector@safai-saathi.example",
        },
      }),
    });
  });

  await page.route("**/auth/v1/logout**", async (route) => {
    await route.fulfill({ status: 204, body: "" });
  });

  await page.route("**/v1/me", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        userId: "625e100a-6b43-4152-9fe2-40acfbfcc543",
        displayName: "निरीक्षक राजेश शर्मा",
        role: "inspector",
        workspace: {
          id: "3234b965-3fc9-4747-9a54-5614ff163db0",
          label: "गोमती नगर · वार्ड 14",
        },
      }),
    });
  });

  let stage: "NEW" | "FIELD" | "REVIEW" | "RESOLVED" = "NEW";
  let version = 1;
  let feedback = "NONE";
  let reopenedCount = 0;
  let evCounter = 0;
  const reports: Array<Record<string, unknown>> = [];
  const events: Array<Record<string, unknown>> = [
    {
      id: "e-1",
      seq: 1,
      actorId: "625e100a-6b43-4152-9fe2-40acfbfcc543",
      actorName: "निरीक्षक राजेश शर्मा",
      action: "CREATED",
      fromStage: null,
      toStage: "NEW",
      reason: null,
      reportId: null,
      aiRunId: null,
      details: {},
      createdAt: "2026-12-14T12:00:00Z",
    },
  ];

  const makeComplaint = () => ({
    id: MOCK_CASE_ID,
    docket: "SS-201",
    locality: "गोमती नगर · विनीत खंड",
    landmark: "हनुमान मंदिर के पीछे वाली गली",
    issue: "मंदिर के पीछे गली में कूड़ा",
    source: "हेल्पलाइन",
    residentName: "श्रीमती सरला देवी",
    stage,
    urgency: "DUE_SOON",
    remainingSeconds: 2100,
    receivedAt: "2026-12-14T12:00:00Z",
    dueAt: "2026-12-15T12:00:00Z",
    version,
    feedback,
    reopenedCount,
    possibleDuplicateDocket: null,
    originalText:
      "गाड़ी मेन रोड से रोज़ जाती है, पर मंदिर के पीछे वाली गली में तीन दिन से नहीं आई।",
    updatedAt: "2026-12-15T12:00:00Z",
  });

  await page.route(`**/v1/cases/${MOCK_CASE_ID}/evidence`, async (route) => {
    evCounter += 1;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: `ev-${evCounter}`,
        complaintId: MOCK_CASE_ID,
        kind: "field",
        mediaType: "image/jpeg",
        byteCount: 15000,
        sha256: "abc",
        createdAt: "2026-12-15T12:00:00Z",
      }),
    });
  });

  await page.route(`**/v1/cases/${MOCK_CASE_ID}/evidence/**`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "image/jpeg",
      body: TINY_JPEG_BYTES,
    });
  });

  await page.route(`**/v1/cases/${MOCK_CASE_ID}/actions`, async (route) => {
    const body = route.request().postDataJSON() as {
      action: string;
      payload: Record<string, unknown>;
    };
    const prev = stage;
    version += 1;
    if (body.action === "VERIFY") {
      stage = "FIELD";
    } else if (body.action === "SUBMIT_REPORT") {
      stage = "REVIEW";
      reports.push({
        id: `r-${reports.length + 1}`,
        attempt: reports.length + 1,
        originalNote: body.payload.originalNote,
        confirmedSummary: body.payload.confirmedSummary,
        completion: body.payload.completion,
        remainingWork: body.payload.remainingWork ?? null,
        evidenceId: body.payload.evidenceId,
        submittedBy: "625e100a-6b43-4152-9fe2-40acfbfcc543",
        submittedAt: "2026-12-15T12:00:00Z",
      });
    } else if (body.action === "RETURN") {
      stage = "FIELD";
    } else if (body.action === "APPROVE") {
      stage = "RESOLVED";
      feedback = "PENDING";
    } else if (body.action === "REOPEN") {
      stage = "FIELD";
      feedback = "DISPUTED";
      reopenedCount += 1;
    }

    const ev = {
      id: `e-${events.length + 1}`,
      seq: events.length + 1,
      actorId: "625e100a-6b43-4152-9fe2-40acfbfcc543",
      actorName: "निरीक्षक राजेश शर्मा",
      action: body.action,
      fromStage: prev,
      toStage: stage,
      reason:
        (body.payload.reason as string | undefined) ??
        (body.payload.resolutionMessage as string | undefined) ??
        null,
      reportId: null,
      aiRunId: null,
      details: body.payload,
      createdAt: "2026-12-15T12:00:00Z",
    };
    events.push(ev);
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        complaint: makeComplaint(),
        event: ev,
        replayed: false,
      }),
    });
  });

  await page.route(`**/v1/cases/${MOCK_CASE_ID}`, async (route) => {
    const allowed: Record<string, string[]> = {
      NEW: ["VERIFY", "REQUEST_INFO", "REJECT"],
      FIELD: ["SUBMIT_REPORT"],
      REVIEW: ["RETURN", "APPROVE", "REJECT"],
      RESOLVED: ["REOPEN"],
    };
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        complaint: makeComplaint(),
        reports,
        events,
        allowedActions: allowed[stage] ?? [],
      }),
    });
  });

  await page.route("**/v1/cases?*", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        serverTime: "2026-12-15T11:25:00Z",
        counts: {
          openTotal: 1,
          overdue: 0,
          dueSoon: 1,
          newCount: stage === "NEW" ? 1 : 0,
          waitingCount: 0,
          fieldCount: stage === "FIELD" ? 1 : 0,
          reviewCount: stage === "REVIEW" ? 1 : 0,
          resolvedCount: stage === "RESOLVED" ? 1 : 0,
          rejectedCount: 0,
        },
        items: [makeComplaint()],
      }),
    });
  });

  // Navigate to SS-201 and test Stage 1 AI assist + accept + edit
  await page.route(`**/v1/cases/${MOCK_CASE_ID}/assist`, async (route) => {
    const body = route.request().postDataJSON() as { task: string; draftNote?: string };
    if (body.task === "intake") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          aiRunId: "22222222-2222-4222-8222-222222222201",
          task: "intake",
          status: "ok",
          cached: false,
          model: "gemini-3.5-flash-lite",
          promptVersion: "intake-v1",
          caseVersion: version,
          inputHash: "h-intake",
          latencyMs: 500,
          inputTokens: 180,
          outputTokens: 70,
          graphTrace: ["intake_extract", "grounding_verified"],
          candidates: [],
          result: {
            locality: "गोमती नगर · विनीत खंड",
            landmark: "हनुमान मंदिर के पीछे वाली गली",
            issue: "तीन दिन से कूड़ा उठाव लंबित",
            durationDays: 3,
            missingFields: [],
            possibleRelatedId: null,
            uncertain: false,
            evidenceQuotes: [
              {
                source: "resident_original",
                quote: "मंदिर के पीछे वाली गली में तीन दिन से नहीं आई",
              },
            ],
          },
          message: "AI ने मूल शिकायत से तथ्य निकाले हैं।",
        }),
      });
      return;
    }
    if (body.task === "field") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          aiRunId: "22222222-2222-4222-8222-222222222202",
          task: "field",
          status: "ok",
          cached: false,
          model: "gemini-3.5-flash-lite",
          promptVersion: "field-v1",
          caseVersion: version,
          inputHash: "h-field",
          latencyMs: 600,
          inputTokens: 210,
          outputTokens: 90,
          graphTrace: ["field_draft", "grounding_verified"],
          candidates: [],
          result: {
            summary: "मेन रोड साफ़ हो गई है, पीछे की गली अभी बाकी है।",
            completion: "partial",
            workDone: "मेन रोड साफ़",
            remainingWork: "मंदिर के पीछे वाली गली की सफ़ाई बाकी है।",
            suggestedNextAction: "छोटी गाड़ी भेजें",
            missingOrUncertain: [],
            fieldQuotes: [body.draftNote ?? "मेन रोड साफ़ है, गली बाकी है।"],
          },
          message: "AI ने फील्ड नोट से ड्राफ्ट तैयार किया है।",
        }),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        aiRunId: "22222222-2222-4222-8222-222222222203",
        task: "review",
        status: "ok",
        cached: false,
        model: "gemini-3.5-flash-lite",
        promptVersion: "review-v1",
        caseVersion: version,
        inputHash: "h-review",
        latencyMs: 750,
        inputTokens: 290,
        outputTokens: 110,
        graphTrace: [
          "load_snapshot",
          "analyze_multimodal",
          "reconcile_and_validate",
          "finalize_concern",
        ],
        candidates: [],
        result: {
          hasConcern: true,
          route: "concern",
          reportedCompletion: "partial",
          visualObservation: "मुख्य सड़क के किनारे कचरा शेष दिख रहा है।",
          photoVisibility: "relevant",
          remainingWork: "मंदिर के पीछे वाली गली की सफ़ाई बाकी है।",
          locationUncertainty: "फ़ोटो में मुख्य सड़क स्पष्ट है, पीछे की गली की पुष्टि बाकी।",
          contradictions: ["शिकायत मंदिर के पीछे वाली गली की है जो अभी अधूरी है।"],
          evidenceLimitations: ["फ़ोटो अकेले पूरी गली की सफ़ाई साबित नहीं करती।"],
          quotes: [
            {
              source: "field_note",
              quote: "मेन रोड साफ़ है, गली बाकी है।",
            },
          ],
          citizenMessageDraft: null,
        },
        message: "AI समीक्षा ने अधूरा काम चिह्नित किया है।",
      }),
    });
  });

  // Sign in & open SS-201
  await page.goto("/login");
  await page.getByLabel("ईमेल").fill("inspector@safai-saathi.example");
  await page.getByLabel("पासवर्ड").fill("valid");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();
  await expect(page).toHaveURL(/\/cases$/);
  await page.getByRole("link", { name: "जाँच करें" }).click();
  await expect(page).toHaveURL(new RegExp(`/cases/${MOCK_CASE_ID}$`));

  // NEW -> FIELD with Stage 1 AI assist + accept
  await page.getByRole("button", { name: "AI से शिकायत समझें" }).click();
  await expect(page.getByText(/तीन दिन से कूड़ा उठाव लंबित/)).toBeVisible();
  await page.getByRole("button", { name: "सुझाव फॉर्म में भरें" }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "कार्रवाई शुरू करें" }).click();
  await expect(page.getByText("फील्ड रिपोर्ट दर्ज करें")).toBeVisible();

  // FIELD -> REVIEW (Attempt 1: partial via staged sample 1 + Stage 2 AI assist)
  await page.getByRole("button", { name: /नमूना 1: आधा काम/ }).click();
  await expect(page.getByText(/फ़ोटो सुरक्षित रूप से अपलोड हो गई/)).toBeVisible();
  await page.getByLabel("मूल फील्ड टिप्पणी (टीम का अवलोकन)").fill("मेन रोड साफ़ है, गली बाकी है।");
  await page.getByRole("button", { name: "AI से रिपोर्ट तैयार करें" }).click();
  await expect(page.getByText(/पीछे की गली अभी बाकी है/)).toBeVisible();
  await page.getByRole("button", { name: "सुझाव फॉर्म में भरें" }).click();
  await page.getByRole("button", { name: "जाँच के लिए भेजें" }).click();
  await expect(page.getByText("निस्तारण की समीक्षा")).toBeVisible();

  // Stage 3 Review AI flags incomplete concern before manual RETURN
  await page.getByRole("button", { name: "AI से समाधान की समीक्षा करें" }).click();
  await expect(page.getByText(/मुख्य सड़क के किनारे कचरा शेष/)).toBeVisible();
  await page.getByRole("button", { name: "वापसी कारण फॉर्म में भरें" }).click();

  // Incomplete report cannot be approved.
  await page.getByRole("button", { name: "1. निस्तारण स्वीकृत करें" }).click();
  await expect(page.getByText(/अधूरे काम या बिना फ़ोटो वाली रिपोर्ट/)).toBeVisible();

  // REVIEW -> FIELD (RETURN)
  await page.getByRole("button", { name: "2. फिर से काम के लिए भेजें" }).click();
  await page.getByLabel("वापस भेजने का कारण (आवश्यक)").fill("पीछे की गली में कचरा बाकी है।");
  await page.getByLabel("अगला आवश्यक कदम (आवश्यक)").fill("छोटी गाड़ी भेजकर नई फ़ोटो लगाएँ।");
  await page.getByRole("button", { name: "फिर से काम के लिए भेजें", exact: true }).click();
  await expect(page.getByText("पिछली वापसी के निर्देश")).toBeVisible();

  // FIELD -> REVIEW (Attempt 2: complete via staged sample 2)
  await page.getByRole("button", { name: /नमूना 2: पूरा काम/ }).click();
  await expect(page.getByText(/फ़ोटो सुरक्षित रूप से अपलोड हो गई/)).toBeVisible();
  await page.getByLabel("मूल फील्ड टिप्पणी (टीम का अवलोकन)").fill("मंदिर के पीछे गली साफ़ की।");
  await page.getByLabel("अधिकारी द्वारा पुष्ट सारांश").fill("पूरी गली साफ़ हो गई।");
  await page.getByRole("radio", { name: /पूरा हुआ/ }).check();
  await page.getByRole("button", { name: "जाँच के लिए भेजें" }).click();
  await expect(page.getByText("दर्ज फील्ड रिपोर्ट (2)")).toBeVisible();

  // REVIEW -> RESOLVED (APPROVE)
  await page.getByLabel("नागरिक के लिए निस्तारण संदेश (आवश्यक)").fill("गली पूरी तरह साफ़ हो गई है।");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "निस्तारण स्वीकृत करें", exact: true }).click();
  await expect(page.getByText("असहमति पर शिकायत फिर खोलें")).toBeVisible();

  // RESOLVED -> FIELD (REOPEN)
  await page.getByLabel("नागरिक की असहमति / प्रतिक्रिया (आवश्यक)").fill("कोने में थोड़ा कचरा शेष।");
  await page.getByLabel("पुनः खोलने का कारण (आवश्यक)").fill("दोबारा जाँच आवश्यक।");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "शिकायत फिर खोलें" }).click();
  await expect(page.getByText("फील्ड रिपोर्ट दर्ज करें")).toBeVisible();
  await expect(page.getByText("पुनः खुली (1)")).toBeVisible();

  // Verify 390px and desktop widths have zero horizontal overflow.
  for (const vp of [
    { width: 390, height: 844 },
    { width: 1280, height: 800 },
  ]) {
    await page.setViewportSize(vp);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(overflow).toBe(false);
  }

  await page.getByRole("button", { name: "लॉगआउट" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goBack();
  await expect(page.getByText("निरीक्षक राजेश शर्मा")).toHaveCount(0);
});

test("cases dashboard handles backend unavailable state with retry", async ({
  page,
}) => {
  await page.route("**/auth/v1/token?grant_type=password", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        access_token: MOCK_JWT,
        token_type: "bearer",
        expires_in: 3600,
        refresh_token: "mock-refresh",
        user: {
          id: "625e100a-6b43-4152-9fe2-40acfbfcc543",
          email: "inspector@safai-saathi.example",
        },
      }),
    });
  });
  await page.route("**/v1/me", async (route) => {
    await route.fulfill({ status: 503, body: "{}" });
  });

  await page.goto("/login");
  await page.getByLabel("ईमेल").fill("inspector@safai-saathi.example");
  await page.getByLabel("पासवर्ड").fill("valid");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();
  await expect(page).toHaveURL(/\/cases$/);
  await expect(
    page.getByRole("alert").filter({ hasText: "बैकएंड सेवा अभी उपलब्ध नहीं है" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "फिर से प्रयास करें" })).toBeVisible();
});

test("manual continuation works when AI fails and keeps officer draft intact", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.route("**/auth/v1/token?grant_type=password", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        access_token: MOCK_JWT,
        token_type: "bearer",
        expires_in: 3600,
        refresh_token: "mock-refresh",
        user: {
          id: "625e100a-6b43-4152-9fe2-40acfbfcc543",
          email: "inspector@safai-saathi.example",
        },
      }),
    });
  });
  await page.route("**/v1/me", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        userId: "625e100a-6b43-4152-9fe2-40acfbfcc543",
        displayName: "निरीक्षक राजेश शर्मा",
        role: "inspector",
        workspace: { id: "w-1", label: "गोमती नगर · वार्ड 14" },
      }),
    });
  });
  await page.route(`**/v1/cases/${MOCK_CASE_ID}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        complaint: {
          id: MOCK_CASE_ID,
          docket: "SS-202",
          locality: "राजाजीपुरम",
          landmark: "शिव मंदिर के पीछे",
          issue: "कचरा बाकी",
          source: "हेल्पलाइन",
          residentName: "मीना वर्मा",
          stage: "FIELD",
          urgency: "NORMAL",
          remainingSeconds: 50000,
          receivedAt: "2026-12-14T12:00:00Z",
          dueAt: "2026-12-15T12:00:00Z",
          version: 2,
          feedback: "NONE",
          reopenedCount: 0,
          possibleDuplicateDocket: null,
          originalText: "मंदिर के पीछे कूड़ा पड़ा है।",
          updatedAt: "2026-12-15T12:00:00Z",
        },
        reports: [],
        events: [],
        allowedActions: ["SUBMIT_REPORT"],
      }),
    });
  });
  await page.route(`**/v1/cases/${MOCK_CASE_ID}/assist`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        aiRunId: "22222222-2222-4222-8222-222222222209",
        task: "field",
        status: "quota",
        cached: false,
        model: "gemini-3.5-flash-lite",
        promptVersion: "field-v1",
        caseVersion: 2,
        inputHash: "h-q",
        latencyMs: null,
        inputTokens: null,
        outputTokens: null,
        graphTrace: ["field_provider_quota"],
        candidates: [],
        result: null,
        message: "AI सीमा (कोटा) अभी पूर्ण हो गई है। आप बिना AI के सीधे फॉर्म भरकर आगे बढ़ सकते हैं।",
      }),
    });
  });

  await page.goto("/login");
  await page.getByLabel("ईमेल").fill("inspector@safai-saathi.example");
  await page.getByLabel("पासवर्ड").fill("valid");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();
  await page.goto(`/cases/${MOCK_CASE_ID}`);

  const noteBox = page.getByLabel("मूल फील्ड टिप्पणी (टीम का अवलोकन)");
  await noteBox.fill("मेरा हाथ से लिखा फील्ड नोट।");
  const summaryBox = page.getByLabel("अधिकारी द्वारा पुष्ट सारांश");
  await summaryBox.fill("मेरा मैनुअल सारांश।");
  await page.getByRole("button", { name: "AI से रिपोर्ट तैयार करें" }).click();
  await expect(page.getByText(/AI सीमा \(कोटा\) अभी पूर्ण हो गई है/)).toBeVisible();
  await expect(noteBox).toHaveValue("मेरा हाथ से लिखा फील्ड नोट।");
  await expect(summaryBox).toHaveValue("मेरा मैनुअल सारांश।");
});
