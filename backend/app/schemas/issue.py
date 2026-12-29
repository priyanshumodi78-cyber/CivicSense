"""Pydantic v2 request and response schemas for civic issues and status history."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AssignmentStatus, IssueSeverity, IssueStatus


class IssueCategorySummary(BaseModel):
    """Compact category metadata embedded in issue responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    is_active: bool


class AssignedAuthoritySummary(BaseModel):
    """Sanitized authority info exposed to citizens and officials."""

    id: UUID
    name: str
    authority_type: str
    state: str
    district: str | None = None


class AssignedDepartmentSummary(BaseModel):
    """Sanitized department info exposed to citizens and officials."""

    id: UUID
    name: str
    department_code: str


class IssueStatusHistoryResponse(BaseModel):
    """Audit entry for a civic issue status transition."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    issue_id: UUID
    old_status: IssueStatus | None = None
    new_status: IssueStatus
    changed_by: UUID
    remarks: str | None = None
    is_internal: bool = False
    created_at: datetime


class IssueCreateRequest(BaseModel):
    """Payload to submit a new civic issue with geographic coordinates."""

    category_id: int = Field(..., ge=1, le=32767)
    title: str = Field(..., min_length=3, max_length=150)
    description: str = Field(..., min_length=5, max_length=4000)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    address: str | None = Field(default=None, max_length=500)
    image_url: str | None = Field(default=None, max_length=2048)
    severity: IssueSeverity = IssueSeverity.MEDIUM

    @field_validator("title", "description")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("address")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if (
            cleaned.startswith("/api/v1/uploads/images/")
            or cleaned.startswith("https://")
            or cleaned.startswith("http://")
        ):
            return cleaned
        raise ValueError(
            "image_url must be a valid uploaded image path or http(s) URL."
        )


class IssueUpdateRequest(BaseModel):
    """Authorized partial update payload for civic issue metadata and/or status."""

    category_id: int | None = Field(default=None, ge=1, le=32767)
    title: str | None = Field(default=None, min_length=3, max_length=150)
    description: str | None = Field(default=None, min_length=5, max_length=4000)
    address: str | None = Field(default=None, max_length=500)
    image_url: str | None = Field(default=None, max_length=2048)
    severity: IssueSeverity | None = None
    status: IssueStatus | None = None
    remarks: str | None = Field(default=None, max_length=1000)
    is_internal: bool = False

    @field_validator("title", "description")
    @classmethod
    def strip_non_empty_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("address", "remarks")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if (
            cleaned.startswith("/api/v1/uploads/images/")
            or cleaned.startswith("https://")
            or cleaned.startswith("http://")
        ):
            return cleaned
        raise ValueError(
            "image_url must be a valid uploaded image path or http(s) URL."
        )


class IssueResponse(BaseModel):
    """Serialized civic issue with coordinates and sanitized authority routing details."""

    id: UUID
    citizen_id: UUID
    category_id: int
    category_name: str | None = None
    title: str
    description: str
    image_url: str | None = None
    latitude: float
    longitude: float
    address: str | None = None
    severity: IssueSeverity
    status: IssueStatus
    assignment_status: AssignmentStatus = AssignmentStatus.UNASSIGNED
    assigned_authority: AssignedAuthoritySummary | None = None
    assigned_department: AssignedDepartmentSummary | None = None
    ai_confidence: Decimal | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None
    status_history: list[IssueStatusHistoryResponse] = Field(default_factory=list)


class NearbyIssueResponse(IssueResponse):
    """Civic issue returned by spatial proximity search with distance in meters."""

    distance_meters: float
