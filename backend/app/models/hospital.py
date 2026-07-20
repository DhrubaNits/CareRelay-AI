from pydantic import BaseModel, Field


class Hospital(BaseModel):
    id: str
    name: str
    address: str
    latitude: float
    longitude: float
    eta_minutes: int | None = Field(default=None, ge=0)
    active: bool
    accepting_transfers: bool
    specialties: list[str]
    supported_procedures: list[str]
    bed_availability: dict[str, int]
    capabilities: list[str] = Field(default_factory=list)
    notes: str | None = None
