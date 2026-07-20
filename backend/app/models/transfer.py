from typing import Optional

from pydantic import BaseModel, Field


class TransferRecommendationRequest(BaseModel):
    caseId: str = Field(min_length=1)
    currentHospitalId: str = Field(min_length=1)
    requiredSpecialty: str = Field(min_length=1)
    requiredProcedure: str = Field(min_length=1)
    requiredBedType: str = Field(min_length=1)
    urgency: str = Field(min_length=1)

    @property
    def case_id(self) -> str:
        return self.caseId

    @property
    def current_hospital_id(self) -> str:
        return self.currentHospitalId

    @property
    def required_specialty(self) -> str:
        return self.requiredSpecialty

    @property
    def required_procedure(self) -> str:
        return self.requiredProcedure

    @property
    def required_bed_type(self) -> str:
        return self.requiredBedType


class ScoreBreakdown(BaseModel):
    specialtyMatch: float
    procedureMatch: float
    bedAvailability: float
    acceptingTransfers: float
    eta: float

    @property
    def specialty_match(self) -> float:
        return self.specialtyMatch

    @property
    def procedure_match(self) -> float:
        return self.procedureMatch

    @property
    def bed_availability(self) -> float:
        return self.bedAvailability

    @property
    def accepting_transfers(self) -> float:
        return self.acceptingTransfers


class EligibleHospital(BaseModel):
    hospitalId: str
    name: str
    address: str = ""
    latitude: float = 0
    longitude: float = 0
    etaMinutes: int | None
    score: float
    scoreBreakdown: ScoreBreakdown
    availableRequiredBeds: int
    acceptingTransfers: bool
    capabilitySummary: list[str]

    @property
    def hospital_id(self) -> str:
        return self.hospitalId

    @property
    def eta_minutes(self) -> int | None:
        return self.etaMinutes

    @property
    def score_breakdown(self) -> ScoreBreakdown:
        return self.scoreBreakdown

    @property
    def available_required_beds(self) -> int:
        return self.availableRequiredBeds

    @property
    def accepting_transfers(self) -> bool:
        return self.acceptingTransfers

    @property
    def capability_summary(self) -> list[str]:
        return self.capabilitySummary


class RejectedHospital(BaseModel):
    hospitalId: str
    name: str
    address: str = ""
    latitude: float = 0
    longitude: float = 0
    etaMinutes: int | None
    reasons: list[str]

    @property
    def hospital_id(self) -> str:
        return self.hospitalId

    @property
    def eta_minutes(self) -> int | None:
        return self.etaMinutes


class RecommendationExplanation(BaseModel):
    recommendationSummary: str
    selectionReasons: list[str]
    rejectedHospitalSummary: list[str]
    operationalTradeoffs: list[str]
    coordinatorBriefing: str
    humanReviewStatement: str
    dataDisclaimer: str
    generatedByAI: bool
    source: str
    modelName: str | None = None
    aiStatus: str


class RecommendationEvidence(BaseModel):
    requiredSpecialty: str
    requiredProcedure: str
    requiredBedType: str
    recommendedHospitalCapabilityStatus: str | None = None
    availableRequiredBeds: int | None = None
    transferAcceptance: bool | None = None
    etaMinutes: int | None = None
    rejectedHospitalReasons: dict[str, list[str]]
    syntheticTransferProtocol: list[str]
    mcpToolsUsed: list[str]
    mcpProtocolBoundaryUsed: bool = False


class TransferRecommendationResponse(BaseModel):
    caseId: str
    eligibleHospitals: list[EligibleHospital]
    recommendedHospital: Optional[EligibleHospital]
    rejectedHospitals: list[RejectedHospital]
    humanApprovalRequired: bool
    dataDisclaimer: str
    explanation: RecommendationExplanation | None = None
    explanationSource: str | None = None
    generatedByAI: bool = False
    aiStatus: str = "not_configured"
    explanationModel: str | None = None
    evidence: RecommendationEvidence | None = None
    transferSessionId: str | None = None

    @property
    def case_id(self) -> str:
        return self.caseId

    @property
    def eligible_hospitals(self) -> list[EligibleHospital]:
        return self.eligibleHospitals

    @property
    def recommended_hospital(self) -> Optional[EligibleHospital]:
        return self.recommendedHospital

    @property
    def rejected_hospitals(self) -> list[RejectedHospital]:
        return self.rejectedHospitals

    @property
    def human_approval_required(self) -> bool:
        return self.humanApprovalRequired

    @property
    def data_disclaimer(self) -> str:
        return self.dataDisclaimer


class ApprovalRequest(BaseModel):
    selectedHospitalId: str = Field(min_length=1)
    approvedByRole: str = Field(min_length=1)
    acknowledgementAccepted: bool
    operationalReason: str | None = None


class TransferTimelineEvent(BaseModel):
    eventType: str
    message: str
    source: str
    timestamp: str


class TransferSessionResponse(BaseModel):
    transferSessionId: str
    caseId: str
    currentHospitalId: str
    recommendedHospitalId: str | None
    selectedHospitalId: str | None
    status: str
    createdAt: str
    updatedAt: str
    approvedAt: str | None = None
    reservedAt: str | None = None
    reservationReference: str | None = None
    notificationStatus: str | None = None
    recommendation: TransferRecommendationResponse
    timeline: list[TransferTimelineEvent]


class HandoffSection(BaseModel):
    title: str
    content: str


class TransferHandoffResponse(BaseModel):
    transferSessionId: str
    sections: list[HandoffSection]
    dataDisclaimer: str


class SimulatedNotificationResponse(BaseModel):
    transferSessionId: str
    receivingHospital: str
    reservationReference: str
    caseId: str
    requiredCapability: str
    etaMinutes: int | None
    notificationTimestamp: str
    deliveryStatus: str = "simulated-delivered"
    simulationNotice: str = "Simulated notification only; no real hospital was contacted."
