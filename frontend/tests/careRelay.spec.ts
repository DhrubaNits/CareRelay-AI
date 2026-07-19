import { expect, test } from "@playwright/test";

test("submits the synthetic stroke transfer case and renders deterministic recommendation evidence", async ({
  page,
}) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "CareRelay AI" })).toBeVisible();
  await expect(page.getByText("Backend: Connected")).toBeVisible();

  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();

  await expect(
    page.getByRole("heading", { name: "Recommended Receiving Hospital" }),
  ).toBeVisible({ timeout: 15000 });
  const recommendation = page.locator(".recommendation-card");
  await expect(recommendation.getByRole("heading", { name: "Metro Neuro Centre" })).toBeVisible();
  await expect(page.getByText("Human Approval Required")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve Recommendation" })).toBeDisabled();
  await expect(page.getByText("Decision", { exact: true })).toBeVisible();
  await expect(page.getByText("Deterministic ranking engine", { exact: true })).toBeVisible();

  await expect(page.getByText("#1")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Regional Advanced Care Hospital" }),
  ).toBeVisible();
  await expect(page.getByText("42 min ETA")).toBeVisible();

  const cityRejection = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: "City General Hospital" }) });
  await expect(cityRejection).toBeVisible();
  await expect(
    cityRejection.getByText("required procedure 'mechanical-thrombectomy' is unsupported"),
  ).toBeVisible();
  const centralRejection = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: "Central Medical Institute" }) });
  await expect(centralRejection).toBeVisible();
  await expect(
    centralRejection.getByText("required bed type 'neurological-icu' is unavailable"),
  ).toBeVisible();

  await expect(
    page.getByRole("heading", { name: "GPT-5.6 Operational Explanation" }),
  ).toBeVisible();
  await expect(page.getByText("Deterministic Explanation")).toBeVisible();
  await expect(
    page.locator(".source-note").getByText(/Deterministic fallback/),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Evidence Used" })).toBeVisible();
  await expect(page.getByText("mechanical-thrombectomy").first()).toBeVisible();
  await expect(page.getByText("Qualified reviewer approval required")).toBeVisible();
});

test("renders the dashboard on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "CareRelay AI" })).toBeVisible();
  await expect(page.getByLabel("Case ID")).toBeVisible();
  await expect(page.getByRole("button", { name: "Find Receiving Hospital" })).toBeVisible();
});
