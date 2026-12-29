"""Hybrid AI/ML API endpoints (/api/v1/ml/*)."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_government_user
from app.core.config import get_settings
from app.core.rate_limit import rate_limit_by_user
from app.database.session import get_db
from app.ml.registry.model_registry import list_registered_models
from app.models.user import User
from app.schemas.ml import (
    IssuePredictionsListResponse,
    MLHealthResponse,
    ModelComponentStatusResponse,
    PredictionResponse,
    PredictionReviewRequest,
)
from app.services import ml_service

router = APIRouter(prefix="/ml", tags=["Hybrid AI/ML"])

_ml_predict_rate_limit = rate_limit_by_user(
    scope="ml_predict",
    max_requests_attr="RATE_LIMIT_ML_PREDICT_MAX",
    window_seconds_attr="RATE_LIMIT_ML_PREDICT_WINDOW_SECONDS",
    user_dependency=get_current_user,
)


@router.get("/health", response_model=MLHealthResponse, summary="ML subsystem readiness")
def ml_health() -> MLHealthResponse:
    """Return safe, path-free readiness info for each ML component."""
    settings = get_settings()
    models = list_registered_models()
    return MLHealthResponse(
        ml_enabled=settings.ML_ENABLED,
        dev_baseline_enabled=settings.ML_DEV_BASELINE_ENABLED,
        auto_predict_on_create=settings.ML_AUTO_PREDICT_ON_CREATE,
        components=[
            {
                "component": m.component,
                "mode": m.mode,
                "artifact_loaded": m.artifact_loaded,
                "model_version": m.model_version,
            }
            for m in models
        ],
    )


@router.get(
    "/models",
    response_model=list[ModelComponentStatusResponse],
    summary="List registered ML components (government officials/admins only)",
)
def list_models(
    _: User = Depends(require_government_user),
) -> list[ModelComponentStatusResponse]:
    """Return truthful metadata for Vision, NLP, and Severity components (no FS paths)."""
    return [
        ModelComponentStatusResponse(
            component=m.component,
            model_version=m.model_version,
            mode=m.mode,
            architecture=m.architecture,
            artifact_loaded=m.artifact_loaded,
            dataset_trained_on=m.dataset_trained_on,
            notes=m.notes,
        )
        for m in list_registered_models()
    ]


@router.post(
    "/predict/{issue_id}",
    response_model=PredictionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run or retry hybrid AI prediction for a complaint",
    dependencies=[Depends(_ml_predict_rate_limit)],
)
def trigger_prediction(
    issue_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PredictionResponse:
    """Trigger/retry hybrid prediction (preserves previous historical predictions)."""
    return ml_service.run_prediction_for_issue_api(
        db, issue_id=issue_id, current_user=current_user
    )


@router.get(
    "/predictions/{issue_id}",
    response_model=IssuePredictionsListResponse,
    summary="Get AI predictions for a complaint (RBAC-scoped & sanitized)",
)
def get_predictions(
    issue_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IssuePredictionsListResponse:
    """Return latest and historical AI predictions (sanitized for citizens)."""
    return ml_service.get_issue_predictions(
        db, issue_id=issue_id, current_user=current_user
    )


@router.post(
    "/predictions/{prediction_id}/review",
    response_model=PredictionResponse,
    summary="Record authorized human verification decision on an AI prediction",
)
def review_prediction(
    prediction_id: UUID,
    payload: PredictionReviewRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> PredictionResponse:
    """Accept, correct, or reject an AI suggestion without modifying original AI output."""
    return ml_service.review_prediction(
        db,
        prediction_id=prediction_id,
        payload=payload,
        current_user=current_user,
    )
