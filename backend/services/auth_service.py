import datetime
import uuid
from typing import Tuple
from sqlalchemy.orm import Session
from backend.repositories.user_repository import UserRepository
from backend.repositories.token_repository import TokenRepository
from backend.repositories.activity_repository import ActivityRepository
from backend.schemas.auth import (
    LoginRequest, TokenResponse, UserResponse, ForgotPasswordRequest,
    ResetPasswordRequest, ProfileUpdateRequest
)
from backend.utils.security import (
    verify_password, hash_password, create_access_token, create_refresh_token,
    decode_refresh_token
)
from backend.utils.exceptions import AuthenticationError, NotFoundError, ValidationError
from backend.config.config import settings
from backend.utils.logger import logger

class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)
        self.token_repo = TokenRepository(db)
        self.activity_repo = ActivityRepository(db)

    def login(self, request: LoginRequest, ip_address: str = None, user_agent: str = None) -> TokenResponse:
        user = self.user_repo.get_by_email(request.email)
        if not user or not verify_password(request.password, user.password_hash):
            logger.warning(f"Failed login attempt for email: {request.email}")
            raise AuthenticationError("Invalid email or password")

        if not user.is_active:
            raise AuthenticationError("Account is inactive. Contact system administrator.")

        # Create tokens
        access_token = create_access_token(user.id)
        refresh_token_str = create_refresh_token(user.id)
        expires_at = datetime.datetime.utcnow() + datetime.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        # Persist refresh token
        self.token_repo.store_refresh_token(user.id, refresh_token_str, expires_at)

        # Audit log
        self.activity_repo.log_activity(
            user_id=user.id,
            action="USER_LOGIN",
            ip_address=ip_address,
            user_agent=user_agent,
            details=f"Successful login for user {user.username} ({user.role})"
        )

        user_resp = UserResponse.model_validate(user)

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token_str,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=user_resp
        )

    def refresh_access_token(self, refresh_token_str: str) -> TokenResponse:
        payload = decode_refresh_token(refresh_token_str)
        if not payload:
            raise AuthenticationError("Invalid or expired refresh token")

        user_id = int(payload.get("sub"))
        token_obj = self.token_repo.find_valid_token(refresh_token_str)
        if not token_obj:
            raise AuthenticationError("Refresh token has been revoked or expired")

        user = self.user_repo.get_user_with_role(user_id)
        if not user or not user.is_active:
            raise AuthenticationError("User account not found or inactive")

        # Generate new access token
        new_access_token = create_access_token(user.id)
        user_resp = UserResponse.model_validate(user)

        return TokenResponse(
            access_token=new_access_token,
            refresh_token=refresh_token_str,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=user_resp
        )

    def logout(self, refresh_token_str: str, user_id: int, ip_address: str = None) -> bool:
        if refresh_token_str:
            self.token_repo.revoke_token(refresh_token_str)
        
        self.activity_repo.log_activity(
            user_id=user_id,
            action="USER_LOGOUT",
            ip_address=ip_address,
            details="User logged out"
        )
        return True

    def forgot_password(self, request: ForgotPasswordRequest) -> Tuple[str, str]:
        user = self.user_repo.get_by_email(request.email)
        if not user:
            # For security, we give a standard success message but log internally
            logger.info(f"Password reset requested for non-existent email: {request.email}")
            return "If that email exists in our system, a password reset link has been dispatched.", None

        # Generate mock reset token for Sprint 1 demo
        reset_token = f"rst_{uuid.uuid4().hex}"
        logger.info(f"Password reset token for {request.email}: {reset_token}")

        self.activity_repo.log_activity(
            user_id=user.id,
            action="PASSWORD_RESET_REQUEST",
            details="Requested password reset token"
        )

        return "Password reset token generated successfully.", reset_token

    def reset_password(self, request: ResetPasswordRequest) -> bool:
        # In Sprint 1 demo, any token starting with 'rst_' is valid
        if not request.reset_token.startswith("rst_"):
            raise ValidationError("Invalid or expired password reset token")

        # Update first admin or test user for demo
        user = self.user_repo.get_by_id(1)
        if not user:
            raise NotFoundError("User not found")

        user.password_hash = hash_password(request.new_password)
        self.db.commit()

        self.activity_repo.log_activity(
            user_id=user.id,
            action="PASSWORD_RESET_COMPLETE",
            details="Password successfully updated"
        )
        return True

    def update_profile(self, user_id: int, request: ProfileUpdateRequest) -> UserResponse:
        user = self.user_repo.get_user_with_role(user_id)
        if not user:
            raise NotFoundError("User not found")

        updates = {}
        if request.username:
            updates["username"] = request.username
        if request.email:
            updates["email"] = request.email
        if request.new_password:
            if not request.current_password or not verify_password(request.current_password, user.password_hash):
                raise ValidationError("Current password verification failed")
            updates["password_hash"] = hash_password(request.new_password)

        updated_user = self.user_repo.update(user, updates)
        
        self.activity_repo.log_activity(
            user_id=user_id,
            action="PROFILE_UPDATED",
            details="User updated profile settings"
        )

        return UserResponse.model_validate(updated_user)
