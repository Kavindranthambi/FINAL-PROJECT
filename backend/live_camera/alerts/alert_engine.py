"""
Alert engine.

Creates a "Potential Match" alert only when the temporal aggregator has
enough consistent observations of the same identity. Alerts are candidate
findings for investigator review - the engine never labels anyone a
criminal. Alert statuses: NEW -> REVIEWING -> CONFIRMED | REJECTED.
"""
from __future__ import annotations

import datetime
from typing import Optional

from backend.live_camera.matching.temporal_aggregator import CandidateIdentity
from backend.models.live_camera import (
    ALERT_STATUS_CONFIRMED,
    ALERT_STATUS_NEW,
    ALERT_STATUS_REJECTED,
    ALERT_STATUS_REVIEWING,
    AlertRecord,
)
from backend.repositories.activity_repository import ActivityRepository
from backend.repositories.live_repository import AlertRepository
from backend.utils.exceptions import AlertNotFoundError
from backend.utils.logger import logger


class AlertEngine:
    """Persistence + review workflow for live potential matches."""

    def __init__(self, alert_repo: AlertRepository,
                 activity_repo: ActivityRepository):
        self.alert_repo = alert_repo
        self.activity_repo = activity_repo

    # ------------------------------------------------------------------
    def maybe_create_alert(
        self,
        camera_id: int,
        track_pk: int,
        identity: CandidateIdentity,
        snapshot_path: Optional[str],
        review_user_id: Optional[int] = None,
    ) -> Optional[AlertRecord]:
        """Create an alert if conditions hold and no active alert exists."""
        if identity.count < self.alert_repo.min_observations:
            return None
        if self._has_active_alert(camera_id, track_pk, identity):
            return None

        alert = self.alert_repo.create_alert(
            camera_id=camera_id,
            track_id=track_pk,
            matched_person_id=identity.matched_person_id,
            matched_source=identity.matched_source,
            matched_name=identity.matched_name,
            similarity_score=round(identity.stable_score, 4),
            confidence_band=self._band(identity),
            observation_count=identity.count,
            snapshot_path=snapshot_path,
            status=ALERT_STATUS_NEW,
        )
        logger.info(
            "live.alert | created | camera=%d track=%d person=%s score=%.4f "
            "observations=%d",
            camera_id, track_pk, identity.matched_person_id,
            identity.stable_score, identity.count,
        )
        try:
            if review_user_id is not None:
                self.activity_repo.log_activity(
                    user_id=review_user_id,
                    action="POTENTIAL_MATCH_GENERATED",
                    details=(
                        f"camera={camera_id} track={track_pk} "
                        f"person={identity.matched_person_id} "
                        f"score={identity.stable_score:.4f} alert={alert.id}"
                    ),
                )
        except Exception:
            pass
        return alert

    @staticmethod
    def _band(identity: CandidateIdentity) -> str:
        bands = {o.confidence_band for o in identity.observations}
        if "HIGH_CONFIDENCE" in bands:
            return "HIGH_CONFIDENCE"
        if "MEDIUM_CONFIDENCE" in bands:
            return "MEDIUM_CONFIDENCE"
        return "LOW_CONFIDENCE"

    def _has_active_alert(self, camera_id: int, track_pk: int,
                          identity: CandidateIdentity) -> bool:
        if identity.matched_person_id is not None:
            return self.alert_repo.has_active_alert(
                camera_id, track_pk, identity.matched_person_id
            )
        return self.alert_repo.has_active_alert_source(
            camera_id, track_pk, identity.matched_source
        )

    # ------------------------------------------------------------------
    def review(self, alert_id: int, decision: str, reviewer_id: int,
               note: Optional[str] = None) -> AlertRecord:
        if decision not in (ALERT_STATUS_CONFIRMED, ALERT_STATUS_REJECTED):
            raise ValueError(f"Invalid decision: {decision}")
        alert = self.alert_repo.get_by_id(alert_id)
        if alert is None:
            raise AlertNotFoundError(f"Alert {alert_id} not found")
        alert.status = decision
        alert.reviewed_by = reviewer_id
        alert.reviewed_at = datetime.datetime.utcnow()
        alert.review_note = note
        self.alert_repo.commit()
        logger.info(
            "live.alert | reviewed | alert=%d decision=%s reviewer=%d",
            alert_id, decision, reviewer_id,
        )
        try:
            self.activity_repo.log_activity(
                user_id=reviewer_id,
                action="ALERT_REVIEWED" if decision == ALERT_STATUS_CONFIRMED
                else "ALERT_REJECTED",
                details=f"alert={alert_id} decision={decision} note={note or ''}",
            )
        except Exception:
            pass
        return alert