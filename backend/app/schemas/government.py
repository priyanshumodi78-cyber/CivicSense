"""Pydantic v2 schemas for government authorities, jurisdictions, departments, officials, and routing."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import AssignmentStatus, AuthorityType, UserRole


# ---------------------------------------------------------------------------
# Government Authorities
# ---------------------------------------------------------------------------


class AuthorityCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    authority_type: AuthorityType
    parent_authority_id: UUID | None = None
    official_code: str | None = Field(default=None, max_length=80)
    state: str = Field(..., min_length=2, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    contact_email: EmailStr | None = None
    is_active: bool = True

    @field_validator("name", "state")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Value must contain at least 2 characters.")
        return cleaned

    @field_validator("official_code", "district", "address")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AuthorityUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    authority_type: AuthorityType | None = None
    parent_authority_id: UUID | None = None
    official_code: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, min_length=2, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    contact_email: EmailStr | None = None
    is_active: bool | None = None

    @field_validator("official_code", "district", "address")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AuthorityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    authority_type: AuthorityType
    parent_authority_id: UUID | None = None
    official_code: str | None = None
    state: str
    district: str | None = None
    address: str | None = None
    contact_email: EmailStr | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Jurisdictions (PostGIS MULTIPOLYGON)
# ---------------------------------------------------------------------------


class JurisdictionCreateRequest(BaseModel):
    authority_id: UUID
    name: str = Field(..., min_length=2, max_length=200)
    geojson: dict[str, Any] = Field(
        ...,
        description="GeoJSON Polygon or MultiPolygon geometry object in EPSG:4326.",
    )
    routing_priority: int = Field(
        default=0,
        ge=-1000,
        le=1000,
        description="Higher value wins when active jurisdiction polygons overlap.",
    )
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Jurisdiction name must contain at least 2 characters.")
        return cleaned


class JurisdictionResponse(BaseModel):
    id: UUID
    authority_id: UUID
    name: str
    routing_priority: int
    is_active: bool
    geojson: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Government Departments
# ---------------------------------------------------------------------------


class DepartmentCreateRequest(BaseModel):
    authority_id: UUID
    name: str = Field(..., min_length=2, max_length=150)
    department_code: str = Field(..., min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool = True

    @field_validator("name", "department_code")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("department_code")
    @classmethod
    def uppercase_code(cls, value: str) -> str:
        return value.strip().upper()


class DepartmentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    department_code: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None

    @field_validator("department_code")
    @classmethod
    def uppercase_optional_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    authority_id: UUID
    name: str
    department_code: str
    description: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Category-to-Department Mappings
# ---------------------------------------------------------------------------


class CategoryDepartmentMappingCreateRequest(BaseModel):
    authority_id: UUID
    category_id: int = Field(..., ge=1, le=32767)
    department_id: UUID
    is_active: bool = True


class CategoryDepartmentMappingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    authority_id: UUID
    category_id: int
    department_id: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Government Official Accounts & Memberships
# ---------------------------------------------------------------------------


class OfficialAccountCreateRequest(BaseModel):
    """Admin-only creation of a government portal user account."""

    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    phone_number: str | None = Field(default=None, max_length=20)
    role: UserRole = UserRole.GOVERNMENT_OFFICIAL
    employee_id: str | None = Field(default=None, max_length=64)
    official_verified: bool = True
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("employee_id", "phone_number")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one digit.")
        return value


class OfficialMembershipCreateRequest(BaseModel):
    user_id: UUID
    authority_id: UUID
    department_id: UUID | None = None
    designation: str = Field(..., min_length=2, max_length=120)
    is_verified: bool = False
    is_active: bool = True

    @field_validator("designation")
    @classmethod
    def strip_designation(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Designation must contain at least 2 characters.")
        return cleaned


class OfficialMembershipUpdateRequest(BaseModel):
    department_id: UUID | None = None
    designation: str | None = Field(default=None, min_length=2, max_length=120)
    is_verified: bool | None = None
    is_active: bool | None = None


class OfficialMembershipResponse(BaseModel):
    """Official membership visible only to authorized admins/authorities."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    authority_id: UUID
    department_id: UUID | None = None
    designation: str
    is_verified: bool
    is_active: bool
    user_full_name: str | None = None
    user_email: str | None = None
    user_role: UserRole | None = None
    official_verified: bool | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Issue Assignments & Reassignment
# ---------------------------------------------------------------------------


class IssueAssignmentCreateRequest(BaseModel):
    issue_id: UUID
    authority_id: UUID
    department_id: UUID | None = None
    assigned_to_user_id: UUID | None = None
    assignment_status: AssignmentStatus | None = None
    remarks: str | None = Field(default=None, max_length=1000)
    is_internal: bool = False


class IssueAssignmentUpdateRequest(BaseModel):
    department_id: UUID | None = None
    assigned_to_user_id: UUID | None = None
    assignment_status: AssignmentStatus | None = None
    remarks: str | None = Field(default=None, max_length=1000)
    is_internal: bool = False


class IssueReassignRequest(BaseModel):
    authority_id: UUID
    department_id: UUID | None = None
    assigned_to_user_id: UUID | None = None
    remarks: str | None = Field(default=None, max_length=1000)
    is_internal: bool = False


class IssueAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    issue_id: UUID
    authority_id: UUID
    department_id: UUID | None = None
    assigned_to_user_id: UUID | None = None
    assigned_by_user_id: UUID | None = None
    assignment_status: AssignmentStatus
    is_current: bool
    is_internal: bool
    remarks: str | None = None
    assigned_at: datetime
    completed_at: datetime | None = None
