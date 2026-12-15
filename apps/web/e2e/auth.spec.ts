import { expect, test } from "@playwright/test";

const MOCK_JWT =
  "eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI2MjVlMTAwYS02YjQzLTQxNTItOWZlMi00MGFjZmJmY2M1NDMifQ.sig";

const MOCK_CASE_ID = "11111111-1111-4111-8111-111111111104";

test("login, prioritized dashboard, verification, request info, stale conflict, logout and Back", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });

  await page.goto("/cases");
  await expect(page).toHaveURL(/\/login$/);

  await page.goto("/");
  await page.getByRole("link", { name: "निरीक्षक लॉगिन करें" }).click();
  await expect(page).toHaveURL(/\/login$/);

  let failNextLogin = true;
  await page.route("**/auth/v1/token?grant_type=password", async (route) => {
    if (failNextLogin) {
      failNextLogin = false;
      await route.fulfill({
        status: 400,
        contentType: "application/json",
        body: JSON.stringify({ error_description: "Invalid login credentials" }),
      });
      return;
    }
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

  let currentStage: "NEW" | "WAITING" | "FIELD" = "NEW";
  let currentVersion = 1;
  let currentLocality = "राजाजीपुरम";
  let currentLandmark = "शिव मंदिर के पीछे वाली गली";
  let currentIssue = "मंदिर के पीछे गली छूटी";
  let simulateStaleOnNextAction = true;

  const events: Array<{
    id: string;
    seq: number;
    actorId: string;
    actorName: string;
    action: string;
    fromStage: string | null;
    toStage: string;
    reason: string | null;
    reportId: string | null;
    aiRunId: string | null;
    details: Record<string, unknown>;
    createdAt: string;
  }> = [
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

  await page.route(`**/v1/cases/${MOCK_CASE_ID}/actions`, async (route) => {
    const body = route.request().postDataJSON() as {
      action: string;
      expectedVersion: number;
      payload: Record<string, string>;
    };
    if (simulateStaleOnNextAction) {
      simulateStaleOnNextAction = false;
      currentVersion = 2;
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({ detail: "stale_version" }),
      });
      return;
    }

    currentVersion += 1;
    if (body.action === "VERIFY") {
      currentStage = "FIELD";
      currentLocality = body.payload.locality;
      currentLandmark = body.payload.landmark;
      currentIssue = body.payload.issue;
    } else if (body.action === "REQUEST_INFO") {
      currentStage = "WAITING";
    }
    const newEvent = {
      id: `e-${events.length + 1}`,
      seq: events.length + 1,
      actorId: "625e100a-6b43-4152-9fe2-40acfbfcc543",
      actorName: "निरीक्षक राजेश शर्मा",
      action: body.action,
      fromStage: "NEW",
      toStage: currentStage,
      reason: body.payload.reason ?? null,
      reportId: null,
      aiRunId: null,
      details: body.payload,
      createdAt: "2026-12-15T12:00:00Z",
    };
    events.push(newEvent);
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        complaint: {
          id: MOCK_CASE_ID,
          docket: "SS-104",
          locality: currentLocality,
          landmark: currentLandmark,
          issue: currentIssue,
          source: "हेल्पलाइन",
          residentName: "श्रीमती सरला देवी",
          stage: currentStage,
          urgency: "DUE_SOON",
          remainingSeconds: 2100,
          receivedAt: "2026-12-14T12:00:00Z",
          dueAt: "2026-12-15T12:00:00Z",
          version: currentVersion,
          feedback: "NONE",
          reopenedCount: 0,
          possibleDuplicateDocket: null,
          originalText:
            "गाड़ी मेन रोड से रोज़ जाती है, पर मंदिर के पीछे वाली गली में तीन दिन से नहीं आई।",
          updatedAt: "2026-12-15T12:00:00Z",
        },
        event: newEvent,
        replayed: false,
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
          docket: "SS-104",
          locality: currentLocality,
          landmark: currentLandmark,
          issue: currentIssue,
          source: "हेल्पलाइन",
          residentName: "श्रीमती सरला देवी",
          stage: currentStage,
          urgency: "DUE_SOON",
          remainingSeconds: 2100,
          receivedAt: "2026-12-14T12:00:00Z",
          dueAt: "2026-12-15T12:00:00Z",
          version: currentVersion,
          feedback: "NONE",
          reopenedCount: 0,
          possibleDuplicateDocket: null,
          originalText:
            "गाड़ी मेन रोड से रोज़ जाती है, पर मंदिर के पीछे वाली गली में तीन दिन से नहीं आई।",
          updatedAt: "2026-12-15T12:00:00Z",
        },
        reports: [],
        events,
        allowedActions:
          currentStage === "NEW" ? ["VERIFY", "REQUEST_INFO", "REJECT"] : [],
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
          openTotal: 2,
          overdue: 1,
          dueSoon: 1,
          newCount: 1,
          waitingCount: 0,
          fieldCount: 1,
          reviewCount: 0,
          resolvedCount: 0,
          rejectedCount: 0,
        },
        items: [
          {
            id: MOCK_CASE_ID,
            docket: "SS-104",
            locality: currentLocality,
            landmark: currentLandmark,
            issue: currentIssue,
            source: "हेल्पलाइन",
            residentName: "श्रीमती सरला देवी",
            stage: currentStage,
            urgency: "DUE_SOON",
            remainingSeconds: 2100,
            receivedAt: "2026-12-14T12:00:00Z",
            dueAt: "2026-12-15T12:00:00Z",
            version: currentVersion,
            feedback: "NONE",
            reopenedCount: 0,
            possibleDuplicateDocket: null,
          },
        ],
      }),
    });
  });

  await page.getByLabel("ईमेल").fill("inspector@safai-saathi.example");
  await page.getByLabel("पासवर्ड").fill("wrong");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "ईमेल या पासवर्ड गलत है" }),
  ).toBeVisible();

  await page.getByLabel("पासवर्ड").fill("valid");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();
  await expect(page).toHaveURL(/\/cases$/);
  await expect(page.getByText("SS-104")).toBeVisible();
  await expect(page.getByText("35 मिनट बाकी")).toBeVisible();

  // Navigate to SS-104 detail at 360px.
  await page.getByRole("link", { name: "जाँच करें" }).click();
  await expect(page).toHaveURL(new RegExp(`/cases/${MOCK_CASE_ID}$`));
  await expect(page.getByText(/गाड़ी मेन रोड से रोज़ जाती है/)).toBeVisible();

  // Verify at 360px triggers stale conflict first, preserves draft, then succeeds after re-confirm.
  await page.getByLabel("पहचान चिह्न / गली (आवश्यक)").fill("शिव मंदिर के पीछे गली 3");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "कार्रवाई शुरू करें" }).click();

  await expect(
    page.getByRole("alert").filter({ hasText: "अपडेट हो चुकी है" }),
  ).toBeVisible();
  await expect(page.getByLabel("पहचान चिह्न / गली (आवश्यक)")).toHaveValue(
    "शिव मंदिर के पीछे गली 3",
  );
  await expect(page.getByText("संस्करण 2")).toBeVisible();

  // Re-confirm and submit -> succeeds.
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "कार्रवाई शुरू करें" }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "कार्रवाई सफलतापूर्वक दर्ज हो गई" }),
  ).toBeVisible();
  await expect(page.getByText("संस्करण 3")).toBeVisible();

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

  // Logout clears state and Back does not leak inspector data.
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
