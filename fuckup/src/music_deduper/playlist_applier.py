from __future__ import annotations

from typing import Protocol

from .models import CleanupPlan, PlaylistApplyAction, PlaylistApplyReport, utc_now_iso
from .music_client import MusicClientError


class PlaylistApplyClient(Protocol):
    def add_track_to_playlist(
        self,
        *,
        track_persistent_id: str,
        playlist_persistent_id: str,
    ) -> dict:
        ...


def build_playlist_apply_report(
    plan: CleanupPlan,
    *,
    source_cleanup_plan: str | None = None,
    apply: bool = False,
    client: PlaylistApplyClient | None = None,
) -> PlaylistApplyReport:
    actions: list[PlaylistApplyAction] = []
    warnings = []
    if apply and client is None:
        raise ValueError("client is required when apply=True")
    if apply and plan.playlist_migration_count == 0:
        warnings.append("cleanup plan contains no playlist migrations to apply")

    for group in plan.groups:
        for migration in group.playlist_migrations:
            if not migration.to_track_persistent_id:
                actions.append(
                    _action(
                        group.group_id,
                        migration,
                        status="skipped",
                        message="missing master track persistent ID",
                    )
                )
                continue
            if not migration.playlist_persistent_id:
                actions.append(
                    _action(
                        group.group_id,
                        migration,
                        status="skipped",
                        message="missing playlist persistent ID",
                    )
                )
                continue
            if not apply:
                actions.append(
                    _action(
                        group.group_id,
                        migration,
                        status="dry_run",
                        message="would add master track to playlist",
                    )
                )
                continue

            try:
                result = client.add_track_to_playlist(
                    track_persistent_id=migration.to_track_persistent_id,
                    playlist_persistent_id=migration.playlist_persistent_id,
                )
            except MusicClientError as exc:
                actions.append(_action(group.group_id, migration, status="failed", message=str(exc)))
                continue

            if result.get("ok"):
                actions.append(_action(group.group_id, migration, status="applied", message=str(result.get("message") or "applied")))
            else:
                actions.append(_action(group.group_id, migration, status="failed", message=str(result.get("message") or "Music.app did not apply the playlist update")))

    return PlaylistApplyReport(
        generated_at=utc_now_iso(),
        source_cleanup_plan=source_cleanup_plan,
        dry_run=not apply,
        actions=actions,
        warnings=warnings,
    )


def _action(group_id, migration, *, status: str, message: str) -> PlaylistApplyAction:
    return PlaylistApplyAction(
        group_id=group_id,
        playlist_name=migration.playlist_name,
        playlist_id=migration.playlist_id,
        playlist_persistent_id=migration.playlist_persistent_id,
        master_track_persistent_id=migration.to_track_persistent_id,
        source_copy_persistent_id=migration.from_track_persistent_id,
        status=status,
        message=message,
    )
