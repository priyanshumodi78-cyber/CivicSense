"""Service layer integrating Hybrid AI/ML predictions with PostgreSQL, RBAC, and human review."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.api.v1.deps import has_department_scope, is_platform_admin
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, BadRequestError, NotFoundError
from app.core.logging import get_logger
from app.database.session import get_session_factory

_logger = get_logger("ml")
from app.ml.hybrid.predictor import run_hybrid_prediction
from app.models.civic_issue import CivicIssue
from app.models.enums import GOVERNMENT_ROLES
from app.models.issue_category import IssueCategory
from app.models.issue_prediction import IssuePrediction, PredictionReviewLog
from app.models.user import User
from app.schemas.ml import (
    IssuePredictionsListResponse,
    PredictionResponse,
    PredictionReviewLogResponse,
    PredictionReviewRequest,
)
from app.services.issue_service import _assert_can_access_issue, _has_duty_scope
from app.services.storage_service import get_image_storage


def _load_issue_image_bytes(image_url: str | None) -> bytes | None:
    """Safely load uploaded image bytes from local storage if referenced by `/api/v1/uploads/images/`."""
    if not image_url:
        return None
    prefix = "/api/v1/uploads/images/"
    if not image_url.startswith(prefix):
        return None
    filename = image_url[len(prefix):].strip()
    try:
        storage = get_image_storage()
        path, _ = storage.resolve_path(filename)
        return path.read_bytes()
    except Exception:
        return None


def _resolve_category_id(db: Session, name: str | None) -> int | None:
    if not name:
        return None
    cat = db.scalar(select(IssueCategory).where(IssueCategory.name == name))
    return cat.id if cat else None


def _serialize_prediction(
    prediction: IssuePrediction,
    *,
    include_internal_details: bool,
) -> PredictionResponse:
    return PredictionResponse(
        id=prediction.id,
        issue_id=prediction.issue_id,
        predicted_category_id=prediction.predicted_category_id,
        predicted_category=(
            prediction.predicted_category.name if prediction.predicted_category else None
        ),
        predicted_severity=prediction.predicted_severity,
        severity_uncertainty=prediction.severity_uncertainty,
        overall_confidence=prediction.overall_confidence,
        model_version=prediction.model_version,
        prediction_mode=prediction.prediction_mode,
        prediction_status=prediction.prediction_status,
        explanation=prediction.explanation,
        requires_human_review=prediction.requires_human_review,
        is_latest=prediction.is_latest,
        review_status=prediction.review_status,
        reviewed_category_id=(
            prediction.reviewed_category_id if include_internal_details else None
        ),
        reviewed_category=(
            prediction.reviewed_category.name
            if include_internal_details and prediction.reviewed_category
            else None
        ),
        reviewed_severity=(
            prediction.reviewed_severity if include_internal_details else None
        ),
        reviewed_by=prediction.reviewed_by if include_internal_details else None,
        review_notes=prediction.review_notes if include_internal_details else None,
        reviewed_at=prediction.reviewed_at if include_internal_details else None,
        image_prediction=prediction.image_prediction if include_internal_details else None,
        text_prediction=prediction.text_prediction if include_internal_details else None,
        error_message=prediction.error_message if include_internal_details else None,
        review_logs=(
            [
                PredictionReviewLogResponse(
                    id=log.id,
                    prediction_id=log.prediction_id,
                    issue_id=log.issue_id,
                    decision=log.decision,
                    reviewed_category_id=log.reviewed_category_id,
                    reviewed_category_name=(
                        log.reviewed_category.name if log.reviewed_category else None
                    ),
                    reviewed_severity=log.reviewed_severity,
                    notes=log.notes,
                    reviewed_by=log.reviewed_by,
                    created_at=log.created_at,
                )
                for log in prediction.review_logs
            ]
            if include_internal_details
            else []
        ),
        created_at=prediction.created_at,
        updated_at=prediction.updated_at,
    )


def _load_prediction_with_rels(db: Session, prediction_id: UUID) -> IssuePrediction | None:
    stmt = (
        select(IssuePrediction)
        .options(
            selectinload(IssuePrediction.predicted_category),
            selectinload(IssuePrediction.reviewed_category),
            selectinload(IssuePrediction.review_logs).selectinload(
                PredictionReviewLog.reviewed_category
            ),
        )
        .where(IssuePrediction.id == prediction_id)
    )
    return db.scalar(stmt)


def execute_and_persist_prediction(
    db: Session,
    *,
    issue: CivicIssue,
) -> IssuePrediction:
    """Run hybrid AI prediction and append a new historical IssuePrediction row.

    NEVER modifies `issue.category_id`, `issue.severity`, `issue.status`, or assignments.
    """
    image_bytes = _load_issue_image_bytes(issue.image_url)
    result = run_hybrid_prediction(
        title=issue.title,
        description=issue.description,
        image_bytes=image_bytes,
        citizen_severity=issue.severity.value if issue.severity else None,
    )
    pred_cat_id = _resolve_category_id(db, result.predicted_category)

    # Preserve previous records as historical; mark latest pointer atomically.
    db.execute(
        update(IssuePrediction)
        .where(IssuePrediction.issue_id == issue.id, IssuePrediction.is_latest.is_(True))
        .values(is_latest=False)
    )

    confidence = (
        Decimal(str(round(result.overall_confidence, 4)))
        if result.overall_confidence is not None
        else None
    )

    record = IssuePrediction(
        issue_id=issue.id,
        predicted_category_id=pred_cat_id,
        predicted_severity=result.predicted_severity,  # type: ignore[arg-type]
        severity_uncertainty=result.severity_uncertainty,
        image_prediction=result.image_prediction,
        text_prediction=result.text_prediction,
        overall_confidence=confidence,
        model_version=result.model_version,
        prediction_mode=result.prediction_mode,
        prediction_status=result.prediction_status,
        explanation=result.explanation,
        error_message=result.error_message,
        requires_human_review=result.requires_human_review,
        is_latest=True,
        review_status="pending",
    )
    db.add(record)
    db.commit()
    loaded = _load_prediction_with_rels(db, record.id)
    return loaded if loaded is not None else record


def run_prediction_for_issue_api(
    db: Session,
    *,
    issue_id: UUID,
    current_user: User,
) -> PredictionResponse:
    """Authorized API trigger/retry for running hybrid prediction on a complaint."""
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise NotFoundError("Civic issue not found.")
    _assert_can_access_issue(db, issue, current_user)
    record = execute_and_persist_prediction(db, issue=issue)
    include_details = _has_duty_scope(db, issue, current_user)
    return _serialize_prediction(record, include_internal_details=include_details)


def run_prediction_in_background(issue_id: UUID) -> None:
    """Non-blocking background task executed after complaint creation.

    Uses its own scoped DB session and never propagates exceptions to the caller.
    """
    settings = get_settings()
    if not settings.ML_ENABLED or not settings.ML_AUTO_PREDICT_ON_CREATE:
        return

    try:
        session_factory = get_session_factory()
        with session_factory() as db:
            issue = db.get(CivicIssue, issue_id)
            if issue is None:
                return
            execute_and_persist_prediction(db, issue=issue)
    except Exception as exc:
        # Complaint submission must never fail or crash because ML processing failed.
        _logger.warning("Background ML prediction failed safely: %s", type(exc).__name__)
        return


def get_issue_predictions(
    db: Session,
    *,
    issue_id: UUID,
    current_user: User,
) -> IssuePredictionsListResponse:
    """Return latest and historical AI predictions respecting ownership/duty-scope RBAC."""
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise NotFoundError("Civic issue not found.")
    _assert_can_access_issue(db, issue, current_user)

    include_details = _has_duty_scope(db, issue, current_user)
    stmt = (
        select(IssuePrediction)
        .options(
            selectinload(IssuePrediction.predicted_category),
            selectinload(IssuePrediction.reviewed_category),
            selectinload(IssuePrediction.review_logs).selectinload(
                PredictionReviewLog.reviewed_category
            ),
        )
        .where(IssuePrediction.issue_id == issue_id)
        .order_by(IssuePrediction.created_at.desc())
    )
    rows = list(db.scalars(stmt).all())
    serialized = [
        _serialize_prediction(row, include_internal_details=include_details) for row in rows
    ]
    latest = next((item for item in serialized if item.is_latest), serialized[0] if serialized else None)
    return IssuePredictionsListResponse(latest=latest, history=serialized)


def review_prediction(
    db: Session,
    *,
    prediction_id: UUID,
    payload: PredictionReviewRequest,
    current_user: User,
) -> PredictionResponse:
    """Record an auditable human verification decision without altering original AI fields."""
    prediction = db.get(IssuePrediction, prediction_id)
    if prediction is None:
        raise NotFoundError("Prediction not found.")

    issue = db.get(CivicIssue, prediction.issue_id)
    if issue is None:
        raise NotFoundError("Associated civic issue not found.")

    # Only platform admins or verified officials with duty scope over THIS issue may review.
    if not is_platform_admin(current_user):
        if (
            current_user.role not in GOVERNMENT_ROLES
            or issue.authority_id is None
            or not has_department_scope(db, current_user, issue.authority_id, issue.department_id)
        ):
            raise AuthorizationError(
                "Only authorized government officials in scope can review AI predictions."
            )

    if payload.decision == "corrected" and (
        payload.reviewed_category_id is None and payload.reviewed_severity is None
    ):
        raise BadRequestError(
            "Provide reviewed_category_id or reviewed_severity when marking a prediction as corrected."
        )

    if payload.reviewed_category_id is not None:
        if db.get(IssueCategory, payload.reviewed_category_id) is None:
            raise BadRequestError("Selected reviewed category does not exist.")

    now = datetime.now(timezone.utc)
    prediction.review_status = payload.decision
    prediction.reviewed_category_id = payload.reviewed_category_id
    prediction.reviewed_severity = payload.reviewed_severity
    prediction.reviewed_by = current_user.id
    prediction.review_notes = payload.notes.strip() if payload.notes else None
    prediction.reviewed_at = now

    log_entry = PredictionReviewLog(
        prediction_id=prediction.id,
        issue_id=issue.id,
        decision=payload.decision,
        reviewed_category_id=payload.reviewed_category_id,
        reviewed_severity=payload.reviewed_severity,
        notes=prediction.review_notes,
        reviewed_by=current_user.id,
    )
    db.add(log_entry)
    db.commit()

    loaded = _load_prediction_with_rels(db, prediction.id)
    assert loaded is not None
    return _serialize_prediction(loaded, include_internal_details=True)
