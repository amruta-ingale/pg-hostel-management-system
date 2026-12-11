"""Pydantic v2 request and response schemas."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

UserRole = Literal["admin", "tenant"]
AllocationStatus = Literal["active", "vacated"]
RecordType = Literal["rent", "complaint"]
RecordStatus = Literal["pending", "paid", "open", "in_progress", "resolved"]


# --- Users & Auth ---

class UserCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Rooms ---

class RoomCreate(BaseModel):
    room_number: str = Field(..., min_length=1, max_length=20)
    capacity: int = Field(..., gt=0)
    monthly_rent: float = Field(..., ge=0)


class RoomUpdate(BaseModel):
    room_number: str | None = Field(default=None, min_length=1, max_length=20)
    capacity: int | None = Field(default=None, gt=0)
    monthly_rent: float | None = Field(default=None, ge=0)


class RoomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    room_number: str
    capacity: int
    occupied_count: int
    monthly_rent: float


# --- Allocations ---

class AllocationCreate(BaseModel):
    user_id: int = Field(..., gt=0)
    room_id: int = Field(..., gt=0)
    join_date: date | None = None


class AllocationStatusUpdate(BaseModel):
    status: AllocationStatus


class AllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    room_id: int
    join_date: date
    status: AllocationStatus


# --- Payments & Complaints ---

class PaymentComplaintCreate(BaseModel):
    user_id: int | None = Field(default=None, gt=0)
    type: RecordType
    amount: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_amount_for_type(self) -> "PaymentComplaintCreate":
        if self.type == "rent" and (self.amount is None or self.amount <= 0):
            raise ValueError("Rent records require an amount greater than 0.")
        return self


class PaymentComplaintStatusUpdate(BaseModel):
    status: RecordStatus


class PaymentComplaintResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    type: RecordType
    amount: float | None
    status: RecordStatus
    created_at: datetime
