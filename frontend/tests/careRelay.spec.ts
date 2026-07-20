import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { joinApiUrl, resolveConfiguredApiBaseUrl } from "../src/config";

test("resolves API URL priority, joining, and environment fallbacks", () => {
  expect(resolveConfiguredApiBaseUrl({ runtimeUrl: "https://runtime.example/", buildUrl: "https://build.example", isDevelopment: false })).toBe("https://runtime.example");
  expect(resolveConfiguredApiBaseUrl({ buildUrl: "https://build.example/", isDevelopment: false })).toBe("https://build.example");
  expect(joinApiUrl("https://runtime.example/", "/api/agent/coordinate")).toBe("https://runtime.example/api/agent/coordinate");
  expect(resolveConfiguredApiBaseUrl({ isDevelopment: true })).toBe("http://localhost:8000");
  expect(() => resolveConfiguredApiBaseUrl({ isDevelopment: false })).toThrow("not configured");
});

test("routes every backend fetch through the shared URL builder", () => {
  const source = readFileSync(fileURLToPath(new URL("../src/api.ts", import.meta.url)), "utf8");
  const fetchTargets = [...source.matchAll(/fetch\(([^,\n]+)/g)].map(match => match[1]);
  expect(fetchTargets.length).toBeGreaterThan(0);
  expect(fetchTargets.every(target => target.includes("buildApiUrl("))).toBe(true);
});

test("uses runtime API configuration", async ({ page }) => {
  await page.addInitScript(() => { (window as any).__CARE_RELAY_CONFIG__ = { API_BASE_URL: "https://runtime.example/" }; });
  let runtimeHealthCalled = false;
  await page.route("https://runtime.example/health", route => {
    runtimeHealthCalled = true;
    return route.fulfill({ status: 200, json: { status: "healthy", service: "carerelay-api" } });
  });
  let coordinateUrl = "";
  await page.route("https://runtime.example/api/agent/coordinate", route => {
    coordinateUrl = route.request().url();
    return route.fulfill({ status: 503, json: {} });
  });
  await page.goto("/");
  await expect(page.getByLabel("Case ID")).toBeVisible();
  expect(runtimeHealthCalled).toBe(true);
  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();
  await expect(page.getByText("Coordination assessment is temporarily unavailable.")).toBeVisible();
  expect(coordinateUrl).toBe("https://runtime.example/api/agent/coordinate");
  expect(coordinateUrl).not.toContain("localhost");
});

test("waits for delayed backend startup", async ({ page }) => {
  let checks = 0;
  await page.route("**/health", route => {
    checks += 1;
    return route.fulfill({ status: checks < 3 ? 503 : 200, json: { status: "healthy", service: "carerelay-api" } });
  });
  await page.goto("/");
  await expect(page.getByText("Preparing the coordination service…")).toBeVisible();
  await expect(page.getByLabel("Case ID")).toBeVisible({ timeout: 5000 });
});

test("offers Try Again after startup timeout and retries", async ({ page }) => {
  await page.clock.install();
  let healthy = false;
  await page.route("**/health", route => route.fulfill({ status: healthy ? 200 : 503, json: {} }));
  await page.goto("/");
  await page.clock.fastForward(16000);
  await expect(page.getByText("The coordination service could not be started.")).toBeVisible();
  await expect(page.getByText("Please try again.")).toBeVisible();
  healthy = true;
  await page.getByRole("button", { name: "Try Again" }).click();
  await expect(page.getByLabel("Case ID")).toBeVisible();
});

test("completes the synthetic human-approved transfer workflow", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();
  await expect(page.getByTestId("recommended-hospital-name")).toHaveText("Gauhati Medical College and Hospital", { timeout: 20000 });
  await expect(page.getByText("Coordination assessment completed")).toBeVisible();
  await expect(page.getByText("AI-assisted coordination completed")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Recommendation Preparation" })).toBeVisible();
  await expect(page.getByText("Receiving facilities reviewed", { exact: true })).toBeVisible();
  await expect(page.getByText("Recommendation prepared for human approval", { exact: true })).toBeVisible();
  await expect(page.getByText("Human Approval Required")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Why This Hospital Was Selected" })).toBeVisible();
  await expect(page.getByText("Recommendation Rationale")).toBeVisible();
  await expect(page.getByText(/recommendation was prepared from the configured capability/i)).toBeVisible();
  await expect(page.getByText("Technical AI diagnostics")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Apollo Hospitals, Guwahati" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Nemcare Super Speciality Hospital" })).toBeVisible();
  await expect(page.getByRole("article").filter({ hasText: "Apollo Hospitals, Guwahati" }).getByText("Mechanical thrombectomy is not available.")).toBeVisible();
  await expect(page.getByRole("article").filter({ hasText: "Nemcare Super Speciality Hospital" }).getByText("No Neurological ICU bed is currently available.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Transfer Team" })).toBeVisible();
  await expect(page.getByText("Dr. Anirban Deka")).toBeVisible();
  await expect(page.getByText("Nilakshi Bora")).toBeVisible();
  await expect(page.getByText("Dr. Rituparna Saikia")).toBeVisible();
  await expect(page.getByText("Neurology Transfer Desk")).toBeVisible();
  await expect(page.getByText("Rohan Kalita")).toBeVisible();
  await expect(page.getByRole("button", { name: "Notify Receiving Hospital" })).toHaveCount(0);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Approve Recommendation" }).click();
  await page.getByRole("button", { name: "Confirm Approval" }).click();
  await expect(page.getByText("Approved by", { exact: true })).toBeVisible();
  await expect(page.getByRole("definition").filter({ hasText: "Approving Clinician" })).toBeVisible();
  await expect(page.getByText("Approval timestamp")).toBeVisible();
  await expect(page.getByText("Simulation Actions")).toHaveCount(0);
  await page.getByRole("button", { name: "Notify Receiving Hospital" }).click();
  await expect(page.getByText("Transfer request sent to Gauhati Medical College and Hospital.")).toBeVisible({ timeout: 20000 });
  await expect(page.getByText("Delivered", { exact: true })).toBeVisible();
  await expect(page.getByText("Awaiting acknowledgement", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Operational SBAR-Style Handoff" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Simulated Transfer Tracking" })).toBeVisible();
  await expect(page.getByText("Transfer request created", { exact: true })).toBeVisible();
  await expect(page.locator(".timeline").getByText("Receiving facilities reviewed", { exact: true })).toBeVisible();
  await expect(page.locator(".timeline").getByText("Required capabilities verified", { exact: true })).toBeVisible();
  await expect(page.locator(".timeline").getByText("Capacity and transfer status checked", { exact: true })).toBeVisible();
  await expect(page.getByText("Selection approved by Dr. Rituparna Saikia", { exact: true })).toBeVisible();
  await expect(page.getByText("Awaiting hospital acknowledgement", { exact: true })).toBeVisible();
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Ready for Human Review Workflow" })).toBeVisible();
});

test("requires a reason for the rank-2 eligible hospital", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();
  await expect(page.getByText("Coordination assessment completed")).toBeVisible({ timeout: 20000 });
  await expect(page.getByText("Recommendation Rationale")).toBeVisible({ timeout: 20000 });
  await page.getByLabel("Selected eligible hospital").selectOption("HOSP-HEALTH-CITY");
  await page.getByRole("checkbox").check();
  await expect(page.getByRole("button", { name: "Approve Recommendation" })).toBeDisabled();
  await page.getByLabel("Operational reason").fill("Synthetic operational contingency");
  await expect(page.getByRole("button", { name: "Approve Recommendation" })).toBeEnabled();
});

test("labels a validated agent coordination response without technical details", async ({ page }) => {
  await page.route("**/api/agent/coordinate", async route => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, coordinationMode: "openai_agent" } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();
  await expect(page.getByText("AI-assisted coordination completed")).toBeVisible({ timeout: 20000 });
  await expect(page.getByText("Coordination assessment completed")).toHaveCount(0);
  await expect(page.getByText("Human Approval Required")).toBeVisible();
  await expect(page.getByText(/MCP|model_unavailable|quota|deterministic-engine/i)).toHaveCount(0);
});

test("remains usable on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByLabel("Case ID")).toBeVisible();
  await expect(page.getByRole("button", { name: "Find Receiving Hospital" })).toBeVisible();
});
