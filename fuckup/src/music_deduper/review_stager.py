from __future__ import annotations

from typing import Protocol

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
) -> ReviewStageReport:
    actions: list[ReviewStageAction] = []
    warnings = []
    if apply and client is None:
        raise ValueError("client is required when apply=True")
    if not plan.groups:
        warnings.append("cleanup plan contains no accepted duplicate groups to stage")

    for group in plan.groups:
        master = group.master
        for copy in group.copies:
            track = copy.track
            if not track.persistent_id:
                actions.append(
                    _action(
                        group.group_id,
                        copy,
                        master,
                        playlist_name=playlist_name,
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
                        playlist_name=playlist_name,
                        playlist_persistent_id=None,
                        status="dry_run",
                        message="would add duplicate copy to review playlist",
                    )
                )
                continue

            try:
                result = client.add_track_to_named_playlist(
                    track_persistent_id=track.persistent_id,
                    playlist_name=playlist_name,
                    create=True,
                )
            except MusicClientError as exc:
                actions.append(
                    _action(
                        group.group_id,
                        copy,
                        master,
                        playlist_name=playlist_name,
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
                    playlist_name=playlist_name,
                    playlist_persistent_id=result.get("playlist_persistent_id"),
                    status=status,
                    message=str(result.get("message") or status),
                )
            )

    return ReviewStageReport(
        generated_at=utc_now_iso(),
        source_cleanup_plan=source_cleanup_plan,
        dry_run=not apply,
        playlist_name=playlist_name,
        actions=actions,
        warnings=warnings,
    )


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
