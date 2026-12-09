from __future__ import annotations

from .models import (
    CleanupPlan,
    DecisionReport,
    DuplicateReport,
    DuplicateTrack,
    MetadataPreservation,
    PlannedDuplicateCopy,
    PlannedDuplicateGroup,
    PlaylistMembership,
    PlaylistMigration,
    Track,
    utc_now_iso,
)
from .playlist_rules import is_editable_user_playlist


GLOBAL_BLOCKERS = [
    "duplicate removal is not implemented",
    "backup has not been verified",
]


def build_cleanup_plan(
    report: DuplicateReport,
    source_duplicate_report: str | None = None,
    decision_report: DecisionReport | None = None,
    source_decision_report: str | None = None,
) -> CleanupPlan:
    selected_groups = report.groups
    warnings = list(report.warnings)
    accepted_count = None
    rejected_count = None
    unresolved_count = None

    if decision_report is not None:
        accepted_ids = {
            decision.group_id
            for decision in decision_report.decisions
            if decision.decision == "accept"
        }
        selected_groups = [group for group in report.groups if group.group_id in accepted_ids]
        accepted_count = decision_report.accepted_count
        rejected_count = decision_report.rejected_count
        unresolved_count = decision_report.unresolved_count
        warnings.extend(_decision_warnings(report, decision_report))

    groups = [_plan_group(group) for group in selected_groups]
    return CleanupPlan(
        generated_at=utc_now_iso(),
        source_duplicate_report=source_duplicate_report,
        source_decision_report=source_decision_report,
        duplicate_report_generated_at=report.generated_at,
        dry_run=True,
        groups=groups,
        accepted_decision_count=accepted_count,
        rejected_decision_count=rejected_count,
        unresolved_decision_count=unresolved_count,
        global_blockers=list(GLOBAL_BLOCKERS),
        warnings=warnings,
    )


def _plan_group(group) -> PlannedDuplicateGroup:
    master_candidate = next((item for item in group.tracks if item.is_recommended_master), None)
    master = master_candidate.track if master_candidate else None
    copies = [
        _plan_copy(item, master)
        for item in group.tracks
        if not item.is_recommended_master
    ]
    blockers = []
    warnings = list(group.warnings)

    if master is None:
        blockers.append("no recommended master was selected")
    elif not master.location:
        blockers.append("recommended master has no readable local file path")

    if not any(item.track.playlists for item in group.tracks) or any(
        not copy.track.playlists for copy in copies
    ):
        blockers.append("playlist memberships were not captured")
        warnings.append("one or more duplicate copies has no captured playlist memberships; refresh playlist data before staging")

    blockers.append("duplicate removal is not implemented")

    if master is not None:
        master_memberships = {_playlist_key(playlist) for playlist in master.playlists}
        for copy in copies:
            for playlist in copy.track.playlists:
                if ((playlist.playlist_class or "").casefold() == "subscriptionplaylist"
                        and _playlist_key(playlist) not in master_memberships):
                    blocker = f"playlist preservation blocked: master missing from subscription playlist {playlist.playlist_name!r}; Music.app may deny additions"
                    if blocker not in blockers:
                        blockers.append(blocker)

    return PlannedDuplicateGroup(
        group_id=group.group_id,
        duplicate_confidence=group.confidence,
        master=master,
        copies=copies,
        playlist_migrations=_playlist_migrations(group.tracks, master),
        metadata_preservation=_metadata_preservation(group.tracks, master),
        blockers=blockers,
        warnings=warnings,
    )


def _plan_copy(item: DuplicateTrack, master: Track | None) -> PlannedDuplicateCopy:
    blockers = []
    track = item.track
    if master is None:
        blockers.append("no recommended master was selected")
    if not track.location:
        blockers.append("copy has no readable local file path")
    if track.warnings or track.location_error:
        blockers.append("copy has scan warnings")
    return PlannedDuplicateCopy(
        track=track,
        removal_eligible_later=not blockers,
        blockers=blockers,
    )


def _playlist_migrations(candidates: list[DuplicateTrack], master: Track | None) -> list[PlaylistMigration]:
    if master is None:
        return []
    master_playlists = {_playlist_key(playlist) for playlist in master.playlists}
    migrations = []
    seen = set()
    for item in candidates:
        if item.track is master:
            continue
        for playlist in item.track.playlists:
            if not is_editable_user_playlist(playlist):
                continue
            key = _playlist_key(playlist)
            if key in master_playlists or key in seen:
                continue
            migrations.append(
                PlaylistMigration(
                    playlist_name=playlist.playlist_name,
                    playlist_id=playlist.playlist_id,
                    playlist_persistent_id=playlist.playlist_persistent_id,
                    from_track_persistent_id=item.track.persistent_id,
                    to_track_persistent_id=master.persistent_id,
                )
            )
            seen.add(key)
    return migrations


def _metadata_preservation(candidates: list[DuplicateTrack], master: Track | None) -> list[MetadataPreservation]:
    if master is None:
        return []
    preservation = []
    for item in candidates:
        track = item.track
        if track is master:
            continue
        if int(track.played_count or 0) > int(master.played_count or 0):
            preservation.append(
                MetadataPreservation(
                    field="played_count",
                    master_value=master.played_count,
                    copy_value=track.played_count,
                    source_track_persistent_id=track.persistent_id,
                    reason="copy has higher play count",
                )
            )
        if int(track.skipped_count or 0) > int(master.skipped_count or 0):
            preservation.append(
                MetadataPreservation(
                    field="skipped_count",
                    master_value=master.skipped_count,
                    copy_value=track.skipped_count,
                    source_track_persistent_id=track.persistent_id,
                    reason="copy has higher skip count",
                )
            )
        if int(track.rating or 0) > int(master.rating or 0):
            preservation.append(
                MetadataPreservation(
                    field="rating",
                    master_value=master.rating,
                    copy_value=track.rating,
                    source_track_persistent_id=track.persistent_id,
                    reason="copy has higher rating",
                )
            )
        if track.favorited and not master.favorited:
            preservation.append(
                MetadataPreservation(
                    field="favorited",
                    master_value=master.favorited,
                    copy_value=track.favorited,
                    source_track_persistent_id=track.persistent_id,
                    reason="copy is favorited and master is not",
                )
            )
        if (track.comment or "").strip() and (track.comment or "") != (master.comment or ""):
            preservation.append(
                MetadataPreservation(
                    field="comment",
                    master_value=master.comment,
                    copy_value=track.comment,
                    source_track_persistent_id=track.persistent_id,
                    reason="copy has a distinct comment",
                )
            )
    return preservation


def _playlist_key(playlist: PlaylistMembership) -> tuple[str, int | None, str]:
    return (playlist.playlist_persistent_id, playlist.playlist_id, playlist.playlist_name)


def _decision_warnings(report: DuplicateReport, decision_report: DecisionReport) -> list[str]:
    warnings = []
    if decision_report.duplicate_report_generated_at != report.generated_at:
        warnings.append("decision report was generated from a different duplicate report timestamp")
    if decision_report.invalid_group_ids:
        warnings.append(f"decision report contains invalid group IDs: {', '.join(decision_report.invalid_group_ids)}")
    known_ids = {group.group_id for group in report.groups}
    decided_ids = {decision.group_id for decision in decision_report.decisions}
    unknown_decision_ids = sorted(decided_ids - known_ids)
    if unknown_decision_ids:
        warnings.append(f"decision report references group IDs not present in duplicate report: {', '.join(unknown_decision_ids)}")
    if decision_report.unresolved_group_ids:
        warnings.append(f"decision report leaves {len(decision_report.unresolved_group_ids)} duplicate groups unresolved")
    if not any(decision.decision == "accept" for decision in decision_report.decisions):
        warnings.append("decision report accepted no duplicate groups; plan will contain no groups")
    warnings.extend(decision_report.warnings)
    return warnings
