"""Pydantic schemas for auth, profile, address and eval-token endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

DietLiteral = Literal["veg", "jain", "eggetarian", "nonveg"]


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    diet: DietLiteral = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=0)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    token: str
    user_id: str
    email: str


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


class ProfileResponse(BaseModel):
    user_id: str
    email: str
    diet: DietLiteral
    allergens: list[str]
    city: str
    budget: int
    preferred_cuisines: list[str]
    spice_preference: int


class ProfileUpdateRequest(BaseModel):
    diet: DietLiteral | None = None
    allergens: list[str] | None = None
    city: str | None = None
    budget: int | None = Field(default=None, ge=0)
    preferred_cuisines: list[str] | None = None
    spice_preference: int | None = Field(default=None, ge=0, le=5)


# ---------------------------------------------------------------------------
# Address
# ---------------------------------------------------------------------------


class AddressCreate(BaseModel):
    label: str = "Home"
    line1: str = Field(min_length=1, max_length=200)
    line2: str | None = None
    city: str = Field(min_length=1, max_length=50)
    lat: float | None = None
    lng: float | None = None
    is_default: bool = False


class AddressUpdate(BaseModel):
    label: str | None = None
    line1: str | None = None
    line2: str | None = None
    city: str | None = None
    lat: float | None = None
    lng: float | None = None
    is_default: bool | None = None


class AddressResponse(BaseModel):
    id: str
    label: str
    line1: str
    line2: str | None
    city: str
    lat: float | None
    lng: float | None
    is_default: bool


# ---------------------------------------------------------------------------
# Eval token
# ---------------------------------------------------------------------------


class EvalTokenRequest(BaseModel):
    diet: DietLiteral
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=50)
    budget: int = Field(ge=0, le=1_000_000)


class EvalTokenResponse(BaseModel):
    token: str