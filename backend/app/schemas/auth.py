"""Pydantic v2 request and response schemas for authentication and dual-portal users."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import UserRole


class RegisterRequest(BaseModel):
    """Citizen self-registration payload (role is always forced to citizen)."""

    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    phone_number: str | None = Field(default=None, max_length=20)

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("phone_number")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one digit.")
        return value


class LoginRequest(BaseModel):
    """Role-aware portal sign-in payload.

    `portal` is optional for backward compatibility with existing Phase 2 callers.
    When supplied (`"citizen"` or `"government"`), login rejects users whose role
    does not belong to the requested portal with a generic authentication error.
    """

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    portal: Literal["citizen", "government"] | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserResponse(BaseModel):
    """Publicly safe user profile response (never exposes hashed_password or employee_id)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: EmailStr
    phone_number: str | None = None
    role: UserRole
    is_active: bool
    is_verified: bool
    official_verified: bool = False
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    """Access token response paired with HttpOnly refresh cookie."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    portal: Literal["citizen", "government"]
    user: UserResponse
