from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import CleanupPlan, PlannedDuplicateGroup, Track


def write_cleanup_plan(plan: CleanupPlan, output_dir: Path, prefix: str = "cleanup_plan") -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = plan.generated_at.replace("-", "").replace(":", "").split(".")[0].replace("T", "_")
    json_path = output_dir / f"{prefix}_{stamp}.json"
    summary_path = output_dir / f"{prefix}_{stamp}_summary.txt"

    json_path.write_text(json.dumps(asdict(plan), indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(build_cleanup_plan_summary(plan), encoding="utf-8")
    return json_path, summary_path


def build_cleanup_plan_summary(plan: CleanupPlan) -> str:
    lines = [
        "Dupe Hunt Cleanup Plan Summary",
        "==================================",
        f"Generated at: {plan.generated_at}",
        f"Source duplicate report: {plan.source_duplicate_report or '<unknown>'}",
        f"Source decision report: {plan.source_decision_report or '<none>'}",
        f"Dry run: {'yes' if plan.dry_run else 'no'}",
        f"Duplicate groups planned: {plan.group_count}",
        f"Copies considered for later removal: {plan.copy_count}",
        f"Playlist migrations needed: {plan.playlist_migration_count}",
        f"Metadata preservation items: {plan.metadata_preservation_count}",
        f"Executable groups now: {plan.executable_group_count}",
        "",
        "Safety:",
        "- This is a read-only plan.",
        "- No deletion, modification, playlist edits, moving, renaming, downloading, or audio decoding performed.",
    ]
    if plan.accepted_decision_count is not None:
        lines.extend(
            [
                "",
                "Decision gate:",
                f"- Accepted groups: {plan.accepted_decision_count}",
                f"- Rejected groups: {plan.rejected_decision_count or 0}",
                f"- Unresolved groups: {plan.unresolved_decision_count or 0}",
                "- Only accepted groups were included in this plan.",
            ]
        )
    if plan.global_blockers:
        lines.extend(["", "Global blockers:", *[f"- {blocker}" for blocker in plan.global_blockers]])
    if plan.warnings:
        lines.extend(["", "Warnings:", *[f"- {warning}" for warning in plan.warnings]])
    for group in plan.groups:
        lines.extend(_group_lines(group))
    return "\n".join(lines) + "\n"


def _group_lines(group: PlannedDuplicateGroup) -> list[str]:
    master = group.master
    lines = [
        "",
        f"[{group.group_id}] {group.duplicate_confidence}",
        f"Master: {_track_label(master) if master else '<missing>'}",
    ]
    if group.blockers:
        lines.extend(["Blockers:", *[f"- {blocker}" for blocker in group.blockers]])
    if group.warnings:
        lines.extend(["Warnings:", *[f"- {warning}" for warning in group.warnings]])
    lines.append("Would eventually remove:")
    if group.copies:
        lines.extend(f"- {_track_label(copy.track)}" for copy in group.copies)
    else:
        lines.append("- <none>")
    lines.append("Required editable playlist memberships before any future removal:")
    if group.playlist_migrations:
        lines.extend(
            f"- add master {migration.to_track_persistent_id or '<missing>'} to {migration.playlist_name}"
            f" before removing copy {migration.from_track_persistent_id or '<missing>'}"
            for migration in group.playlist_migrations
        )
    else:
        lines.append("- none needed from captured editable playlist memberships")
    lines.append("Metadata preservation:")
    if group.metadata_preservation:
        lines.extend(
            f"- {item.field}: {item.reason} ({item.copy_value!r} from {item.source_track_persistent_id})"
            for item in group.metadata_preservation
        )
    else:
        lines.append("- none")
    return lines


def _track_label(track: Track) -> str:
    return f"{track.name or '<unknown>'} [{track.persistent_id or '<missing>'}]"
