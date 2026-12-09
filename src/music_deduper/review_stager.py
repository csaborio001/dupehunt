from __future__ import annotations

from typing import Protocol
from pathlib import Path
from collections import defaultdict

from .models import CleanupPlan, PlannedDuplicateCopy, ReviewStageAction, ReviewStageReport, Track, utc_now_iso
from .music_client import MusicClientError


class ReviewStageClient(Protocol):
    def add_track_to_named_playlist(
        self,
        *,
        track_persistent_id: str,
        playlist_name: str,
        create: bool = True,
    ) -> dict:
        ...


def build_review_stage_report(
    plan: CleanupPlan,
    *,
    source_cleanup_plan: str | None = None,
    playlist_name: str = "DupeHunt Review",
    apply: bool = False,
    client: ReviewStageClient | None = None,
    blocked_group_ids: set[str] | None = None,
) -> ReviewStageReport:
    actions: list[ReviewStageAction] = []
    warnings = []
    if apply and client is None:
        raise ValueError("client is required when apply=True")
    if not plan.groups:
        warnings.append("cleanup plan contains no accepted duplicate groups to stage")

    shared_ids = _shared_file_track_ids(plan)
    if shared_ids:
        warnings.append(
            "Shared-file copies go to the separate Keep File playlist. Remove only the library "
            "entry and choose Keep File; never move its media file to the Bin/Trash. "
            "Check any older review playlists manually: existing memberships are not removed."
        )

    for group in plan.groups:
        master = group.master
        for copy in group.copies:
            track = copy.track
            target_playlist = (
                f"{playlist_name} - Shared File - Keep File"
                if track.persistent_id in shared_ids else playlist_name
            )
            staging_blocker = None
            for blocker in group.blockers:
                if blocker.startswith("playlist preservation blocked:"):
                    staging_blocker = blocker
            if "playlist memberships were not captured" in group.blockers:
                staging_blocker = "playlist memberships were not captured; preserve playlists before staging"
            if group.group_id in (blocked_group_ids or set()):
                staging_blocker = "playlist application failed or was skipped; preserve playlists before staging"
            if staging_blocker:
                actions.append(_action(
                    group.group_id, copy, master, playlist_name=target_playlist,
                    playlist_persistent_id=None, status="skipped", message=staging_blocker,
                ))
                continue
            if master is None:
                actions.append(
                    _action(
                        group.group_id,
                        copy,
                        master,
                        playlist_name=target_playlist,
                        playlist_persistent_id=None,
                        status="skipped",
                        message="group has no verified master track",
                    )
                )
                continue
            if not track.persistent_id:
                actions.append(
                    _action(
                        group.group_id,
                        copy,
                        master,
                        playlist_name=target_playlist,
                        playlist_persistent_id=None,
                        status="skipped",
                        message="missing copy track persistent ID",
                    )
                )
                continue
            if not apply:
                actions.append(
                    _action(
                        group.group_id,
                        copy,
                        master,
                        playlist_name=target_playlist,
                        playlist_persistent_id=None,
                        status="dry_run",
                        message="would add duplicate copy to review playlist",
                    )
                )
                continue

            try:
                result = client.add_track_to_named_playlist(
                    track_persistent_id=track.persistent_id,
                    playlist_name=target_playlist,
                    create=True,
                )
            except MusicClientError as exc:
                actions.append(
                    _action(
                        group.group_id,
                        copy,
                        master,
                        playlist_name=target_playlist,
                        playlist_persistent_id=None,
                        status="failed",
                        message=str(exc),
                    )
                )
                continue

            if result.get("ok") and result.get("already_present"):
                status = "already_present"
            elif result.get("ok"):
                status = "applied"
            else:
                status = "failed"
            actions.append(
                _action(
                    group.group_id,
                    copy,
                    master,
                    playlist_name=target_playlist,
                    playlist_persistent_id=result.get("playlist_persistent_id"),
                    status=status,
                    message=str(result.get("message") or status),
                )
            )

    for action in actions:
        action.shared_file = action.copy_track_persistent_id in shared_ids
        if action.shared_file:
            action.message += "; shared physical file: remove library entry only; KEEP FILE"

    return ReviewStageReport(
        generated_at=utc_now_iso(),
        source_cleanup_plan=source_cleanup_plan,
        dry_run=not apply,
        playlist_name=playlist_name,
        actions=actions,
        warnings=warnings,
    )


def _shared_file_track_ids(plan: CleanupPlan) -> set[str]:
    """Compare captured plan paths and filesystem identity without reading audio.

    Equal resolved paths also protect entries whose media is currently unavailable.
    Device/inode identity additionally detects hard links and filesystem aliases.
    This is scoped to tracks in the plan, not an audit of the entire live library.
    """
    identities: dict[tuple, set[str]] = defaultdict(set)
    for group in plan.groups:
        tracks = ([group.master] if group.master else []) + [copy.track for copy in group.copies]
        for track in tracks:
            if not track.location or not track.persistent_id:
                continue
            path = Path(track.location)
            try:
                resolved = str(path.resolve())
            except (OSError, RuntimeError, ValueError):
                resolved = str(path)
            identities[("path", resolved)].add(track.persistent_id)
            try:
                stat = path.stat()
            except (OSError, ValueError):
                continue
            identities[("file", stat.st_dev, stat.st_ino)].add(track.persistent_id)
    return set().union(*(ids for ids in identities.values() if len(ids) > 1))


def _action(
    group_id: str,
    copy: PlannedDuplicateCopy,
    master: Track | None,
    *,
    playlist_name: str,
    playlist_persistent_id: str | None,
    status: str,
    message: str,
) -> ReviewStageAction:
    track = copy.track
    return ReviewStageAction(
        group_id=group_id,
        playlist_name=playlist_name,
        playlist_persistent_id=playlist_persistent_id,
        copy_track_persistent_id=track.persistent_id,
        copy_track_name=track.name,
        copy_track_album=track.album,
        copy_track_artist=track.artist or track.album_artist,
        copy_track_location=track.location,
        master_track_persistent_id=master.persistent_id if master else None,
        status=status,
        message=message,
    )
