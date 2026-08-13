"""
Temporal matching.

A single tracked person is observed over multiple frames. Each embedding
observation produces candidate scores; the aggregator combines them into
a stable per-track score and requires a configurable number of consistent
observations before a potential match is reported. Every observation is
retained for auditability.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from backend.config.config import settings


@dataclass
class TrackObservation:
    """One embedded face observation of a live track."""
    face_id: int
    timestamp: float
    similarity_score: float
    matched_person_id: Optional[int]
    matched_source: str
    matched_name: Optional[str]
    confidence_band: str


@dataclass
class CandidateIdentity:
    """Aggregated identity candidate for a track."""
    matched_person_id: Optional[int]
    matched_source: str
    matched_name: Optional[str]
    scores: List[float] = field(default_factory=list)
    observations: List[TrackObservation] = field(default_factory=list)
    last_seen: float = 0.0

    @property
    def stable_score(self) -> float:
        """Robust combination: mean of the top half of the observations."""
        if not self.scores:
            return 0.0
        ranked = sorted(self.scores, reverse=True)
        top = ranked[: max(1, (len(ranked) + 1) // 2)]
        return float(sum(top) / len(top))

    @property
    def peak_score(self) -> float:
        return max(self.scores) if self.scores else 0.0

    @property
    def count(self) -> int:
        return len(self.observations)


class TemporalAggregator:
    """Per-track observation store with stability rules."""

    def __init__(self, min_observations: int = None):
        self.min_observations = (
            min_observations if min_observations is not None
            else settings.LIVE_MIN_OBSERVATIONS
        )
        self._identities: Dict[int, CandidateIdentity] = {}

    # ------------------------------------------------------------------
    def observe(self, track_id: int, observation: TrackObservation) -> None:
        identity = self._identities.setdefault(
            track_id,
            CandidateIdentity(
                matched_person_id=observation.matched_person_id,
                matched_source=observation.matched_source,
                matched_name=observation.matched_name,
            ),
        )
        identity.scores.append(observation.similarity_score)
        identity.observations.append(observation)
        identity.last_seen = max(identity.last_seen, observation.timestamp)
        if identity.matched_person_id is None:
            identity.matched_person_id = observation.matched_person_id
        if not identity.matched_name:
            identity.matched_name = observation.matched_name

    def drop(self, track_id: int) -> None:
        self._identities.pop(track_id, None)

    def reset(self) -> None:
        self._identities.clear()

    # ------------------------------------------------------------------
    def stable_candidate(self, track_id: int) -> Optional[CandidateIdentity]:
        """Return the candidate identity once observations satisfy the rule."""
        identity = self._identities.get(track_id)
        if identity is None or identity.count < self.min_observations:
            return None
        if identity.matched_person_id is None and identity.matched_source != "historical":
            return None
        return identity

    def all_candidates(self) -> Dict[int, CandidateIdentity]:
        return dict(self._identities)