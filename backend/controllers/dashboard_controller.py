from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.services.dashboard_service import DashboardService
from backend.repositories.activity_repository import ActivityRepository
from backend.middleware.auth_middleware import require_investigator
from backend.models.user import User
from backend.schemas.auth import DashboardStatsResponse, ActivityLogResponse

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

@router.get("", response_model=DashboardStatsResponse, summary="Get Investigator Dashboard Statistics")
def get_dashboard_metrics(
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    dashboard_service = DashboardService(db)
    return dashboard_service.get_dashboard_stats()

@router.get("/activity", response_model=List[ActivityLogResponse], summary="Get Recent Security Activity Logs")
def get_activity_logs(
    limit: int = 20,
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    activity_repo = ActivityRepository(db)
    logs = activity_repo.get_recent_activities(limit=limit)
    
    formatted_logs = []
    for log in logs:
        log_dict = {
            "id": log.id,
            "user_id": log.user_id,
            "username": log.user_rel.username if log.user_rel else "System",
            "action": log.action,
            "ip_address": log.ip_address,
            "user_agent": log.user_agent,
            "details": log.details,
            "timestamp": log.timestamp
        }
        formatted_logs.append(ActivityLogResponse.model_validate(log_dict))
    
    return formatted_logs
