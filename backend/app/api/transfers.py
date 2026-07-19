from fastapi import APIRouter, Depends, HTTPException, status

from app.models.transfer import TransferRecommendationRequest, TransferRecommendationResponse
from app.services.hospital_service import HospitalService, get_hospital_service
from app.services.openai_service import ExplanationService, get_explanation_service
from app.services.ranking_service import RecommendationUnsupportedError, recommend_hospitals

router = APIRouter(prefix="/api/transfers", tags=["transfers"])


@router.post("/recommend", response_model=TransferRecommendationResponse)
def recommend_transfer(
    transfer_request: TransferRecommendationRequest,
    hospital_service: HospitalService = Depends(get_hospital_service),
    explanation_service: ExplanationService = Depends(get_explanation_service),
) -> TransferRecommendationResponse:
    hospitals = hospital_service.list_hospitals()

    if hospital_service.get_hospital(transfer_request.current_hospital_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Current hospital ID '{transfer_request.current_hospital_id}' was not found.",
        )

    try:
        deterministic_response = recommend_hospitals(transfer_request, hospitals)
        return explanation_service.explain(transfer_request, deterministic_response)
    except RecommendationUnsupportedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
