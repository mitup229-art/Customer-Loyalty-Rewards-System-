from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, EmailStr, ConfigDict


# --- User Schemas ---
class UserBase(BaseModel):
    email: EmailStr
    name: str = ""
    role: str = "customer"


class UserOut(UserBase):
    id: int
    google_sub: str
    is_blocked: bool
    points_balance: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Code & Batch Schemas ---
class BatchCreate(BaseModel):
    product_name: str = Field(..., min_length=2, max_length=255, description="Name of the factory product")
    points_value: int = Field(..., gt=0, le=100000, description="Points awarded per box")
    quantity: int = Field(..., gt=0, le=50000, description="Number of unique codes to generate")


class BatchOut(BaseModel):
    id: int
    batch_number: str
    product_name: str
    points_value: int
    total_codes: int
    redeemed_count: int
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CodeRedeemRequest(BaseModel):
    code: str = Field(..., min_length=8, max_length=32, description="The alphanumeric code entered by the customer")


class CodeRedeemResponse(BaseModel):
    success: bool
    message: str
    points_awarded: int = 0
    new_balance: int = 0
    product_name: Optional[str] = None
    batch_number: Optional[str] = None


# --- Reward & Claim Schemas ---
class RewardCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    description: str = ""
    reward_type: str = Field("digital", pattern="^(digital|physical)$")
    cost_points: int = Field(..., gt=0)
    stock: int = Field(..., ge=0)


class RewardOut(BaseModel):
    id: int
    title: str
    description: str
    reward_type: str
    cost_points: int
    stock: int
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RewardClaimRequest(BaseModel):
    reward_id: int
    shipping_address: Optional[str] = Field(None, max_length=500, description="Required for physical rewards")


class RewardClaimOut(BaseModel):
    id: int
    reward_id: int
    reward_title: str
    reward_type: str
    points_spent: int
    status: str
    shipping_address: Optional[str] = None
    digital_code: Optional[str] = None
    tracking_number: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Admin & Fraud Schemas ---
class FraudAlertOut(BaseModel):
    ip_address: str
    failed_count: int
    last_attempt_at: datetime
    is_currently_locked: bool


class AdminMetricsOut(BaseModel):
    total_customers: int
    total_batches: int
    total_codes_generated: int
    total_codes_redeemed: int
    redemption_rate_percent: float
    total_points_awarded: int
    total_points_redeemed: int
    total_reward_claims: int
    pending_physical_claims: int
