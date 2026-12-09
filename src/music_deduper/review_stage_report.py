from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import ReviewStageReport


def write_review_stage_report(
    report: ReviewStageReport,
    output_dir: Path,
    prefix: str = "review_stage",
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = report.generated_at.replace("-", "").replace(":", "").split(".")[0].replace("T", "_")
    json_path = output_dir / f"{prefix}_{stamp}.json"
    summary_path = output_dir / f"{prefix}_{stamp}_summary.txt"

    json_path.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(build_review_stage_summary(report), encoding="utf-8")
    return json_path, summary_path


def build_review_stage_summary(report: ReviewStageReport) -> str:
    lines = [
        "Dupe Hunt Review Playlist Stage Summary",
        "=======================================",
        f"Generated at: {report.generated_at}",
        f"Source cleanup plan: {report.source_cleanup_plan or '<unknown>'}",
        f"Review playlist: {report.playlist_name}",
        f"Shared-file actions (KEEP FILE): {sum(action.shared_file for action in report.actions)}",
        f"Dry run: {'yes' if report.dry_run else 'no'}",
        f"Actions: {report.action_count}",
        f"Applied: {report.applied_count}",
        f"Already present: {report.already_present_count}",
        f"Skipped: {report.skipped_count}",
        f"Failed: {report.failed_count}",
        "",
        "Safety:",
        "- Playlist-only staging operation.",
        "- No deletion, file moves, metadata changes, downloads, or audio decoding performed.",
    ]
    if report.dry_run:
        lines.append("- No Music.app changes were made because --apply was not used.")
    else:
        lines.append("- Duplicate copies were added to the review playlist only because --apply was used.")
    if report.warnings:
        lines.extend(["", "Warnings:", *[f"- {warning}" for warning in report.warnings]])
    if report.actions:
        lines.append("")
        lines.append("Actions:")
        for action in report.actions:
            lines.append(
                f"- {action.status}: {action.copy_track_name or '<unknown>'} "
                f"[{action.copy_track_persistent_id or '<missing>'}] "
                f"from group {action.group_id} -> {action.playlist_name} "
                f"({action.message})"
            )
    return "\n".join(lines) + "\n"
