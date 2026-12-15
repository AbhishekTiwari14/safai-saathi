import { expect, test } from "@playwright/test";

const MOCK_JWT = "eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI2MjVlMTAwYS02YjQzLTQxNTItOWZlMi00MGFjZmJmY2M1NDMifQ.sig";

test("login, session restore, sign-out, back navigation, and narrow layouts", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });

  // Visiting protected /cases unauthenticated redirects to /login.
  await page.goto("/cases");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: /कार्यक्षेत्र में लॉगिन करें/ })).toBeVisible();

  // Start from landing page at 360px and navigate to /login.
  await page.goto("/");
  const homeOverflow360 = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(homeOverflow360).toBe(false);
  await page.getByRole("link", { name: "निरीक्षक लॉगिन करें" }).click();
  await expect(page).toHaveURL(/\/login$/);
  const loginOverflow360 = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(loginOverflow360).toBe(false);

  // Mock Supabase Auth token & logout endpoints plus FastAPI /v1/me.
  let failNextLogin = true;
  await page.route("**/auth/v1/token?grant_type=password", async (route) => {
    if (failNextLogin) {
      failNextLogin = false;
      await route.fulfill({
        status: 400,
        contentType: "application/json",
        body: JSON.stringify({
          error: "invalid_grant",
          error_description: "Invalid login credentials",
        }),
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

  await page.getByLabel("ईमेल").fill("inspector@safai-saathi.example");
  await page.getByLabel("पासवर्ड").fill("wrong-password");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "ईमेल या पासवर्ड गलत है" }),
  ).toBeVisible();

  // Valid login succeeds and opens /cases.
  await page.getByLabel("पासवर्ड").fill("valid-password");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();
  await expect(page).toHaveURL(/\/cases$/);
  await expect(page.getByText("निरीक्षक राजेश शर्मा")).toBeVisible();
  await expect(page.getByText("गोमती नगर · वार्ड 14")).toBeVisible();
  await expect(page.getByText("सफाई निरीक्षक")).toBeVisible();

  // Check 390px and desktop widths have no horizontal overflow.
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

  // Reload restores session and workspace cleanly.
  await page.reload();
  await expect(page.getByText("निरीक्षक राजेश शर्मा")).toBeVisible();

  // Sign out redirects to /login and pressing Back does not leak private workspace data.
  await page.getByRole("button", { name: "लॉगआउट" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goBack();
  await expect(page).not.toHaveURL(/\/cases$/);
  await expect(page.getByText("निरीक्षक राजेश शर्मा")).toHaveCount(0);
  await page.goto("/cases");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText("निरीक्षक राजेश शर्मा")).toHaveCount(0);
});

test("cases shell handles backend unavailable state with retry", async ({ page }) => {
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
  await page.getByLabel("पासवर्ड").fill("valid-password");
  await page.getByRole("button", { name: "लॉगिन करें" }).click();

  await expect(page).toHaveURL(/\/cases$/);
  await expect(
    page.getByRole("alert").filter({ hasText: "बैकएंड सेवा अभी उपलब्ध नहीं है" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "फिर से प्रयास करें" })).toBeVisible();
});
