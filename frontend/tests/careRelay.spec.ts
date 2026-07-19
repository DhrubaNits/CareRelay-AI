import { expect, test } from "@playwright/test";

test("completes the synthetic human-approved transfer workflow", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();
  await expect(page.getByTestId("recommended-hospital-name")).toHaveText("Metro Neuro Centre", { timeout: 20000 });
  await expect(page.getByText("Deterministic Evidence Summary")).toBeVisible();
  await expect(page.getByRole("heading", { name: "City General Hospital" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Central Medical Institute" })).toBeVisible();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Approve Recommendation" }).click();
  await page.getByRole("button", { name: "Confirm Approval" }).click();
  await page.getByRole("button", { name: "Simulate Bed Reservation" }).click();
  await expect(page.getByText("Simulated reservation reference: CR-RES-000001", { exact: true })).toBeVisible({ timeout: 20000 });
  await expect(page.getByRole("heading", { name: "Operational SBAR-Style Handoff" })).toBeVisible();
  await page.getByRole("button", { name: "Send Simulated Notification" }).click();
  await expect(page.getByRole("button", { name: "Simulated Delivered" })).toBeVisible();
  await expect(page.getByText("No real hospital was contacted.")).toBeVisible();
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Reset Demo" }).click();
  await expect(page.getByRole("heading", { name: "Ready for Human Review Workflow" })).toBeVisible();
});

test("requires a reason for the rank-2 eligible hospital", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();
  await expect(page.getByText("Deterministic Evidence Summary")).toBeVisible({ timeout: 20000 });
  await page.getByLabel("Selected eligible hospital").selectOption("HOSP-005");
  await page.getByRole("checkbox").check();
  await expect(page.getByRole("button", { name: "Approve Recommendation" })).toBeDisabled();
  await page.getByLabel("Operational reason").fill("Synthetic operational contingency");
  await expect(page.getByRole("button", { name: "Approve Recommendation" })).toBeEnabled();
});

test("remains usable on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByLabel("Case ID")).toBeVisible();
  await expect(page.getByRole("button", { name: "Find Receiving Hospital" })).toBeVisible();
});
