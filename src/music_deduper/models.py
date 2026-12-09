from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class ScanWarning:
    scope: str
    message: str
    item_id: str | int | None = None
    field: str | None = None

    @classmethod
    def from_mapping(cls, data: dict[str, Any], scope: str = "music") -> "ScanWarning":
        return cls(
            scope=str(data.get("scope") or scope),
            message=str(data.get("message") or ""),
            item_id=data.get("item_id") or data.get("itemId"),
            field=data.get("field"),
        )


@dataclass(slots=True)
class PlaylistMembership:
    playlist_persistent_id: str
    playlist_id: int | None
    playlist_name: str
    playlist_class: str | None = None
    special_kind: str | None = None
    smart: bool | None = None

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "PlaylistMembership":
        return cls(
            playlist_persistent_id=str(data.get("playlist_persistent_id") or ""),
            playlist_id=data.get("playlist_id"),
            playlist_name=str(data.get("playlist_name") or ""),
            playlist_class=data.get("playlist_class"),
            special_kind=data.get("special_kind"),
            smart=data.get("smart"),
        )


@dataclass(slots=True)
class Track:
    persistent_id: str | None
    database_id: int | None
    object_id: int | None
    index: int | None
    track_class: str | None
    name: str | None
    artist: str | None
    album: str | None
    album_artist: str | None
    composer: str | None
    genre: str | None
    year: int | None
    track_number: int | None
    track_count: int | None
    disc_number: int | None
    disc_count: int | None
    duration: float | None
    time: str | None
    bit_rate: int | None
    sample_rate: int | None
    size: int | None
    media_kind: str | None
    kind: str | None
    cloud_status: str | None
    location: str | None
    date_added: str | None
    modification_date: str | None
    release_date: str | None
    played_count: int | None
    played_date: str | None
    skipped_count: int | None
    skipped_date: str | None
    rating: int | None
    rating_kind: str | None
    favorited: bool | None
    disliked: bool | None
    album_rating: int | None
    album_rating_kind: str | None
    album_favorited: bool | None
    album_disliked: bool | None
    comment: str | None
    compilation: bool | None
    bpm: int | None
    grouping: str | None
    work: str | None
    movement: str | None
    movement_number: int | None
    movement_count: int | None
    sort_name: str | None
    sort_artist: str | None
    sort_album: str | None
    sort_album_artist: str | None
    sort_composer: str | None
    purchaser_account: str | None
    purchaser_name: str | None
    downloader_account: str | None
    downloader_name: str | None
    location_error: str | None = None
    warnings: list[ScanWarning] = field(default_factory=list)
    playlists: list[PlaylistMembership] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "Track":
        warnings = [ScanWarning.from_mapping(item, scope="track") for item in data.get("warnings", [])]
        track = cls(
            persistent_id=data.get("persistent_id"),
            database_id=data.get("database_id"),
            object_id=data.get("object_id"),
            index=data.get("index"),
            track_class=data.get("track_class"),
            name=data.get("name"),
            artist=data.get("artist"),
            album=data.get("album"),
            album_artist=data.get("album_artist"),
            composer=data.get("composer"),
            genre=data.get("genre"),
            year=data.get("year"),
            track_number=data.get("track_number"),
            track_count=data.get("track_count"),
            disc_number=data.get("disc_number"),
            disc_count=data.get("disc_count"),
            duration=data.get("duration"),
            time=data.get("time"),
            bit_rate=data.get("bit_rate"),
            sample_rate=data.get("sample_rate"),
            size=data.get("size"),
            media_kind=data.get("media_kind"),
            kind=data.get("kind"),
            cloud_status=data.get("cloud_status"),
            location=data.get("location"),
            date_added=data.get("date_added"),
            modification_date=data.get("modification_date"),
            release_date=data.get("release_date"),
            played_count=data.get("played_count"),
            played_date=data.get("played_date"),
            skipped_count=data.get("skipped_count"),
            skipped_date=data.get("skipped_date"),
            rating=data.get("rating"),
            rating_kind=data.get("rating_kind"),
            favorited=data.get("favorited"),
            disliked=data.get("disliked"),
            album_rating=data.get("album_rating"),
            album_rating_kind=data.get("album_rating_kind"),
            album_favorited=data.get("album_favorited"),
            album_disliked=data.get("album_disliked"),
            comment=data.get("comment"),
            compilation=data.get("compilation"),
            bpm=data.get("bpm"),
            grouping=data.get("grouping"),
            work=data.get("work"),
            movement=data.get("movement"),
            movement_number=data.get("movement_number"),
            movement_count=data.get("movement_count"),
            sort_name=data.get("sort_name"),
            sort_artist=data.get("sort_artist"),
            sort_album=data.get("sort_album"),
            sort_album_artist=data.get("sort_album_artist"),
            sort_composer=data.get("sort_composer"),
            purchaser_account=data.get("purchaser_account"),
            purchaser_name=data.get("purchaser_name"),
            downloader_account=data.get("downloader_account"),
            downloader_name=data.get("downloader_name"),
            location_error=data.get("location_error"),
            warnings=warnings,
        )
        track.playlists = [PlaylistMembership.from_mapping(item) for item in data.get("playlists", [])]
        return track


@dataclass(slots=True)
class Playlist:
    persistent_id: str | None
    object_id: int | None
    index: int | None
    name: str | None
    playlist_class: str | None
    special_kind: str | None
    visible: bool | None
    smart: bool | None
    genius: bool | None
    shared: bool | None
    duration: int | None
    size: int | None
    time: str | None
    track_count: int | None
    track_persistent_ids: list[str] = field(default_factory=list)
    track_database_ids: list[int] = field(default_factory=list)
    warnings: list[ScanWarning] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "Playlist":
        warnings = [ScanWarning.from_mapping(item, scope="playlist") for item in data.get("warnings", [])]
        return cls(
            persistent_id=data.get("persistent_id"),
            object_id=data.get("object_id"),
            index=data.get("index"),
            name=data.get("name"),
            playlist_class=data.get("playlist_class"),
            special_kind=data.get("special_kind"),
            visible=data.get("visible"),
            smart=data.get("smart"),
            genius=data.get("genius"),
            shared=data.get("shared"),
            duration=data.get("duration"),
            size=data.get("size"),
            time=data.get("time"),
            track_count=int(data["track_count"]) if data.get("track_count") is not None else None,
            track_persistent_ids=[str(item) for item in data.get("track_persistent_ids", []) if item],
            track_database_ids=[int(item) for item in data.get("track_database_ids", []) if item is not None],
            warnings=warnings,
        )


@dataclass(slots=True)
class ScanReport:
    generated_at: str
    music_app_version: str | None
    track_count_reported: int
    local_track_count_reported: int | None
    playlist_count_reported: int
    include_non_local: bool
    artist_filter: str | None
    tracks: list[Track]
    playlists: list[Playlist]
    playlist_filter: str | None = None
    playlist_seed_persistent_ids: list[str] = field(default_factory=list)
    playlist_seed_database_ids: list[int] = field(default_factory=list)
    playlist_cache_source: str | None = None
    warnings: list[ScanWarning] = field(default_factory=list)

    @property
    def scanned_track_count(self) -> int:
        return len(self.tracks)

    @property
    def scanned_playlist_count(self) -> int:
        return len(self.playlists)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "ScanReport":
        return cls(
            generated_at=str(data.get("generated_at") or ""),
            music_app_version=data.get("music_app_version"),
            track_count_reported=int(data.get("track_count_reported") or 0),
            local_track_count_reported=(
                int(data["local_track_count_reported"]) if data.get("local_track_count_reported") is not None else None
            ),
            playlist_count_reported=int(data.get("playlist_count_reported") or 0),
            include_non_local=bool(data.get("include_non_local")),
            artist_filter=data.get("artist_filter"),
            playlist_filter=data.get("playlist_filter"),
            tracks=[Track.from_mapping(item) for item in data.get("tracks", [])],
            playlists=[Playlist.from_mapping(item) for item in data.get("playlists", [])],
            playlist_cache_source=data.get("playlist_cache_source"),
            playlist_seed_persistent_ids=[str(item) for item in data.get("playlist_seed_persistent_ids", []) if item],
            playlist_seed_database_ids=[
                int(item) for item in data.get("playlist_seed_database_ids", []) if item is not None
            ],
            warnings=[ScanWarning.from_mapping(item) for item in data.get("warnings", [])],
        )


@dataclass(slots=True)
class QualityAssessment:
    score: int
    format_family: str
    lossless: bool
    reasons: list[str] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "QualityAssessment":
        return cls(
            score=int(data.get("score") or 0),
            format_family=str(data.get("format_family") or "unknown"),
            lossless=bool(data.get("lossless")),
            reasons=[str(item) for item in data.get("reasons", [])],
        )


@dataclass(slots=True)
class DuplicateTrack:
    track: Track
    quality: QualityAssessment
    is_recommended_master: bool = False

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "DuplicateTrack":
        return cls(
            track=Track.from_mapping(data.get("track", {})),
            quality=QualityAssessment.from_mapping(data.get("quality", {})),
            is_recommended_master=bool(data.get("is_recommended_master")),
        )


@dataclass(slots=True)
class DuplicateGroup:
    group_id: str
    confidence: str
    reason: str
    key: dict[str, Any]
    tracks: list[DuplicateTrack]
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "DuplicateGroup":
        return cls(
            group_id=str(data.get("group_id") or ""),
            confidence=str(data.get("confidence") or ""),
            reason=str(data.get("reason") or ""),
            key=dict(data.get("key") or {}),
            tracks=[DuplicateTrack.from_mapping(item) for item in data.get("tracks", [])],
            warnings=[str(item) for item in data.get("warnings", [])],
        )


@dataclass(slots=True)
class DuplicateReport:
    generated_at: str
    source_scan: str | None
    scan_generated_at: str
    artist_filter: str | None
    include_non_local: bool
    allow_trailing_number_duplicates: bool
    allow_different_albums: bool
    master_preference: str
    groups: list[DuplicateGroup]
    playlist_filter: str | None = None
    loose_title_matching: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def duplicate_group_count(self) -> int:
        return len(self.groups)

    @property
    def duplicate_track_count(self) -> int:
        return sum(len(group.tracks) for group in self.groups)

    @property
    def extra_copy_count(self) -> int:
        return sum(max(0, len(group.tracks) - 1) for group in self.groups)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "DuplicateReport":
        return cls(
            generated_at=str(data.get("generated_at") or ""),
            source_scan=data.get("source_scan"),
            scan_generated_at=str(data.get("scan_generated_at") or ""),
            artist_filter=data.get("artist_filter"),
            playlist_filter=data.get("playlist_filter"),
            include_non_local=bool(data.get("include_non_local")),
            allow_trailing_number_duplicates=bool(data.get("allow_trailing_number_duplicates")),
            allow_different_albums=bool(data.get("allow_different_albums")),
            master_preference=str(data.get("master_preference") or "local"),
            groups=[DuplicateGroup.from_mapping(item) for item in data.get("groups", [])],
            loose_title_matching=bool(data.get("loose_title_matching")),
            warnings=[str(item) for item in data.get("warnings", [])],
        )


@dataclass(slots=True)
class PlaylistMigration:
    playlist_name: str
    playlist_id: int | None
    playlist_persistent_id: str
    from_track_persistent_id: str | None
    to_track_persistent_id: str | None

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "PlaylistMigration":
        return cls(
            playlist_name=str(data.get("playlist_name") or ""),
            playlist_id=data.get("playlist_id"),
            playlist_persistent_id=str(data.get("playlist_persistent_id") or ""),
            from_track_persistent_id=data.get("from_track_persistent_id"),
            to_track_persistent_id=data.get("to_track_persistent_id"),
        )


@dataclass(slots=True)
class MetadataPreservation:
    field: str
    master_value: Any
    copy_value: Any
    source_track_persistent_id: str | None
    reason: str

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "MetadataPreservation":
        return cls(
            field=str(data.get("field") or ""),
            master_value=data.get("master_value"),
            copy_value=data.get("copy_value"),
            source_track_persistent_id=data.get("source_track_persistent_id"),
            reason=str(data.get("reason") or ""),
        )


@dataclass(slots=True)
class PlannedDuplicateCopy:
    track: Track
    removal_eligible_later: bool
    blockers: list[str] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "PlannedDuplicateCopy":
        return cls(
            track=Track.from_mapping(data.get("track", {})),
            removal_eligible_later=bool(data.get("removal_eligible_later")),
            blockers=[str(item) for item in data.get("blockers", [])],
        )


@dataclass(slots=True)
class PlannedDuplicateGroup:
    group_id: str
    duplicate_confidence: str
    master: Track | None
    copies: list[PlannedDuplicateCopy]
    playlist_migrations: list[PlaylistMigration] = field(default_factory=list)
    metadata_preservation: list[MetadataPreservation] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def executable(self) -> bool:
        return not self.blockers and all(not copy.blockers for copy in self.copies)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "PlannedDuplicateGroup":
        return cls(
            group_id=str(data.get("group_id") or ""),
            duplicate_confidence=str(data.get("duplicate_confidence") or ""),
            master=Track.from_mapping(data["master"]) if data.get("master") else None,
            copies=[PlannedDuplicateCopy.from_mapping(item) for item in data.get("copies", [])],
            playlist_migrations=[
                PlaylistMigration.from_mapping(item)
                for item in data.get("playlist_migrations", [])
            ],
            metadata_preservation=[
                MetadataPreservation.from_mapping(item)
                for item in data.get("metadata_preservation", [])
            ],
            blockers=[str(item) for item in data.get("blockers", [])],
            warnings=[str(item) for item in data.get("warnings", [])],
        )


@dataclass(slots=True)
class CleanupPlan:
    generated_at: str
    source_duplicate_report: str | None
    source_decision_report: str | None
    duplicate_report_generated_at: str
    dry_run: bool
    groups: list[PlannedDuplicateGroup]
    accepted_decision_count: int | None = None
    rejected_decision_count: int | None = None
    unresolved_decision_count: int | None = None
    global_blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def group_count(self) -> int:
        return len(self.groups)

    @property
    def copy_count(self) -> int:
        return sum(len(group.copies) for group in self.groups)

    @property
    def playlist_migration_count(self) -> int:
        return sum(len(group.playlist_migrations) for group in self.groups)

    @property
    def metadata_preservation_count(self) -> int:
        return sum(len(group.metadata_preservation) for group in self.groups)

    @property
    def executable_group_count(self) -> int:
        return sum(1 for group in self.groups if group.executable)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "CleanupPlan":
        return cls(
            generated_at=str(data.get("generated_at") or ""),
            source_duplicate_report=data.get("source_duplicate_report"),
            source_decision_report=data.get("source_decision_report"),
            duplicate_report_generated_at=str(data.get("duplicate_report_generated_at") or ""),
            dry_run=bool(data.get("dry_run", True)),
            groups=[PlannedDuplicateGroup.from_mapping(item) for item in data.get("groups", [])],
            accepted_decision_count=data.get("accepted_decision_count"),
            rejected_decision_count=data.get("rejected_decision_count"),
            unresolved_decision_count=data.get("unresolved_decision_count"),
            global_blockers=[str(item) for item in data.get("global_blockers", [])],
            warnings=[str(item) for item in data.get("warnings", [])],
        )


@dataclass(slots=True)
class PlaylistApplyAction:
    group_id: str
    playlist_name: str
    playlist_id: int | None
    playlist_persistent_id: str
    master_track_persistent_id: str | None
    source_copy_persistent_id: str | None
    status: str
    message: str


@dataclass(slots=True)
class PlaylistApplyReport:
    generated_at: str
    source_cleanup_plan: str | None
    dry_run: bool
    actions: list[PlaylistApplyAction]
    warnings: list[str] = field(default_factory=list)

    @property
    def action_count(self) -> int:
        return len(self.actions)

    @property
    def applied_count(self) -> int:
        return sum(1 for action in self.actions if action.status == "applied")

    @property
    def skipped_count(self) -> int:
        return sum(1 for action in self.actions if action.status == "skipped")

    @property
    def failed_count(self) -> int:
        return sum(1 for action in self.actions if action.status == "failed")


@dataclass(slots=True)
class ReviewStageAction:
    group_id: str
    playlist_name: str
    playlist_persistent_id: str | None
    copy_track_persistent_id: str | None
    copy_track_name: str | None
    copy_track_album: str | None
    copy_track_artist: str | None
    copy_track_location: str | None
    master_track_persistent_id: str | None
    status: str
    message: str
    shared_file: bool = False


@dataclass(slots=True)
class ReviewStageReport:
    generated_at: str
    source_cleanup_plan: str | None
    dry_run: bool
    playlist_name: str
    actions: list[ReviewStageAction]
    warnings: list[str] = field(default_factory=list)

    @property
    def action_count(self) -> int:
        return len(self.actions)

    @property
    def applied_count(self) -> int:
        return sum(1 for action in self.actions if action.status == "applied")

    @property
    def already_present_count(self) -> int:
        return sum(1 for action in self.actions if action.status == "already_present")

    @property
    def skipped_count(self) -> int:
        return sum(1 for action in self.actions if action.status == "skipped")

    @property
    def failed_count(self) -> int:
        return sum(1 for action in self.actions if action.status == "failed")


@dataclass(slots=True)
class GroupDecision:
    group_id: str
    decision: str
    note: str | None = None

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "GroupDecision":
        return cls(
            group_id=str(data.get("group_id") or ""),
            decision=str(data.get("decision") or ""),
            note=data.get("note"),
        )


@dataclass(slots=True)
class DecisionReport:
    generated_at: str
    source_duplicate_report: str | None
    duplicate_report_generated_at: str
    dry_run: bool
    decisions: list[GroupDecision]
    unresolved_group_ids: list[str] = field(default_factory=list)
    invalid_group_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def accepted_count(self) -> int:
        return sum(1 for decision in self.decisions if decision.decision == "accept")

    @property
    def rejected_count(self) -> int:
        return sum(1 for decision in self.decisions if decision.decision == "reject")

    @property
    def unresolved_count(self) -> int:
        return len(self.unresolved_group_ids)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "DecisionReport":
        return cls(
            generated_at=str(data.get("generated_at") or ""),
            source_duplicate_report=data.get("source_duplicate_report"),
            duplicate_report_generated_at=str(data.get("duplicate_report_generated_at") or ""),
            dry_run=bool(data.get("dry_run", True)),
            decisions=[GroupDecision.from_mapping(item) for item in data.get("decisions", [])],
            unresolved_group_ids=[str(item) for item in data.get("unresolved_group_ids", [])],
            invalid_group_ids=[str(item) for item in data.get("invalid_group_ids", [])],
            warnings=[str(item) for item in data.get("warnings", [])],
        )


@dataclass(slots=True)
class PlanVerificationIssue:
    severity: str
    group_id: str | None
    message: str


@dataclass(slots=True)
class PlanVerificationReport:
    generated_at: str
    source_cleanup_plan: str | None
    cleanup_plan_generated_at: str
    status: str
    dry_run: bool
    group_count: int
    issue_count: int
    blocker_count: int
    warning_count: int
    issues: list[PlanVerificationIssue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status == "verified"
