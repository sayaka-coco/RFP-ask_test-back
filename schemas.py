from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime


# User Schemas
class UserBase(BaseModel):
    email: EmailStr
    role: int  # 0: Student, 1: Teacher, 2: Admin
    class_name: Optional[str] | None = None   #11/30追加
    full_name: Optional[str] | None = None#11/30追加


class UserCreate(UserBase):
    password: str


class UserResponse(UserBase):
    id: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


# Login Schemas
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse


# Google OAuth Schemas
class GoogleLoginRequest(BaseModel):
    credential: str  # Google ID token


class GoogleCallbackRequest(BaseModel):
    code: str


# Token Schemas
class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    user_id: Optional[str] = None
    email: Optional[str] = None
    role: Optional[int] = None


# Audit Log Schemas
class AuditLogCreate(BaseModel):
    user_id: str
    action: str
    ip_address: Optional[str] = None


class AuditLogResponse(BaseModel):
    id: int
    user_id: str
    action: str
    ip_address: Optional[str]
    timestamp: datetime

    class Config:
        from_attributes = True
