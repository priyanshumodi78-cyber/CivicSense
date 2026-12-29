"""Phase 4 Hybrid AI/ML unit, persistence, RBAC, human-review, and resilience tests."""

import csv
from io import BytesIO
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.ml.config import DEV_NLP_VERSION, DEV_SEVERITY_VERSION, DEV_VISION_VERSION
from app.ml.evaluation.metrics import compute_classification_metrics
from app.ml.hybrid.predictor import run_hybrid_prediction
from app.ml.hybrid.reconciliation import reconcile_predictions
from app.ml.nlp.predict import TextPrediction, predict_text
from app.ml.nlp.preprocessing import clean_text
from app.ml.nlp.train import train_nlp_classifier
from app.ml.registry.model_registry import resolve_safe_artifact
from app.ml.severity.predict import estimate_severity
from app.ml.vision.predict import VisionPrediction, predict_image
from app.ml.vision.preprocessing import ImageValidationError, load_and_validate_image
from app.models import (
    CivicIssue,
    IssueCategory,
    IssuePrediction,
    PredictionReviewLog,
    User,
    UserRole,
)
from tests.conftest import login_and_get_headers


def _make_image_bytes(
    *,
    fmt: str = "PNG",
    size: tuple[int, int] = (64, 64),
    color: tuple[int, int, int] = (120, 140, 160),
    textured: bool = True,
) -> bytes:
    img = Image.new("RGB", size, color)
    if textured:
        pixels = img.load()
        assert pixels is not None
        for x in range(0, size[0], 4):
            for y in range(0, size[1], 4):
                pixels[x, y] = (
                    (color[0] + x * 3) % 256,
                    (color[1] + y * 3) % 256,
                    (color[2] + (x + y)) % 256,
                )
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _create_user(
    db_session: Session,
    *,
    email: str,
    password: str,
    role: UserRole,
    full_name: str,
    official_verified: bool = False,
) -> User:
    user = User(
        full_name=full_name,
        email=email,
        hashed_password=hash_password(password),
        role=role,
        is_active=True,
        is_verified=True,
        official_verified=official_verified,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


# ---------------------------------------------------------------------------
# 1. Vision preprocessing & honest untrained inference
# ---------------------------------------------------------------------------


def test_vision_preprocessing_valid_invalid_and_quality_warnings() -> None:
    png_bytes = _make_image_bytes(fmt="PNG", size=(64, 64))
    rgb, report = load_and_validate_image(png_bytes)
    assert rgb.mode == "RGB"
    assert report.format == "PNG"
    assert report.width == 64 and report.height == 64

    jpg_bytes = _make_image_bytes(fmt="JPEG", size=(64, 64))
    _, jpg_report = load_and_validate_image(jpg_bytes)
    assert jpg_report.format == "JPEG"

    # Low-light + low-contrast image triggers objective warnings.
    dark_bytes = _make_image_bytes(fmt="PNG", size=(64, 64), color=(5, 5, 5), textured=False)
    _, dark_report = load_and_validate_image(dark_bytes)
    assert dark_report.is_low_light is True
    assert dark_report.is_low_contrast is True
    assert len(dark_report.warnings) >= 2

    # Corrupted bytes, empty bytes, unsupported format, and tiny dimensions fail safely.
    with pytest.raises(ImageValidationError, match="empty"):
        load_and_validate_image(b"")
    with pytest.raises(ImageValidationError, match="Corrupted"):
        load_and_validate_image(b"not-an-image-at-all")
    with pytest.raises(ImageValidationError, match="Unsupported image format"):
        load_and_validate_image(_make_image_bytes(fmt="GIF", size=(64, 64)))
    with pytest.raises(ImageValidationError, match="below the minimum"):
        load_and_validate_image(_make_image_bytes(fmt="PNG", size=(16, 16)))


def test_vision_predict_never_uses_untrained_weights(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ML_VISION_CHECKPOINT", raising=False)
    monkeypatch.setenv("ML_DEV_BASELINE_ENABLED", "true")
    get_settings.cache_clear()

    skipped = predict_image(None)
    assert skipped.status == "skipped"
    assert skipped.category is None

    bad = predict_image(b"corrupt")
    assert bad.status == "failed"
    assert bad.category is None
    assert bad.error is not None

    valid = predict_image(_make_image_bytes(fmt="PNG", size=(64, 64)))
    assert valid.status == "unavailable"
    assert valid.mode == "development_baseline"
    assert valid.category is None
    assert valid.confidence is None
    assert valid.model_version == DEV_VISION_VERSION
    assert valid.quality is not None


# ---------------------------------------------------------------------------
# 2. NLP preprocessing, keyword baseline, and isolated trained TF-IDF pipeline
# ---------------------------------------------------------------------------


def test_nlp_preprocessing_preserves_unicode_and_handles_empty() -> None:
    empty = clean_text("   !!!  ")
    assert empty.is_empty is True
    assert empty.word_count == 0

    cleaned = clean_text("Huge Pothole! सड़क पर गहरा गड्ढा near School.")
    assert cleaned.is_empty is False
    assert "pothole" in cleaned.tokens
    assert "गड्ढा" in cleaned.normalized
    assert "school" in cleaned.tokens


def test_nlp_dev_baseline_and_trained_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ML_NLP_ARTIFACT", raising=False)
    monkeypatch.setenv("ML_DEV_BASELINE_ENABLED", "true")
    get_settings.cache_clear()

    skipped = predict_text("", "   ")
    assert skipped.status == "skipped"
    assert skipped.category is None

    baseline = predict_text("Deep pothole", "Big crater near school causing danger")
    assert baseline.status == "completed"
    assert baseline.mode == "development_baseline"
    assert baseline.category == "Pothole"
    assert baseline.model_version == DEV_NLP_VERSION
    assert "pothole" in baseline.matched_terms
    assert "school" in baseline.urgency_indicators

    # Hindi dev keyword baseline support.
    hindi = predict_text("सड़क समस्या", "यहाँ बड़ा कचरा पड़ा है")
    assert hindi.status == "completed"
    assert hindi.mode == "development_baseline"
    assert hindi.category == "Garbage"

    # Train a real mini Scikit-learn TF-IDF pipeline in tmp_path (zero repo pollution).
    csv_path = tmp_path / "mini_nlp.csv"
    rows = [
        ("deep pothole in the middle of the road", "Pothole"),
        ("large pothole damaged my car tire on highway", "Pothole"),
        ("road has dangerous potholes near junction", "Pothole"),
        ("two wide potholes filled with rainwater", "Pothole"),
        ("big crater pothole outside market gate", "Pothole"),
        ("pothole patch broke open again today", "Pothole"),
        ("garbage pile uncollected for five days", "Garbage"),
        ("trash dump overflowing near apartment", "Garbage"),
        ("household waste and rubbish blocking lane", "Garbage"),
        ("smelly garbage heap beside bus stop", "Garbage"),
        ("litter and plastic waste across park", "Garbage"),
        ("uncollected garbage bin overflowing badly", "Garbage"),
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["text", "label"])
        writer.writerows(rows)

    monkeypatch.setenv("ML_MODEL_DIR", str(tmp_path))
    get_settings.cache_clear()

    meta = train_nlp_classifier(
        data_csv=csv_path,
        dataset_name="synthetic-unit-test-only",
        output_name="test_nlp_tfidf.joblib",
        seed=42,
        test_size=0.25,
    )
    assert meta["component"] == "nlp"
    assert meta["test_metrics"]["samples"] == 3
    assert "confusion_matrix" in meta["test_metrics"]

    monkeypatch.setenv("ML_NLP_ARTIFACT", "test_nlp_tfidf.joblib")
    get_settings.cache_clear()

    trained_pred = predict_text("Overflowing garbage bin", "Uncollected trash pile")
    assert trained_pred.status == "completed"
    assert trained_pred.mode == "trained"
    assert trained_pred.category == "Garbage"
    assert trained_pred.probabilities


# ---------------------------------------------------------------------------
# 3. Severity estimation, reconciliation, evaluation metrics, path safety
# ---------------------------------------------------------------------------


def test_severity_estimation_respects_uncertainty_and_citizen_floor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ML_DEV_BASELINE_ENABLED", "true")
    monkeypatch.delenv("ML_SEVERITY_ARTIFACT", raising=False)
    get_settings.cache_clear()

    v_unavail = VisionPrediction(status="unavailable", mode="development_baseline")
    t_ok = TextPrediction(
        status="completed",
        mode="development_baseline",
        category="Garbage",
        confidence=0.7,
    )
    short_sev = estimate_severity(
        predicted_category="Garbage",
        description_text="trash",
        vision_pred=v_unavail,
        text_pred=t_ok,
        citizen_severity="high",
    )
    assert short_sev.status == "completed"
    assert short_sev.mode == "development_baseline"
    assert short_sev.model_version == DEV_SEVERITY_VERSION
    assert short_sev.severity in {"high", "critical"}
    assert short_sev.uncertainty == "high"
    assert any("Short description" in r for r in short_sev.reasons)

    # Risky terms elevate severity; agreeing dual trained models yield moderate uncertainty.
    v_tr = VisionPrediction(status="completed", mode="trained", category="Broken Streetlight", confidence=0.9)
    t_tr = TextPrediction(status="completed", mode="trained", category="Broken Streetlight", confidence=0.88)
    risky = estimate_severity(
        predicted_category="Broken Streetlight",
        description_text="Live wire sparking on dark street outside hospital causing accident risk",
        vision_pred=v_tr,
        text_pred=t_tr,
        citizen_severity="medium",
    )
    assert risky.severity == "critical"
    assert risky.uncertainty == "moderate"


def test_hybrid_reconciliation_agreement_disagreement_and_missing() -> None:
    # Agreement (both trained, above threshold -> no mandatory review)
    agree = reconcile_predictions(
        vision_pred=VisionPrediction(status="completed", mode="trained", category="Pothole", confidence=0.92),
        text_pred=TextPrediction(status="completed", mode="trained", category="Pothole", confidence=0.90),
        review_confidence_threshold=0.85,
    )
    assert agree.predicted_category == "Pothole"
    assert agree.disagreement is False
    assert agree.requires_human_review is False

    # Disagreement always forces human review.
    disagree = reconcile_predictions(
        vision_pred=VisionPrediction(status="completed", mode="trained", category="Damaged Road", confidence=0.85),
        text_pred=TextPrediction(status="completed", mode="trained", category="Drainage Problem", confidence=0.80),
        review_confidence_threshold=0.50,
    )
    assert disagree.disagreement is True
    assert disagree.requires_human_review is True
    assert "Disagreement" in disagree.summary

    # Both missing -> None + review required.
    missing = reconcile_predictions(
        vision_pred=VisionPrediction(status="skipped", mode="unavailable"),
        text_pred=TextPrediction(status="skipped", mode="unavailable"),
    )
    assert missing.predicted_category is None
    assert missing.requires_human_review is True


def test_hybrid_engine_disabled_and_path_traversal_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ML_MODEL_DIR", str(tmp_path))
    monkeypatch.setenv("ML_ENABLED", "false")
    get_settings.cache_clear()

    disabled = run_hybrid_prediction(title="Pothole", description="Deep hole on road")
    assert disabled.prediction_status == "unavailable"
    assert disabled.prediction_mode == "unavailable"
    assert disabled.predicted_category is None
    assert disabled.requires_human_review is True

    # Safe artifact registry blocks path traversal and absolute paths.
    secret = tmp_path.parent / "outside_secret.pt"
    secret.write_bytes(b"secret")
    try:
        assert resolve_safe_artifact("../outside_secret.pt") is None
        assert resolve_safe_artifact("/etc/passwd") is None
        assert resolve_safe_artifact("sub/model.pt") is None
        assert resolve_safe_artifact("missing.pt") is None
    finally:
        secret.unlink(missing_ok=True)


def test_evaluation_metrics_calculation() -> None:
    metrics = compute_classification_metrics(
        ["Pothole", "Pothole", "Garbage", "Garbage"],
        ["Pothole", "Garbage", "Garbage", "Garbage"],
        labels=["Pothole", "Garbage"],
    )
    assert metrics["samples"] == 4
    assert metrics["accuracy"] == 0.75
    assert metrics["confusion_matrix"] == [[1, 1], [0, 2]]
    assert metrics["per_class"]["Pothole"]["recall"] == 0.5
    assert metrics["per_class"]["Garbage"]["recall"] == 1.0


# ---------------------------------------------------------------------------
# 4. API, DB persistence, RBAC, human review audit, resilience, rate limiting
# ---------------------------------------------------------------------------


def test_ml_health_and_models_rbac_and_openapi(
    client: TestClient,
    citizen_user: User,
    db_session: Session,
) -> None:
    # OpenAPI includes all Phase 4 ML routes.
    paths = client.get("/openapi.json").json()["paths"]
    for route in (
        "/api/v1/ml/health",
        "/api/v1/ml/models",
        "/api/v1/ml/predict/{issue_id}",
        "/api/v1/ml/predictions/{issue_id}",
        "/api/v1/ml/predictions/{prediction_id}/review",
    ):
        assert route in paths, f"Missing OpenAPI route: {route}"

    # /ml/health is public and exposes no absolute filesystem paths.
    health = client.get("/api/v1/ml/health")
    assert health.status_code == 200
    health_body = health.json()
    assert len(health_body["components"]) == 3
    assert "/Users/" not in health.text

    # /ml/models requires government/admin role.
    assert client.get("/api/v1/ml/models").status_code == 401
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")
    assert client.get("/api/v1/ml/models", headers=cit_h).status_code == 403

    official = _create_user(
        db_session,
        email="gov.models@example.com",
        password="OfficialPass123",
        role=UserRole.GOVERNMENT_OFFICIAL,
        full_name="Model Viewer",
        official_verified=True,
    )
    gov_h, _ = login_and_get_headers(client, email=official.email, password="OfficialPass123")
    models_resp = client.get("/api/v1/ml/models", headers=gov_h)
    assert models_resp.status_code == 200
    items = models_resp.json()
    assert {m["component"] for m in items} == {"vision", "nlp", "severity"}
    assert "/Users/" not in models_resp.text


def test_ml_prediction_persistence_rbac_sanitization_and_human_review(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    other_citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ML_ENABLED", "true")
    monkeypatch.setenv("ML_DEV_BASELINE_ENABLED", "true")
    monkeypatch.delenv("ML_VISION_CHECKPOINT", raising=False)
    monkeypatch.delenv("ML_NLP_ARTIFACT", raising=False)
    get_settings.cache_clear()

    sa = _create_user(
        db_session,
        email="sa.ml@example.com",
        password="SuperPass123",
        role=UserRole.SUPER_ADMIN,
        full_name="SA ML",
        official_verified=True,
    )
    off_in_scope = _create_user(
        db_session,
        email="off.in.ml@example.com",
        password="OfficialPass123",
        role=UserRole.GOVERNMENT_OFFICIAL,
        full_name="In-Scope Official",
        official_verified=True,
    )
    off_out_scope = _create_user(
        db_session,
        email="off.out.ml@example.com",
        password="OfficialPass123",
        role=UserRole.GOVERNMENT_OFFICIAL,
        full_name="Out-of-Scope Official",
        official_verified=True,
    )

    sa_h, _ = login_and_get_headers(client, email=sa.email, password="SuperPass123")
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")
    other_h, _ = login_and_get_headers(
        client, email=other_citizen_user.email, password="OtherPass123"
    )
    in_h, _ = login_and_get_headers(client, email=off_in_scope.email, password="OfficialPass123")
    out_h, _ = login_and_get_headers(client, email=off_out_scope.email, password="OfficialPass123")

    # Configure authority & active verified membership for off_in_scope only.
    auth = client.post(
        "/api/v1/government/authorities",
        headers=sa_h,
        json={"name": "ML Ward Auth", "authority_type": "municipality", "state": "State"},
    ).json()
    client.post(
        "/api/v1/government/officials",
        headers=sa_h,
        json={
            "user_id": str(off_in_scope.id),
            "authority_id": auth["id"],
            "designation": "AE",
            "is_verified": True,
        },
    )

    # Citizen creates a complaint (submitted category intentionally 'Other').
    other_cat_id = seeded_categories["Other"].id
    pothole_cat_id = seeded_categories["Pothole"].id
    issue_resp = client.post(
        "/api/v1/issues/",
        headers=cit_h,
        json={
            "category_id": other_cat_id,
            "title": "Deep pothole near school gate",
            "description": "Large pothole crater on main road causing danger.",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "severity": "medium",
        },
    )
    assert issue_resp.status_code == 201, issue_resp.text
    issue_id = issue_resp.json()["id"]

    # Assign issue to authority so off_in_scope has duty scope.
    assign_resp = client.post(
        "/api/v1/government/assignments",
        headers=sa_h,
        json={"issue_id": issue_id, "authority_id": auth["id"], "remarks": "Initial routing"},
    )
    assert assign_resp.status_code in (200, 201), assign_resp.text

    # Unauthenticated, other citizen, and out-of-scope official are rejected.
    assert client.post(f"/api/v1/ml/predict/{issue_id}").status_code == 401
    assert client.post(f"/api/v1/ml/predict/{issue_id}", headers=other_h).status_code == 403
    assert client.post(f"/api/v1/ml/predict/{issue_id}", headers=out_h).status_code == 403
    assert client.get(f"/api/v1/ml/predictions/{issue_id}", headers=other_h).status_code == 403
    assert client.get(f"/api/v1/ml/predictions/{issue_id}", headers=out_h).status_code == 403

    # Owner triggers prediction #1 -> sanitized response for citizen.
    pred1 = client.post(f"/api/v1/ml/predict/{issue_id}", headers=cit_h)
    assert pred1.status_code == 201, pred1.text
    p1 = pred1.json()
    assert p1["predicted_category"] == "Pothole"
    assert p1["prediction_mode"] == "development_baseline"
    assert p1["requires_human_review"] is True
    assert p1["is_latest"] is True
    assert p1["image_prediction"] is None
    assert p1["text_prediction"] is None
    assert p1["review_logs"] == []

    # AI NEVER overwrites citizen-submitted category, severity, or status!
    issue_db = db_session.get(CivicIssue, UUID(issue_id))
    assert issue_db is not None
    assert issue_db.category_id == other_cat_id
    assert issue_db.severity.value == "medium"
    assert issue_db.status.value == "reported"

    # Retry creates prediction #2 and marks #1 as historical (is_latest=False).
    pred2 = client.post(f"/api/v1/ml/predict/{issue_id}", headers=in_h)
    assert pred2.status_code == 201, pred2.text
    p2 = pred2.json()
    assert p2["id"] != p1["id"]
    assert p2["is_latest"] is True
    # In-scope official receives full Vision/NLP modality breakdown.
    assert p2["text_prediction"] is not None
    assert p2["image_prediction"] is not None

    history_rows = db_session.scalars(
        select(IssuePrediction).where(IssuePrediction.issue_id == UUID(issue_id))
    ).all()
    assert len(history_rows) == 2
    assert sum(1 for r in history_rows if r.is_latest) == 1

    # Citizen & out-of-scope official cannot review.
    assert (
        client.post(
            f"/api/v1/ml/predictions/{p2['id']}/review",
            headers=cit_h,
            json={"decision": "accepted"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/ml/predictions/{p2['id']}/review",
            headers=out_h,
            json={"decision": "accepted"},
        ).status_code
        == 403
    )

    # 'corrected' requires category or severity.
    assert (
        client.post(
            f"/api/v1/ml/predictions/{p2['id']}/review",
            headers=in_h,
            json={"decision": "corrected", "notes": "Missing correction field"},
        ).status_code
        == 400
    )

    # Authorized duty official records 'corrected' review -> appends PredictionReviewLog
    # without overwriting original AI prediction fields.
    rev = client.post(
        f"/api/v1/ml/predictions/{p2['id']}/review",
        headers=in_h,
        json={
            "decision": "corrected",
            "reviewed_category_id": pothole_cat_id,
            "reviewed_severity": "high",
            "notes": "Verified severe road hazard on site.",
        },
    )
    assert rev.status_code == 200, rev.text
    rev_body = rev.json()
    assert rev_body["review_status"] == "corrected"
    assert rev_body["predicted_category"] == "Pothole"
    assert rev_body["reviewed_category"] == "Pothole"
    assert rev_body["reviewed_severity"] == "high"
    assert len(rev_body["review_logs"]) == 1

    # Audit log row persisted.
    logs = db_session.scalars(
        select(PredictionReviewLog).where(PredictionReviewLog.prediction_id == UUID(p2["id"]))
    ).all()
    assert len(logs) == 1

    # Citizen sees sanitized review_status only — never internal review_notes/reviewer/logs.
    cit_get = client.get(f"/api/v1/ml/predictions/{issue_id}", headers=cit_h).json()
    assert len(cit_get["history"]) == 2
    assert cit_get["latest"]["review_status"] == "corrected"
    assert cit_get["latest"]["review_notes"] is None
    assert cit_get["latest"]["reviewed_by"] is None
    assert cit_get["latest"]["review_logs"] == []


def test_complaint_creation_survives_ml_failure_and_predict_rate_limit(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy.orm import sessionmaker

    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")

    # Even if background ML raises an unexpected error, complaint creation succeeds cleanly.
    from app.services import ml_service

    def _boom(**_kwargs):
        raise RuntimeError("Simulated ML crash")

    test_session_factory = sessionmaker(autocommit=False, autoflush=False, bind=db_session.get_bind())
    monkeypatch.setattr(ml_service, "get_session_factory", lambda: test_session_factory)
    monkeypatch.setattr(ml_service, "run_hybrid_prediction", _boom)
    monkeypatch.setenv("ML_AUTO_PREDICT_ON_CREATE", "true")
    get_settings.cache_clear()

    issue_resp = client.post(
        "/api/v1/issues/",
        headers=cit_h,
        json={
            "category_id": seeded_categories["Garbage"].id,
            "title": "Garbage overflow test",
            "description": "Submission must succeed even if ML crashes.",
            "latitude": 12.97,
            "longitude": 77.59,
        },
    )
    assert issue_resp.status_code == 201, issue_resp.text
    issue_id = issue_resp.json()["id"]
    ml_service.run_prediction_in_background(UUID(issue_id))

    # Rate limit enforcement on POST /api/v1/ml/predict/{issue_id}.
    monkeypatch.setenv("ML_AUTO_PREDICT_ON_CREATE", "false")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_ML_PREDICT_MAX", "2")
    monkeypatch.setenv("RATE_LIMIT_ML_PREDICT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("ML_ENABLED", "false")
    get_settings.cache_clear()
    monkeypatch.setattr(ml_service, "run_hybrid_prediction", run_hybrid_prediction)

    assert client.post(f"/api/v1/ml/predict/{issue_id}", headers=cit_h).status_code == 201
    assert client.post(f"/api/v1/ml/predict/{issue_id}", headers=cit_h).status_code == 201
    blocked = client.post(f"/api/v1/ml/predict/{issue_id}", headers=cit_h)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
