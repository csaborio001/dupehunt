from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import PlaylistApplyReport


def write_playlist_apply_report(
    report: PlaylistApplyReport,
    output_dir: Path,
    prefix: str = "playlist_apply",
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = report.generated_at.replace("-", "").replace(":", "").split(".")[0].replace("T", "_")
    json_path = output_dir / f"{prefix}_{stamp}.json"
    summary_path = output_dir / f"{prefix}_{stamp}_summary.txt"

    json_path.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(build_playlist_apply_summary(report), encoding="utf-8")
    return json_path, summary_path


def build_playlist_apply_summary(report: PlaylistApplyReport) -> str:
    lines = [
        "Dupe Hunt Playlist Apply Summary",
        "================================",
        f"Generated at: {report.generated_at}",
        f"Source cleanup plan: {report.source_cleanup_plan or '<unknown>'}",
        f"Dry run: {'yes' if report.dry_run else 'no'}",
        f"Actions: {report.action_count}",
        f"Applied: {report.applied_count}",
        f"Skipped: {report.skipped_count}",
        f"Failed: {report.failed_count}",
        "",
        "Safety:",
        "- Playlist-only operation.",
        "- No deletion, file moves, metadata changes, downloads, or audio decoding performed.",
    ]
    if report.dry_run:
        lines.append("- No Music.app changes were made because --apply was not used.")
    else:
        lines.append("- Music.app playlist additions were attempted because --apply was used.")
    if report.warnings:
        lines.extend(["", "Warnings:", *[f"- {warning}" for warning in report.warnings]])
    if report.actions:
        lines.append("")
        lines.append("Actions:")
        for action in report.actions:
            lines.append(
                f"- {action.status}: add master {action.master_track_persistent_id or '<missing>'} "
                f"to {action.playlist_name or '<missing playlist>'} "
                f"for group {action.group_id} before removing copy {action.source_copy_persistent_id or '<missing>'} "
                f"({action.message})"
            )
    return "\n".join(lines) + "\n"
