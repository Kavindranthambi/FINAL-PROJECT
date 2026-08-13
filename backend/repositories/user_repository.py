from typing import Optional, List
from sqlalchemy.orm import Session, joinedload
from backend.models.user import User, Role
from backend.repositories.base import BaseRepository

class UserRepository(BaseRepository[User]):
    def __init__(self, db: Session):
        super().__init__(User, db)

    def get_by_email(self, email: str) -> Optional[User]:
        return (
            self.db.query(User)
            .options(joinedload(User.role_rel))
            .filter(User.email.ilike(email))
            .first()
        )

    def get_by_username(self, username: str) -> Optional[User]:
        return (
            self.db.query(User)
            .options(joinedload(User.role_rel))
            .filter(User.username == username)
            .first()
        )

    def get_user_with_role(self, user_id: int) -> Optional[User]:
        return (
            self.db.query(User)
            .options(joinedload(User.role_rel))
            .filter(User.id == user_id)
            .first()
        )

    def get_role_by_name(self, role_name: str) -> Optional[Role]:
        return self.db.query(Role).filter(Role.role_name.ilike(role_name)).first()
