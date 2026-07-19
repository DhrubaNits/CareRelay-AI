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

test("renders successful AI explanation state from mocked backend data", async ({ page }) => {
  await page.route("**/health", async (route) => {
    await route.fulfill({ json: { status: "ok" } });
  });
  await page.route("**/api/transfers/recommend", async (route) => {
    await route.fulfill({
      json: mockedAiRecommendation,
    });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Find Receiving Hospital" }).click();

  await expect(page.getByText("AI Generated")).toBeVisible();
  await expect(page.getByText("GPT-5.6 structured explanation via OpenAI Responses API")).toBeVisible();
  await expect(page.getByText("Human review is required before any transfer action.")).toBeVisible();
  await expect(page.getByText("All hospital and capacity data is synthetic.")).toBeVisible();
  await expect(page.getByText("GPT-5.6", { exact: true })).toBeVisible();
});

const mockedAiRecommendation = {
  caseId: "CR-2026-001",
  eligibleHospitals: [
    {
      hospitalId: "HOSP-003",
      name: "Metro Neuro Centre",
      etaMinutes: 24,
      score: 91,
      scoreBreakdown: {
        specialtyMatch: 40,
        procedureMatch: 25,
        bedAvailability: 10,
        acceptingTransfers: 10,
        eta: 6,
      },
      availableRequiredBeds: 2,
      acceptingTransfers: true,
      capabilitySummary: ["emergency-department", "ct", "neuro-interventional-suite"],
    },
  ],
  recommendedHospital: {
    hospitalId: "HOSP-003",
    name: "Metro Neuro Centre",
    etaMinutes: 24,
    score: 91,
    scoreBreakdown: {
      specialtyMatch: 40,
      procedureMatch: 25,
      bedAvailability: 10,
      acceptingTransfers: 10,
      eta: 6,
    },
    availableRequiredBeds: 2,
    acceptingTransfers: true,
    capabilitySummary: ["emergency-department", "ct", "neuro-interventional-suite"],
  },
  rejectedHospitals: [
    {
      hospitalId: "HOSP-002",
      name: "City General Hospital",
      etaMinutes: 12,
      reasons: ["required procedure 'mechanical-thrombectomy' is unsupported"],
    },
  ],
  humanApprovalRequired: true,
  dataDisclaimer: "All hospital and capacity data is synthetic.",
  explanation: {
    recommendationSummary: "Metro Neuro Centre is selected using deterministic evidence.",
    selectionReasons: ["It supports the required synthetic procedure and bed evidence."],
    rejectedHospitalSummary: ["City General Hospital lacks thrombectomy support."],
    operationalTradeoffs: ["Regional Advanced Care Hospital is eligible but farther away."],
    coordinatorBriefing: "Brief the coordinator using the deterministic recommendation.",
    humanReviewStatement: "Human review is required before any transfer action.",
    dataDisclaimer: "All hospital and capacity data is synthetic.",
    generatedByAI: true,
    source: "GPT-5.6 structured explanation via OpenAI Responses API",
    modelName: "gpt-5.6",
    aiStatus: "success",
  },
  explanationSource: "GPT-5.6 structured explanation via OpenAI Responses API",
  generatedByAI: true,
  aiStatus: "success",
  explanationModel: "gpt-5.6",
  evidence: {
    requiredSpecialty: "neurology",
    requiredProcedure: "mechanical-thrombectomy",
    requiredBedType: "neurological-icu",
    recommendedHospitalCapabilityStatus:
      "active, accepting transfers, specialty and procedure supported",
    availableRequiredBeds: 2,
    transferAcceptance: true,
    etaMinutes: 24,
    rejectedHospitalReasons: {
      "City General Hospital": ["required procedure 'mechanical-thrombectomy' is unsupported"],
    },
    syntheticTransferProtocol: [
      "Confirm the clinician-specified receiving specialty, procedure, bed type, and urgency.",
    ],
    mcpToolsUsed: ["search_hospitals"],
    mcpProtocolBoundaryUsed: true,
  },
};
