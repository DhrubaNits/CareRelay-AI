import { API_BASE_URL } from "./config";

export type TransferRequest = {
  caseId: string;
  currentHospitalId: string;
  requiredSpecialty: string;
  requiredProcedure: string;
  requiredBedType: string;
  urgency: string;
};

export type ScoreBreakdown = {
  specialtyMatch: number;
  procedureMatch: number;
  bedAvailability: number;
  acceptingTransfers: number;
  eta: number;
};

export type EligibleHospital = {
  hospitalId: string;
  name: string;
  etaMinutes: number | null;
  score: number;
  scoreBreakdown: ScoreBreakdown;
  availableRequiredBeds: number;
  acceptingTransfers: boolean;
  capabilitySummary: string[];
};

export type RejectedHospital = {
  hospitalId: string;
  name: string;
  etaMinutes: number | null;
  reasons: string[];
};

export type RecommendationExplanation = {
  recommendationSummary: string;
  selectionReasons: string[];
  rejectedHospitalSummary: string[];
  operationalTradeoffs: string[];
  coordinatorBriefing: string;
  humanReviewStatement: string;
  dataDisclaimer: string;
  generatedByAI: boolean;
  source: string;
  modelName: string | null;
  aiStatus: string;
};

export type RecommendationEvidence = {
  requiredSpecialty: string;
  requiredProcedure: string;
  requiredBedType: string;
  recommendedHospitalCapabilityStatus: string | null;
  availableRequiredBeds: number | null;
  transferAcceptance: boolean | null;
  etaMinutes: number | null;
  rejectedHospitalReasons: Record<string, string[]>;
  syntheticTransferProtocol: string[];
  mcpToolsUsed: string[];
  mcpProtocolBoundaryUsed: boolean;
};

export type TransferRecommendationResponse = {
  caseId: string;
  eligibleHospitals: EligibleHospital[];
  recommendedHospital: EligibleHospital | null;
  rejectedHospitals: RejectedHospital[];
  humanApprovalRequired: boolean;
  dataDisclaimer: string;
  explanation: RecommendationExplanation | null;
  explanationSource: string | null;
  generatedByAI: boolean;
  aiStatus: string;
  explanationModel: string | null;
  evidence: RecommendationEvidence | null;
  transferSessionId: string | null;
};

export type TimelineEvent = { eventType: string; message: string; source: string; timestamp: string };
export type TransferSession = { transferSessionId: string; caseId: string; currentHospitalId: string; recommendedHospitalId: string | null; selectedHospitalId: string | null; status: string; createdAt: string; updatedAt: string; approvedAt: string | null; reservedAt: string | null; reservationReference: string | null; notificationStatus: string | null; recommendation: TransferRecommendationResponse; timeline: TimelineEvent[] };
export type Handoff = { transferSessionId: string; sections: { title: string; content: string }[]; dataDisclaimer: string };
export type Notification = { deliveryStatus: string; simulationNotice: string };

type ApiErrorBody = {
  detail?: string | Array<{ msg?: string }>;
};

export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_BASE_URL}/health`);
    return response.ok;
  } catch {
    return false;
  }
}

export async function recommendTransfer(
  payload: TransferRequest,
): Promise<TransferRecommendationResponse> {
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}/api/transfers/recommend`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error("Backend unavailable. Confirm the API is running on port 8000.");
  }

  if (!response.ok) {
    let message = `Request failed with HTTP ${response.status}.`;
    try {
      const body = (await response.json()) as ApiErrorBody;
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        message = body.detail.map((item) => item.msg).filter(Boolean).join("; ");
      }
    } catch {
      // Keep the HTTP status fallback when the backend does not return JSON.
    }
    throw new Error(message);
  }

  return (await response.json()) as TransferRecommendationResponse;
}

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, { method, headers: body ? { "Content-Type": "application/json" } : undefined, body: body ? JSON.stringify(body) : undefined });
  if (!response.ok) { const data = await response.json().catch(() => ({})); throw new Error(typeof data.detail === "string" ? data.detail : `Request failed with HTTP ${response.status}.`); }
  return response.status === 204 ? (undefined as T) : (await response.json()) as T;
}
export const approveTransfer = (id: string, body: { selectedHospitalId: string; approvedByRole: string; acknowledgementAccepted: boolean; operationalReason?: string }) => request<TransferSession>(`/api/transfers/${id}/approve`, "POST", body);
export const reserveTransfer = (id: string) => request<TransferSession>(`/api/transfers/${id}/reserve`, "POST");
export const getHandoff = (id: string) => request<Handoff>(`/api/transfers/${id}/handoff`);
export const notifyTransfer = (id: string) => request<Notification>(`/api/transfers/${id}/notify`, "POST");
export const resetDemo = () => request<void>("/api/transfers/demo/reset", "POST");
