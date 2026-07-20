from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from app.models.transfer import TransferRecommendationResponse


class TransferCoordinationAgentResult(BaseModel):
    agent_run_id: str = Field(default_factory=lambda: str(uuid4()))
    recommended_hospital_id: str
    recommended_hospital_name: str
    summary: str
    rationale: str
    evidence_reviewed: list[str]
    excluded_hospitals: list[str]
    required_human_approval: Literal[True]
    proposed_next_action: Literal["human_review"]
    warnings: list[str] = Field(default_factory=list)
    tool_calls_completed: int = Field(ge=1)

    @field_validator("summary", "rationale")
    @classmethod
    def reject_action_or_clinical_instructions(cls, value: str) -> str:
        prohibited = ("reserve", "reservation", "notify", "notification", "treatment", "diagnos")
        if any(term in value.lower() for term in prohibited):
            raise ValueError("Agent output contains an action or clinical instruction outside its boundary.")
        return value


class AgentCoordinationResponse(BaseModel):
    transferSessionId: str
    agentRunId: str
    coordinationMode: Literal["openai_agent", "deterministic_fallback"]
    recommendation: TransferRecommendationResponse
    rationale: str
    evidenceReviewed: list[str]
    excludedHospitals: list[str]
    requiresHumanApproval: Literal[True] = True
    proposedNextAction: Literal["human_review"] = "human_review"
    toolCallsCompleted: int = 0
