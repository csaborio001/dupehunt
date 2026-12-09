from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import DuplicateReport
from .playlist_rules import editable_playlist_names


def write_duplicate_reports(
    report: DuplicateReport,
    output_dir: Path,
    prefix: str = "duplicate_candidates",
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = report.generated_at.replace("-", "").replace(":", "").split(".")[0].replace("T", "_")
    json_path = output_dir / f"{prefix}_{stamp}.json"
    summary_path = output_dir / f"{prefix}_{stamp}_summary.txt"

    json_path.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(build_duplicate_summary(report), encoding="utf-8")
    return json_path, summary_path


def build_duplicate_summary(report: DuplicateReport) -> str:
    lines = [
        "Dupe Hunt Phase 2 Duplicate Candidate Summary",
        "==================================================",
        f"Generated at: {report.generated_at}",
        f"Source scan: {report.source_scan or 'fresh scan'}",
        f"Scan generated at: {report.scan_generated_at}",
        f"Artist filter: {report.artist_filter or 'none'}",
        f"Playlist filter: {report.playlist_filter or 'none'}",
        f"Non-local/cloud tracks included: {'yes' if report.include_non_local else 'no'}",
        f"Trailing-number duplicate rule enabled: {'yes' if report.allow_trailing_number_duplicates else 'no'}",
        f"Different-album duplicate rule enabled: {'yes' if report.allow_different_albums else 'no'}",
        f"Loose title matching enabled: {'yes' if report.loose_title_matching else 'no'}",
        f"Master preference: {report.master_preference}",
        f"Duplicate groups: {report.duplicate_group_count}",
        f"Tracks in duplicate groups: {report.duplicate_track_count}",
        f"Extra copies beyond one per group: {report.extra_copy_count}",
        "",
        "Safety:",
        "- Read-only duplicate candidate report only",
        "- No deletion, modification, playlist edits, moving, renaming, downloading, or audio decoding performed",
    ]

    if report.warnings:
        lines.extend(["", "Warnings:", *[f"- {warning}" for warning in report.warnings]])

    for group in report.groups:
        lines.extend(
            [
                "",
                f"[{group.group_id}] {group.confidence.upper()} - {group.reason}",
                f"Key: {group.key}",
            ]
        )
        if group.warnings:
            lines.extend(f"Warning: {warning}" for warning in group.warnings)
        for item in sorted(group.tracks, key=lambda candidate: not candidate.is_recommended_master):
            track = item.track
            marker = "MASTER" if item.is_recommended_master else "copy"
            playlist_names = ", ".join(editable_playlist_names(track.playlists))
            lines.extend(
                [
                    f"- {marker}: {track.name or '<unknown>'}",
                    f"  persistent ID: {track.persistent_id or '<missing>'}",
                    f"  album: {track.album or '<missing>'}",
                    f"  kind: {track.kind or '<missing>'}; bit rate: {track.bit_rate or '<missing>'}; sample rate: {track.sample_rate or '<missing>'}",
                    f"  quality score: {item.quality.score}; reasons: {', '.join(item.quality.reasons)}",
                    f"  editable playlists: {playlist_names or '<none captured>'}",
                    f"  location: {track.location or '<missing>'}",
                ]
            )

    return "\n".join(lines) + "\n"
