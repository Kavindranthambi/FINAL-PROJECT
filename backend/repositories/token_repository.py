import datetime
from typing import Optional
from sqlalchemy.orm import Session
from backend.models.user import RefreshToken
from backend.repositories.base import BaseRepository

class TokenRepository(BaseRepository[RefreshToken]):
    def __init__(self, db: Session):
        super().__init__(RefreshToken, db)

    def store_refresh_token(self, user_id: int, token: str, expires_at: datetime.datetime) -> RefreshToken:
        return self.create({
            "user_id": user_id,
            "token": token,
            "expires_at": expires_at,
            "revoked": False
        })

    def find_valid_token(self, token: str) -> Optional[RefreshToken]:
        return (
            self.db.query(RefreshToken)
            .filter(
                RefreshToken.token == token,
                RefreshToken.revoked == False,
                RefreshToken.expires_at > datetime.datetime.utcnow()
            )
            .first()
        )

    def revoke_token(self, token: str) -> bool:
        token_obj = self.db.query(RefreshToken).filter(RefreshToken.token == token).first()
        if token_obj:
            token_obj.revoked = True
            self.db.commit()
            return True
        return False

    def revoke_all_for_user(self, user_id: int) -> int:
        count = (
            self.db.query(RefreshToken)
            .filter(RefreshToken.user_id == user_id, RefreshToken.revoked == False)
            .update({"revoked": True})
        )
        self.db.commit()
        return count
