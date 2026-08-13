from fastapi import APIRouter, Depends, Request, status, Header
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.services.auth_service import AuthService
from backend.middleware.auth_middleware import get_current_user
from backend.models.user import User
from backend.schemas.auth import (
    LoginRequest, TokenResponse, RefreshTokenRequest, ForgotPasswordRequest,
    ForgotPasswordResponse, ResetPasswordRequest, UserResponse, ProfileUpdateRequest
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/login", response_model=TokenResponse, summary="User Login")
def login(request: LoginRequest, req: Request, db: Session = Depends(get_db)):
    auth_service = AuthService(db)
    client_ip = req.client.host if req.client else "unknown"
    user_agent = req.headers.get("user-agent", "unknown")
    return auth_service.login(request, ip_address=client_ip, user_agent=user_agent)

@router.post("/refresh", response_model=TokenResponse, summary="Refresh Access Token")
def refresh_token(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    auth_service = AuthService(db)
    return auth_service.refresh_access_token(request.refresh_token)

@router.post("/logout", summary="User Logout")
def logout(
    request: RefreshTokenRequest,
    req: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    auth_service = AuthService(db)
    client_ip = req.client.host if req.client else "unknown"
    auth_service.logout(request.refresh_token, current_user.id, ip_address=client_ip)
    return {"success": True, "message": "Successfully logged out"}

@router.post("/forgot-password", response_model=ForgotPasswordResponse, summary="Forgot Password Request")
def forgot_password(request: ForgotPasswordRequest, db: Session = Depends(get_db)):
    auth_service = AuthService(db)
    message, token = auth_service.forgot_password(request)
    return ForgotPasswordResponse(message=message, reset_token=token)

@router.post("/reset-password", summary="Reset Password with Token")
def reset_password(request: ResetPasswordRequest, db: Session = Depends(get_db)):
    auth_service = AuthService(db)
    auth_service.reset_password(request)
    return {"success": True, "message": "Password successfully reset. Please log in with your new credentials."}

@router.get("/me", response_model=UserResponse, summary="Get Current User Profile")
def get_profile(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)

@router.put("/profile", response_model=UserResponse, summary="Update User Profile")
def update_profile(
    request: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    auth_service = AuthService(db)
    return auth_service.update_profile(current_user.id, request)
