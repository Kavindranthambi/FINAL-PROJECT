from typing import List
from sqlalchemy.orm import Session, joinedload
from backend.models.user import ActivityLog
from backend.repositories.base import BaseRepository

class ActivityRepository(BaseRepository[ActivityLog]):
    def __init__(self, db: Session):
        super().__init__(ActivityLog, db)

    def log_activity(
        self, 
        user_id: int, 
        action: str, 
        ip_address: str = None, 
        user_agent: str = None, 
        details: str = None
    ) -> ActivityLog:
        return self.create({
            "user_id": user_id,
            "action": action,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "details": details
        })

    def get_recent_activities(self, limit: int = 20) -> List[ActivityLog]:
        return (
            self.db.query(ActivityLog)
            .options(joinedload(ActivityLog.user_rel))
            .order_by(ActivityLog.timestamp.desc())
            .limit(limit)
            .all()
        )
