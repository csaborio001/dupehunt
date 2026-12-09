from __future__ import annotations

from .models import CleanupPlan, PlanVerificationIssue, PlanVerificationReport, PlaylistMembership, utc_now_iso
from .playlist_rules import is_editable_user_playlist


def verify_cleanup_plan(plan: CleanupPlan, source_cleanup_plan: str | None = None) -> PlanVerificationReport:
    issues: list[PlanVerificationIssue] = []
    if not plan.dry_run:
        issues.append(_issue("blocker", None, "cleanup plan is not marked as dry-run"))
    for blocker in plan.global_blockers:
        issues.append(_issue("blocker", None, blocker))
    for warning in plan.warnings:
        issues.append(_issue("warning", None, warning))

    for group in plan.groups:
        if group.master is None:
            issues.append(_issue("blocker", group.group_id, "group has no master track"))
        elif not group.master.persistent_id:
            issues.append(_issue("blocker", group.group_id, "master track has no persistent ID"))

        for blocker in group.blockers:
            issues.append(_issue("blocker", group.group_id, blocker))
        for warning in group.warnings:
            issues.append(_issue("warning", group.group_id, warning))

        for copy in group.copies:
            if not copy.track.persistent_id:
                issues.append(_issue("blocker", group.group_id, "copy track has no persistent ID"))
            for blocker in copy.blockers:
                issues.append(_issue("blocker", group.group_id, f"{copy.track.persistent_id or '<missing copy>'}: {blocker}"))

        issues.extend(_playlist_migration_issues(plan_group=group))

    blocker_count = sum(1 for issue in issues if issue.severity == "blocker")
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    if blocker_count:
        status = "blocked"
    elif warning_count:
        status = "verified_with_warnings"
    else:
        status = "verified"

    return PlanVerificationReport(
        generated_at=utc_now_iso(),
        source_cleanup_plan=source_cleanup_plan,
        cleanup_plan_generated_at=plan.generated_at,
        status=status,
        dry_run=True,
        group_count=plan.group_count,
        issue_count=len(issues),
        blocker_count=blocker_count,
        warning_count=warning_count,
        issues=issues,
    )


def _playlist_migration_issues(plan_group) -> list[PlanVerificationIssue]:
    issues: list[PlanVerificationIssue] = []
    master = plan_group.master
    if master is None:
        return issues

    master_key = master.persistent_id or ""
    master_playlists = {
        _playlist_key(playlist)
        for playlist in master.playlists
        if is_editable_user_playlist(playlist)
    }
    copy_playlists: dict[tuple[str, int | None, str], str | None] = {}
    for copy in plan_group.copies:
        for playlist in copy.track.playlists:
            if not is_editable_user_playlist(playlist):
                continue
            key = _playlist_key(playlist)
            copy_playlists.setdefault(key, copy.track.persistent_id)

    expected = {
        key: copy_id
        for key, copy_id in copy_playlists.items()
        if key not in master_playlists
    }
    planned = {
        (migration.playlist_persistent_id, migration.playlist_id, migration.playlist_name): migration
        for migration in plan_group.playlist_migrations
    }

    for key, copy_id in sorted(expected.items(), key=lambda item: item[0]):
        if key not in planned:
            issues.append(
                _issue(
                    "blocker",
                    plan_group.group_id,
                    f"missing planned playlist membership for master {master_key or '<missing master>'} in {key[2]} before removing copy {copy_id or '<missing copy>'}",
                )
            )

    for key, migration in sorted(planned.items(), key=lambda item: item[0]):
        if migration.to_track_persistent_id != master_key:
            issues.append(
                _issue(
                    "blocker",
                    plan_group.group_id,
                    f"playlist migration points to {migration.to_track_persistent_id or '<missing>'}, expected master {master_key or '<missing master>'}",
                )
            )
        if key in master_playlists:
            issues.append(
                _issue(
                    "warning",
                    plan_group.group_id,
                    f"planned playlist membership for {key[2]} may be stale because master is already in that playlist",
                )
            )
        if key not in copy_playlists:
            issues.append(
                _issue(
                    "blocker",
                    plan_group.group_id,
                    f"planned playlist membership for {key[2]} has no matching copy playlist membership",
                )
            )

    return issues


def _playlist_key(playlist: PlaylistMembership) -> tuple[str, int | None, str]:
    return (playlist.playlist_persistent_id, playlist.playlist_id, playlist.playlist_name)


def _issue(severity: str, group_id: str | None, message: str) -> PlanVerificationIssue:
    return PlanVerificationIssue(severity=severity, group_id=group_id, message=message)
