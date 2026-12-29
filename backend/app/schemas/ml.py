"""Pydantic v2 schemas for Hybrid AI/ML predictions, human reviews, and model health."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import IssueSeverity


class PredictionReviewRequest(BaseModel):
    """Human verification decision recorded separately from original AI outputs."""

    decision: Literal["accepted", "corrected", "rejected"]
    reviewed_category_id: int | None = Field(default=None, ge=1, le=32767)
    reviewed_severity: IssueSeverity | None = None
    notes: str | None = Field(default=None, max_length=1000)


class PredictionReviewLogResponse(BaseModel):
    id: UUID
    prediction_id: UUID
    issue_id: UUID
    decision: str
    reviewed_category_id: int | None = None
    reviewed_category_name: str | None = None
    reviewed_severity: IssueSeverity | None = None
    notes: str | None = None
    reviewed_by: UUID
    created_at: datetime


class PredictionResponse(BaseModel):
    """Serialized AI prediction (sanitized when viewed by citizens)."""

    id: UUID
    issue_id: UUID
    predicted_category_id: int | None = None
    predicted_category: str | None = None
    predicted_severity: IssueSeverity | None = None
    severity_uncertainty: str | None = None
    overall_confidence: Decimal | None = None
    model_version: str
    prediction_mode: str
    prediction_status: str
    explanation: str | None = None
    requires_human_review: bool
    is_latest: bool
    review_status: str
    reviewed_category_id: int | None = None
    reviewed_category: str | None = None
    reviewed_severity: IssueSeverity | None = None
    reviewed_by: UUID | None = None
    review_notes: str | None = None
    reviewed_at: datetime | None = None
    # Detailed modality breakdowns & internal error text (included only for authorized duty scope).
    image_prediction: dict[str, Any] | None = None
    text_prediction: dict[str, Any] | None = None
    error_message: str | None = None
    review_logs: list[PredictionReviewLogResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class IssuePredictionsListResponse(BaseModel):
    latest: PredictionResponse | None = None
    history: list[PredictionResponse] = Field(default_factory=list)


class ModelComponentStatusResponse(BaseModel):
    component: str
    model_version: str
    mode: str
    architecture: str
    artifact_loaded: bool
    dataset_trained_on: str | None = None
    notes: str


class MLHealthResponse(BaseModel):
    ml_enabled: bool
    dev_baseline_enabled: bool
    auto_predict_on_create: bool
    components: list[dict[str, Any]]
