"""Pydantic request/response models for the API."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    currency: Optional[str] = None
    timezone: Optional[str] = None


class ConsentUpdate(BaseModel):
    category: str
    granted: bool
    purpose: str = ""


class InstrumentSubmit(BaseModel):
    answers: dict[str, int]


class WatchlistCreate(BaseModel):
    kind: str = Field(..., description="topic|competitor|employer|holding|launch_category|role")
    label: str
    config: dict[str, Any] = Field(default_factory=dict)
    weight: float = 1.0


class TaskCreate(BaseModel):
    title: str
    notes: Optional[str] = None
    priority: int = 3
    due_date: Optional[str] = None
    effort_min: Optional[int] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    due_date: Optional[str] = None
    effort_min: Optional[int] = None


class TransactionCreate(BaseModel):
    amount: float
    merchant: Optional[str] = None
    category: str = "uncategorised"
    occurred_on: Optional[str] = None
    currency: Optional[str] = None


class HoldingCreate(BaseModel):
    asset_type: str = "equity"
    label: str
    ticker: Optional[str] = None
    units: float = 0
    avg_price: float = 0
    currency: Optional[str] = None


class HealthLogCreate(BaseModel):
    food_item: str
    calories: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    portion: Optional[str] = None


class HealthLogUpdate(BaseModel):
    food_item: Optional[str] = None
    calories: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    portion: Optional[str] = None


class ApprovalResolve(BaseModel):
    status: str = Field(..., description="approved|rejected")


class FinanceCalcRequest(BaseModel):
    kind: str = Field(..., description="sip|swp|lumpsum|bond_current|bond_ytm|goal_sip")
    # generous superset of params; only the relevant ones are read per kind
    monthly: float = 0
    principal: float = 0
    corpus: float = 0
    withdrawal: float = 0
    annual_rate_pct: float = 10.0
    years: float = 10
    target: float = 0
    face_value: float = 1000
    coupon_rate_pct: float = 7.0
    price: float = 1000
    years_to_maturity: float = 5


class EraseRequest(BaseModel):
    category: str
