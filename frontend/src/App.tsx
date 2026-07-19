import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  checkHealth,
  EligibleHospital,
  RecommendationEvidence,
  RecommendationExplanation,
  recommendTransfer,
  TransferRecommendationResponse,
  TransferRequest,
} from "./api";

const initialForm: TransferRequest = {
  caseId: "CR-2026-001",
  currentHospitalId: "HOSP-001",
  requiredSpecialty: "neurology",
  requiredProcedure: "mechanical-thrombectomy",
  requiredBedType: "neurological-icu",
  urgency: "critical",
};

const timeline = [
  "Transfer request validated",
  "Synthetic hospital registry searched",
  "Hospital capabilities checked",
  "Capacity and acceptance verified",
  "Ineligible hospitals removed",
  "Eligible hospitals ranked",
  "Human review requested",
];

type BackendStatus = "checking" | "connected" | "unavailable";

function App() {
  const [form, setForm] = useState<TransferRequest>(initialForm);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [result, setResult] = useState<TransferRecommendationResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [backendStatus, setBackendStatus] = useState<BackendStatus>("checking");

  useEffect(() => {
    let isMounted = true;
    setBackendStatus("checking");
    checkHealth().then((isConnected) => {
      if (isMounted) {
        setBackendStatus(isConnected ? "connected" : "unavailable");
      }
    });
    return () => {
      isMounted = false;
    };
  }, []);

  const recommended = result?.recommendedHospital ?? null;
  const hasNoEligibleHospital = result !== null && result.eligibleHospitals.length === 0;

  const backendLabel = useMemo(() => {
    if (backendStatus === "connected") return "Connected";
    if (backendStatus === "unavailable") return "Unavailable";
    return "Checking";
  }, [backendStatus]);

  function updateField(field: keyof TransferRequest, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isLoading) return;

    const missingField = Object.entries(form).find(([, value]) => value.trim() === "");
    if (missingField) {
      setFieldError("All transfer case fields are required.");
      return;
    }

    setFieldError(null);
    setApiError(null);
    setIsLoading(true);

    try {
      const response = await recommendTransfer(form);
      setResult(response);
      setBackendStatus("connected");
    } catch (error) {
      setResult(null);
      setApiError(error instanceof Error ? error.message : "Unable to complete request.");
      setBackendStatus("unavailable");
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <main className="app-shell">
      <header className="hero">
        <div>
          <div className="header-row">
            <span className="simulation-badge">Simulation Only</span>
            <span className={`status-pill ${backendStatus}`}>Backend: {backendLabel}</span>
          </div>
          <h1>CareRelay AI</h1>
          <p className="subtitle">
            Human-approved hospital transfer coordination using synthetic data
          </p>
        </div>
        <p className="disclaimer">
          CareRelay AI is a decision-support demonstration using synthetic patient,
          hospital, capability, capacity, and travel-time data. Final transfer decisions
          require qualified clinical and operational review.
        </p>
      </header>

      <section className="workspace" aria-label="Transfer coordination workspace">
        <form className="transfer-form" onSubmit={handleSubmit}>
          <div className="section-heading">
            <p>Transfer Case</p>
            <h2>Required Receiving Capability</h2>
          </div>

          <label>
            Case ID
            <input
              value={form.caseId}
              onChange={(event) => updateField("caseId", event.target.value)}
              required
            />
          </label>

          <label>
            Current hospital
            <select
              value={form.currentHospitalId}
              onChange={(event) => updateField("currentHospitalId", event.target.value)}
              required
            >
              <option value="HOSP-001">Riverside Community Hospital</option>
              <option value="HOSP-002">City General Hospital</option>
              <option value="HOSP-003">Metro Neuro Centre</option>
              <option value="HOSP-004">Central Medical Institute</option>
              <option value="HOSP-005">Regional Advanced Care Hospital</option>
            </select>
          </label>

          <label>
            Required specialty
            <select
              value={form.requiredSpecialty}
              onChange={(event) => updateField("requiredSpecialty", event.target.value)}
              required
            >
              <option value="neurology">Neurology</option>
              <option value="critical-care">Critical care</option>
              <option value="emergency-medicine">Emergency medicine</option>
            </select>
          </label>

          <label>
            Required procedure
            <select
              value={form.requiredProcedure}
              onChange={(event) => updateField("requiredProcedure", event.target.value)}
              required
            >
              <option value="mechanical-thrombectomy">Mechanical thrombectomy</option>
              <option value="ct-imaging">CT imaging</option>
              <option value="general-icu-care">General ICU care</option>
            </select>
          </label>

          <label>
            Required bed type
            <select
              value={form.requiredBedType}
              onChange={(event) => updateField("requiredBedType", event.target.value)}
              required
            >
              <option value="neurological-icu">Neurological ICU</option>
              <option value="general-icu">General ICU</option>
            </select>
          </label>

          <label>
            Urgency
            <select
              value={form.urgency}
              onChange={(event) => updateField("urgency", event.target.value)}
              required
            >
              <option value="critical">Critical</option>
              <option value="urgent">Urgent</option>
              <option value="routine">Routine</option>
            </select>
          </label>

          {fieldError && <p className="form-error">{fieldError}</p>}
          <button className="primary-button" disabled={isLoading}>
            {isLoading ? "Searching Hospitals..." : "Find Receiving Hospital"}
          </button>
        </form>

        <section className="results-panel" aria-live="polite">
          {isLoading && <LoadingState />}
          {apiError && <ErrorState title="API Error" message={apiError} />}
          {!isLoading && !apiError && backendStatus === "unavailable" && !result && (
            <ErrorState
              title="Backend Unavailable"
              message="Start the FastAPI backend and retry the transfer recommendation."
            />
          )}
          {!isLoading && !apiError && !result && backendStatus !== "unavailable" && (
            <InitialState />
          )}
          {hasNoEligibleHospital && result && <NoEligibleState result={result} />}
          {recommended && result && <RecommendationView result={result} recommended={recommended} />}
        </section>
      </section>
    </main>
  );
}

function InitialState() {
  return (
    <div className="empty-state">
      <h2>Ready for Human Review Workflow</h2>
      <p>
        Submit the synthetic stroke transfer case to evaluate receiving hospital
        eligibility, rejection reasons, and deterministic ranking.
      </p>
    </div>
  );
}

function LoadingState() {
  return (
    <div className="loading-state">
      <div className="spinner" aria-hidden="true" />
      <div>
        <h2>Searching Synthetic Hospital Registry</h2>
        <p>Checking capabilities, capacity, transfer acceptance, and ETA.</p>
      </div>
    </div>
  );
}

function ErrorState({ title, message }: { title: string; message: string }) {
  return (
    <div className="error-state">
      <h2>{title}</h2>
      <p>{message}</p>
    </div>
  );
}

function NoEligibleState({ result }: { result: TransferRecommendationResponse }) {
  return (
    <div className="result-stack">
      <div className="warning-state">
        <h2>No Eligible Hospital</h2>
        <p>
          No synthetic receiving hospital matched all required specialty, procedure, bed,
          active-status, and transfer-acceptance rules.
        </p>
      </div>
      <RejectedHospitals hospitals={result.rejectedHospitals} />
    </div>
  );
}

function RecommendationView({
  result,
  recommended,
}: {
  result: TransferRecommendationResponse;
  recommended: EligibleHospital;
}) {
  const breakdown = recommended.scoreBreakdown;

  return (
    <div className="result-stack">
      <section className="recommendation-card">
        <div className="recommendation-header">
          <div>
            <h2>Recommended Receiving Hospital</h2>
            <h3>{recommended.name}</h3>
          </div>
          <span className="approval-badge">Human Approval Required</span>
        </div>

        <div className="metrics-grid">
          <Metric label="ETA" value={formatEta(recommended.etaMinutes)} />
          <Metric label="Total score" value={recommended.score.toFixed(2)} />
          <Metric label="Specialty match" value={`${breakdown.specialtyMatch} pts`} />
          <Metric label="Procedure support" value={`${breakdown.procedureMatch} pts`} />
          <Metric label="Bed availability" value={`${recommended.availableRequiredBeds} beds`} />
          <Metric
            label="Transfer acceptance"
            value={recommended.acceptingTransfers ? "Accepting" : "Not accepting"}
          />
        </div>

        <div className="approval-row">
          <button disabled>Approve Recommendation</button>
          <p>Approval and simulated reservation will be implemented in the next milestone.</p>
        </div>

        <p className="api-disclaimer">{result.dataDisclaimer}</p>
      </section>

      <EligibleHospitals hospitals={result.eligibleHospitals} />
      <RejectedHospitals hospitals={result.rejectedHospitals} />
      {result.explanation && <OperationalExplanation explanation={result.explanation} />}
      {result.evidence && <EvidenceUsed evidence={result.evidence} />}
      <ResponsibilitySplit generatedByAI={result.generatedByAI} />
      <ActivityTimeline />
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function EligibleHospitals({ hospitals }: { hospitals: EligibleHospital[] }) {
  return (
    <section className="list-section">
      <div className="section-heading">
        <p>Eligible Hospitals</p>
        <h2>Ranked Receiving Options</h2>
      </div>
      <div className="hospital-list">
        {hospitals.map((hospital, index) => (
          <article className="hospital-row" key={hospital.hospitalId}>
            <div className="rank-column">
              <span className={index === 0 ? "rank recommended-rank" : "rank"}>
                #{index + 1}
              </span>
              {index === 0 && <span className="rank-note">Recommended</span>}
            </div>
            <div className="hospital-main">
              <h3>{hospital.name}</h3>
              <p>{hospital.capabilitySummary.join(", ")}</p>
            </div>
            <div className="hospital-facts">
              <span>{formatEta(hospital.etaMinutes)}</span>
              <span>{hospital.score.toFixed(2)} score</span>
              <span>{hospital.availableRequiredBeds} required beds</span>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function RejectedHospitals({
  hospitals,
}: {
  hospitals: TransferRecommendationResponse["rejectedHospitals"];
}) {
  return (
    <section className="list-section">
      <div className="section-heading">
        <p>Deterministic Exclusions</p>
        <h2>Why Other Hospitals Were Rejected</h2>
      </div>
      <div className="rejection-list">
        {hospitals.map((hospital) => (
          <article className="rejection-card" key={hospital.hospitalId}>
            <div>
              <h3>{hospital.name}</h3>
              <span>{formatEta(hospital.etaMinutes)}</span>
            </div>
            <ul>
              {hospital.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          </article>
        ))}
      </div>
    </section>
  );
}

function OperationalExplanation({
  explanation,
}: {
  explanation: RecommendationExplanation;
}) {
  return (
    <section className="list-section explanation-section">
      <div className="recommendation-header">
        <div className="section-heading">
          <p>{explanation.generatedByAI ? "AI Explanation" : "Fallback Explanation"}</p>
          <h2>GPT-5.6 Operational Explanation</h2>
        </div>
        <span className={explanation.generatedByAI ? "ai-badge" : "fallback-badge"}>
          {explanation.generatedByAI ? "AI Generated" : "Deterministic Explanation"}
        </span>
      </div>
      <p className="source-note">
        {explanation.source} <span>AI status: {explanation.aiStatus}</span>
      </p>
      <div className="explanation-grid">
        <ExplanationBlock title="Recommendation summary" body={explanation.recommendationSummary} />
        <ExplanationBlock title="Coordinator briefing" body={explanation.coordinatorBriefing} />
        <ExplanationList title="Why this hospital was selected" items={explanation.selectionReasons} />
        <ExplanationList
          title="Why other hospitals were rejected"
          items={explanation.rejectedHospitalSummary}
        />
        <ExplanationList title="Operational trade-offs" items={explanation.operationalTradeoffs} />
        <ExplanationBlock title="Human-review statement" body={explanation.humanReviewStatement} />
      </div>
    </section>
  );
}

function ExplanationBlock({ title, body }: { title: string; body: string }) {
  return (
    <article className="explanation-block">
      <h3>{title}</h3>
      <p>{body}</p>
    </article>
  );
}

function ExplanationList({ title, items }: { title: string; items: string[] }) {
  return (
    <article className="explanation-block">
      <h3>{title}</h3>
      <ul>
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </article>
  );
}

function EvidenceUsed({ evidence }: { evidence: RecommendationEvidence }) {
  return (
    <section className="list-section evidence-section">
      <div className="section-heading">
        <p>MCP Hospital Intelligence</p>
        <h2>Evidence Used</h2>
      </div>
      <div className="evidence-grid">
        <Metric label="Required specialty" value={evidence.requiredSpecialty} />
        <Metric label="Required procedure" value={evidence.requiredProcedure} />
        <Metric label="Required bed type" value={evidence.requiredBedType} />
        <Metric
          label="Capability status"
          value={evidence.recommendedHospitalCapabilityStatus ?? "No eligible hospital"}
        />
        <Metric
          label="Available required beds"
          value={
            evidence.availableRequiredBeds === null
              ? "Unavailable"
              : String(evidence.availableRequiredBeds)
          }
        />
        <Metric
          label="Transfer acceptance"
          value={
            evidence.transferAcceptance === null
              ? "Unavailable"
              : evidence.transferAcceptance
                ? "Accepting"
                : "Not accepting"
          }
        />
        <Metric label="ETA" value={formatEta(evidence.etaMinutes)} />
      </div>
      <div className="evidence-columns">
        <article className="explanation-block">
          <h3>Rejected hospital reasons</h3>
          <ul>
            {Object.entries(evidence.rejectedHospitalReasons).map(([hospital, reasons]) => (
              <li key={hospital}>
                <strong>{hospital}:</strong> {reasons.join("; ")}
              </li>
            ))}
          </ul>
        </article>
        <article className="explanation-block">
          <h3>Synthetic transfer protocol reference</h3>
          <ol>
            {evidence.syntheticTransferProtocol.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </article>
      </div>
    </section>
  );
}

function ResponsibilitySplit({ generatedByAI }: { generatedByAI: boolean }) {
  return (
    <section className="responsibility-strip" aria-label="Decision responsibility separation">
      <div>
        <span>Decision</span>
        <strong>Deterministic ranking engine</strong>
      </div>
      <div>
        <span>Explanation</span>
        <strong>{generatedByAI ? "GPT-5.6" : "Deterministic fallback"}</strong>
      </div>
      <div>
        <span>Human action</span>
        <strong>Qualified reviewer approval required</strong>
      </div>
    </section>
  );
}

function ActivityTimeline() {
  return (
    <section className="list-section">
      <div className="section-heading">
        <p>Processing Timeline</p>
        <h2>Completed Coordination Checks</h2>
      </div>
      <ol className="timeline">
        {timeline.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ol>
    </section>
  );
}

function formatEta(etaMinutes: number | null): string {
  return etaMinutes === null ? "ETA unavailable" : `${etaMinutes} min ETA`;
}

export default App;
