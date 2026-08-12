from typing import List, Dict, Any
from sqlalchemy.orm import Session
from backend.repositories.activity_repository import ActivityRepository
from backend.schemas.auth import (
    DashboardStatsResponse, DashboardStatsCard, RecentActivityItem
)

class DashboardService:
    def __init__(self, db: Session):
        self.db = db
        self.activity_repo = ActivityRepository(db)

    def get_dashboard_stats(self) -> DashboardStatsResponse:
        # 9 Enterprise Dashboard Cards
        cards = [
            DashboardStatsCard(
                key="total_criminals",
                title="Total Criminals",
                value=4820,
                trend="+8% this month",
                trend_type="up",
                description="Biometric entries in National Database",
                icon="Users"
            ),
            DashboardStatsCard(
                key="total_cases",
                title="Total Cases",
                value=1240,
                trend="+3 new today",
                trend_type="up",
                description="Active & Archived Investigation Cases",
                icon="Briefcase"
            ),
            DashboardStatsCard(
                key="todays_alerts",
                title="Today's Alerts",
                value=14,
                trend="-18% vs yesterday",
                trend_type="down",
                description="Biometric & Facial Match Triggers",
                icon="BellRing"
            ),
            DashboardStatsCard(
                key="historical_cctv",
                title="Historical CCTV Videos",
                value=3560,
                trend="12.4 TB ingested",
                trend_type="neutral",
                description="Indexed Forensic Video Footage",
                icon="Film"
            ),
            DashboardStatsCard(
                key="live_cameras",
                title="Live Cameras",
                value=42,
                trend="98.2% Uptime",
                trend_type="up",
                description="Active CCTV Streams Connected",
                icon="Camera"
            ),
            DashboardStatsCard(
                key="pending_reports",
                title="Pending Reports",
                value=7,
                trend="2 high priority",
                trend_type="warning",
                description="Reports awaiting supervisor sign-off",
                icon="FileText"
            ),
            DashboardStatsCard(
                key="recent_investigations",
                title="Recent Investigations",
                value=89,
                trend="+12 opened",
                trend_type="up",
                description="Active Cases under current unit",
                icon="Search"
            ),
            DashboardStatsCard(
                key="recent_matches",
                title="Recent Matches",
                value=28,
                trend="94.5% Avg Confidence",
                trend_type="up",
                description="Facial & Pattern Match Hits",
                icon="Target"
            ),
            DashboardStatsCard(
                key="recent_activities",
                title="Recent Activities",
                value=156,
                trend="Live Audit Log",
                trend_type="neutral",
                description="Operator & System Action Stream",
                icon="Activity"
            ),
        ]

        # Chart datasets for dynamic visualization
        chart_data = {
            "weekly_alerts": [
                {"day": "Mon", "alerts": 12, "matches": 5, "cctv_scans": 450},
                {"day": "Tue", "alerts": 19, "matches": 8, "cctv_scans": 520},
                {"day": "Wed", "alerts": 14, "matches": 6, "cctv_scans": 490},
                {"day": "Thu", "alerts": 22, "matches": 11, "cctv_scans": 610},
                {"day": "Fri", "alerts": 16, "matches": 7, "cctv_scans": 580},
                {"day": "Sat", "alerts": 9, "matches": 3, "cctv_scans": 380},
                {"day": "Sun", "alerts": 14, "matches": 6, "cctv_scans": 410},
            ],
            "case_distribution": [
                {"name": "Armed Robbery", "value": 35, "color": "#ef4444"},
                {"name": "Cybercrime", "value": 25, "color": "#3b82f6"},
                {"name": "Homicide", "value": 15, "color": "#a855f7"},
                {"name": "Narcotics", "value": 15, "color": "#10b981"},
                {"name": "Other", "value": 10, "color": "#6b7280"},
            ]
        }

        # Retrieve actual database activity logs combined with formatted items
        raw_logs = self.activity_repo.get_recent_activities(limit=10)
        recent_activities = []

        if raw_logs:
            for log in raw_logs:
                username = log.user_rel.username if log.user_rel else "System"
                role = log.user_rel.role if log.user_rel else "System"
                recent_activities.append(
                    RecentActivityItem(
                        id=log.id,
                        user=username,
                        role=role,
                        action=log.action,
                        module="Authentication" if "LOGIN" in log.action or "LOGOUT" in log.action else "Security Log",
                        timestamp=log.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                        status="success" if "LOGIN" in log.action else "info"
                    )
                )
        else:
            # Fallback mock timeline for empty db initialization
            recent_activities = [
                RecentActivityItem(
                    id=101, user="Inspector Alex Vance", role="Investigator",
                    action="MATCH_CONFIRMED", module="Live Camera #04",
                    timestamp="2026-08-07 13:45:12", status="danger"
                ),
                RecentActivityItem(
                    id=102, user="Supervisor Sarah Connor", role="Admin",
                    action="REPORT_APPROVED", module="Case #882-B",
                    timestamp="2026-08-07 13:20:05", status="success"
                ),
                RecentActivityItem(
                    id=103, user="Agent Marcus Brody", role="Investigator",
                    action="VIDEO_INGESTED", module="Historical CCTV",
                    timestamp="2026-08-07 12:50:33", status="info"
                ),
                RecentActivityItem(
                    id=104, user="System Daemon", role="Super Admin",
                    action="CAMERA_STREAM_ONLINE", module="Live Camera #12",
                    timestamp="2026-08-07 12:00:00", status="success"
                ),
            ]

        return DashboardStatsResponse(
            cards=cards,
            chart_data=chart_data,
            recent_activities=recent_activities
        )
