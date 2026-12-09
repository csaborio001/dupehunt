from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .models import ScanReport


def write_reports(report: ScanReport, output_dir: Path, prefix: str = "music_scan") -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = report.generated_at.replace("-", "").replace(":", "").split(".")[0].replace("T", "_")
    json_path = output_dir / f"{prefix}_{stamp}.json"
    summary_path = output_dir / f"{prefix}_{stamp}_summary.txt"

    json_path.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(build_summary(report), encoding="utf-8")
    return json_path, summary_path


def build_summary(report: ScanReport) -> str:
    classes = Counter(track.track_class or "unknown" for track in report.tracks)
    media_kinds = Counter(track.media_kind or "unknown" for track in report.tracks)
    cloud_statuses = Counter(track.cloud_status or "unknown" for track in report.tracks)
    local_locations = sum(1 for track in report.tracks if track.location)
    missing_locations = sum(1 for track in report.tracks if not track.location)
    track_warnings = sum(len(track.warnings) + (1 if track.location_error else 0) for track in report.tracks)
    playlist_warnings = sum(len(playlist.warnings) for playlist in report.playlists)
    memberships = sum(len(track.playlists) for track in report.tracks)

    lines = [
        "Dupe Hunt Phase 1 Scan Summary",
        "===================================",
        f"Generated at: {report.generated_at}",
        f"Music.app version: {report.music_app_version or 'unknown'}",
        f"Tracks reported by Music.app: {report.track_count_reported}",
        f"Local file tracks reported by Music.app: {report.local_track_count_reported if report.local_track_count_reported is not None else 'unknown'}",
        f"Non-local/cloud tracks included: {'yes' if report.include_non_local else 'no'}",
        f"Artist filter: {report.artist_filter or 'none'}",
        f"Playlist filter: {report.playlist_filter or 'none'}",
        f"Playlist seed tracks: {len(report.playlist_seed_persistent_ids) or len(report.playlist_seed_database_ids)}",
        f"Tracks scanned: {report.scanned_track_count}",
        f"Playlists reported by Music.app: {report.playlist_count_reported}",
        f"Playlists scanned: {report.scanned_playlist_count}",
        f"Playlist cache source: {report.playlist_cache_source or 'none'}",
        f"Playlist memberships attached to scanned tracks: {memberships}",
        "",
        "Safety:",
        "- Read-only scan only",
        "- No deletion, modification, moving, renaming, downloading, or audio decoding performed",
        "",
        "Track classes:",
        *[f"- {name}: {count}" for name, count in classes.most_common()],
        "",
        "Media kinds:",
        *[f"- {name}: {count}" for name, count in media_kinds.most_common()],
        "",
        "Cloud statuses:",
        *[f"- {name}: {count}" for name, count in cloud_statuses.most_common()],
        "",
        f"Tracks with file locations: {local_locations}",
        f"Tracks without file locations: {missing_locations}",
        f"Top-level warnings: {len(report.warnings)}",
        f"Track warnings/location errors: {track_warnings}",
        f"Playlist warnings: {playlist_warnings}",
    ]
    return "\n".join(lines) + "\n"
