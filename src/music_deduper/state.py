from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .models import ReviewStageReport, utc_now_iso


@dataclass(slots=True)
class StagedTrackRecord:
    persistent_id: str
    staged_at: str
    playlist_name: str
    source_cleanup_plan: str | None
    group_id: str
    track_name: str | None = None
    track_artist: str | None = None
    track_album: str | None = None
    track_location: str | None = None
    master_persistent_id: str | None = None
    status: str = "applied"

    @classmethod
    def from_mapping(cls, data: dict) -> "StagedTrackRecord":
        return cls(
            persistent_id=str(data.get("persistent_id") or ""),
            staged_at=str(data.get("staged_at") or ""),
            playlist_name=str(data.get("playlist_name") or ""),
            source_cleanup_plan=data.get("source_cleanup_plan"),
            group_id=str(data.get("group_id") or ""),
            track_name=data.get("track_name"),
            track_artist=data.get("track_artist"),
            track_album=data.get("track_album"),
            track_location=data.get("track_location"),
            master_persistent_id=data.get("master_persistent_id"),
            status=str(data.get("status") or "applied"),
        )


@dataclass(slots=True)
class DupeHuntState:
    generated_at: str
    updated_at: str
    staged_for_review: list[StagedTrackRecord] = field(default_factory=list)

    @classmethod
    def empty(cls) -> "DupeHuntState":
        now = utc_now_iso()
        return cls(generated_at=now, updated_at=now)

    @classmethod
    def from_mapping(cls, data: dict) -> "DupeHuntState":
        now = utc_now_iso()
        return cls(
            generated_at=str(data.get("generated_at") or now),
            updated_at=str(data.get("updated_at") or now),
            staged_for_review=[
                StagedTrackRecord.from_mapping(item)
                for item in data.get("staged_for_review", [])
                if item.get("persistent_id")
            ],
        )

    @property
    def staged_persistent_ids(self) -> set[str]:
        return {record.persistent_id for record in self.staged_for_review if record.persistent_id}


def load_state(path: Path) -> DupeHuntState:
    if not path.exists():
        return DupeHuntState.empty()
    return DupeHuntState.from_mapping(json.loads(path.read_text(encoding="utf-8")))


def write_state(state: DupeHuntState, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(state), indent=2, ensure_ascii=False), encoding="utf-8")


def record_review_stage_report(state: DupeHuntState, report: ReviewStageReport) -> int:
    existing = state.staged_persistent_ids
    added = 0
    for action in report.actions:
        if action.status not in {"applied", "already_present"}:
            continue
        if not action.copy_track_persistent_id or action.copy_track_persistent_id in existing:
            continue
        state.staged_for_review.append(
            StagedTrackRecord(
                persistent_id=action.copy_track_persistent_id,
                staged_at=report.generated_at,
                playlist_name=action.playlist_name,
                source_cleanup_plan=report.source_cleanup_plan,
                group_id=action.group_id,
                track_name=action.copy_track_name,
                track_artist=action.copy_track_artist,
                track_album=action.copy_track_album,
                track_location=action.copy_track_location,
                master_persistent_id=action.master_track_persistent_id,
                status=action.status,
            )
        )
        existing.add(action.copy_track_persistent_id)
        added += 1
    if added:
        state.updated_at = utc_now_iso()
    return added
