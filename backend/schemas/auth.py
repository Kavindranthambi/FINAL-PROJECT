from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field

# --- Auth Schemas ---
class LoginRequest(BaseModel):
    email: EmailStr = Field(..., example="investigator@thirdeye.gov")
    password: str = Field(..., min_length=6, example="Investigator#2026")

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int # seconds
    user: "UserResponse"

class RefreshTokenRequest(BaseModel):
    refresh_token: str

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ForgotPasswordResponse(BaseModel):
    message: str
    reset_token: Optional[str] = None # Returned for development / testing convenience

class ResetPasswordRequest(BaseModel):
    reset_token: str
    new_password: str = Field(..., min_length=6)

# --- Role & Permission Schemas ---
class RoleResponse(BaseModel):
    id: int
    role_name: str
    description: Optional[str] = None

    class Config:
        from_attributes = True

# --- User Schemas ---
class UserBase(BaseModel):
    username: str
    email: EmailStr
    is_active: bool = True

class UserCreate(UserBase):
    password: str
    role_id: int

class UserResponse(UserBase):
    id: int
    role: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ProfileUpdateRequest(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    current_password: Optional[str] = None
    new_password: Optional[str] = None

# --- Activity Log Schemas ---
class ActivityLogResponse(BaseModel):
    id: int
    user_id: int
    username: Optional[str] = None
    action: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    details: Optional[str] = None
    timestamp: datetime

    class Config:
        from_attributes = True

# --- Dashboard Schemas ---
class DashboardStatsCard(BaseModel):
    key: str
    title: str
    value: int
    unit: Optional[str] = ""
    trend: str # e.g. "+12% this week"
    trend_type: str # 'up' | 'down' | 'neutral'
    description: str
    icon: str

class RecentActivityItem(BaseModel):
    id: int
    user: str
    role: str
    action: str
    module: str
    timestamp: str
    status: str # 'success' | 'warning' | 'info' | 'danger'

class DashboardStatsResponse(BaseModel):
    cards: List[DashboardStatsCard]
    chart_data: dict
    recent_activities: List[RecentActivityItem]
