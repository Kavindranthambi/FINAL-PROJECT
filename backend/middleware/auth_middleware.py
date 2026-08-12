from typing import List, Callable
from fastapi import Depends, Header
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.repositories.user_repository import UserRepository
from backend.utils.security import decode_access_token
from backend.utils.exceptions import AuthenticationError, AuthorizationError
from backend.models.user import User

def get_current_user(
    authorization: str = Header(..., description="Bearer JWT access token"),
    db: Session = Depends(get_db)
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("Missing or invalid Authorization header scheme")

    token = authorization.split(" ")[1]
    payload = decode_access_token(token)
    if not payload:
        raise AuthenticationError("Invalid or expired access token")

    user_id = int(payload.get("sub"))
    user_repo = UserRepository(db)
    user = user_repo.get_user_with_role(user_id)

    if not user:
        raise AuthenticationError("User not found")
    if not user.is_active:
        raise AuthenticationError("User account is inactive")

    return user


class RoleChecker:
    def __init__(self, allowed_roles: List[str]):
        self.allowed_roles = allowed_roles

    def __call__(self, current_user: User = Depends(get_current_user)) -> User:
        user_role = current_user.role
        if user_role not in self.allowed_roles:
            raise AuthorizationError(
                f"Role '{user_role}' is not authorized to access this resource. Required roles: {self.allowed_roles}"
            )
        return current_user

require_super_admin = RoleChecker(["Super Admin"])
require_admin = RoleChecker(["Super Admin", "Admin"])
require_investigator = RoleChecker(["Super Admin", "Admin", "Investigator"])
