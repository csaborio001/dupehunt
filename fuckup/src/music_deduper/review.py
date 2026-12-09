from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from .models import DuplicateGroup, DuplicateReport, DuplicateTrack
from .playlist_rules import editable_playlist_names, is_editable_user_playlist
from .quality import is_cloud_track, is_local_track


@dataclass(slots=True)
class ReviewFilters:
    group_id: str | None = None
    only_warnings: bool = False
    confidences: list[str] = field(default_factory=list)
    has_playlists: bool = False
    missing_location: bool = False
    cloud: bool = False
    local: bool = False
    search: str | None = None
    limit: int | None = None


def render_review(
    report: DuplicateReport,
    *,
    group_id: str | None = None,
    only_warnings: bool = False,
    confidences: list[str] | None = None,
    has_playlists: bool = False,
    missing_location: bool = False,
    cloud: bool = False,
    local: bool = False,
    search: str | None = None,
    limit: int | None = None,
    output_format: str = "text",
) -> str:
    filters = ReviewFilters(
        group_id=group_id,
        only_warnings=only_warnings,
        confidences=confidences or [],
        has_playlists=has_playlists,
        missing_location=missing_location,
        cloud=cloud,
        local=local,
        search=search,
        limit=limit,
    )
    groups = select_duplicate_groups(report, filters)
    if output_format == "markdown":
        return _render_markdown(report, groups)
    if output_format == "csv":
        return _render_csv(groups)
    return _render_text(report, groups)


def select_duplicate_groups(
    report: DuplicateReport,
    filters: ReviewFilters,
) -> list[DuplicateGroup]:
    groups = report.groups
    if filters.group_id:
        groups = [group for group in groups if group.group_id == filters.group_id]
    if filters.confidences:
        wanted = {confidence.casefold() for confidence in filters.confidences}
        groups = [group for group in groups if group.confidence.casefold() in wanted]
    if filters.only_warnings:
        groups = [group for group in groups if group.warnings or any(_track_has_warnings(item) for item in group.tracks)]
    if filters.has_playlists:
        groups = [
            group
            for group in groups
            if any(
                any(is_editable_user_playlist(playlist) for playlist in item.track.playlists)
                for item in group.tracks
            )
        ]
    if filters.missing_location:
        groups = [group for group in groups if any(not item.track.location for item in group.tracks)]
    if filters.cloud:
        groups = [group for group in groups if any(is_cloud_track(item.track) for item in group.tracks)]
    if filters.local:
        groups = [group for group in groups if any(is_local_track(item.track) for item in group.tracks)]
    if filters.search:
        needle = filters.search.casefold()
        groups = [group for group in groups if _group_contains(group, needle)]
    if filters.limit is not None:
        groups = groups[: filters.limit]
    return groups


def _render_text(report: DuplicateReport, groups: list[DuplicateGroup]) -> str:
    lines = [
        "Dupe Hunt Duplicate Review",
        "==============================",
        f"Generated at: {report.generated_at}",
        f"Source scan: {report.source_scan or 'fresh scan'}",
        f"Artist filter: {report.artist_filter or 'none'}",
        f"Duplicate groups: {len(groups)} shown of {report.duplicate_group_count}",
        f"Trailing-number rule: {'on' if report.allow_trailing_number_duplicates else 'off'}",
        f"Different-album rule: {'on' if report.allow_different_albums else 'off'}",
        f"Master preference: {report.master_preference}",
        "",
        "Safety: read-only review; no Music.app or file changes.",
    ]
    if report.warnings:
        lines.extend(["", "Report warnings:", *[f"- {warning}" for warning in report.warnings]])
    if not groups and report.groups:
        available = ", ".join(group.group_id for group in report.groups[:20])
        suffix = " ..." if len(report.groups) > 20 else ""
        lines.extend(["", f"No groups matched the review filters. Available group IDs: {available}{suffix}"])
    for index, group in enumerate(groups, start=1):
        lines.extend(_render_text_group(group, index, len(groups)))
    return "\n".join(lines) + "\n"


def _render_text_group(group: DuplicateGroup, index: int, total: int) -> list[str]:
    album = group.key.get("album") or "<unknown>"
    name = group.key.get("name") or "<unknown>"
    lines = [
        "",
        f"Group {index}/{total}: {name}",
        f"ID: {group.group_id}",
        f"Confidence: {group.confidence}",
        f"Album: {album}",
        f"Reason: {group.reason}",
    ]
    if group.warnings:
        lines.extend(f"Warning: {warning}" for warning in group.warnings)
    lines.append("Copies:")
    for item in sorted(group.tracks, key=lambda candidate: not candidate.is_recommended_master):
        lines.extend(_render_text_track(item))
    return lines


def _render_text_track(item: DuplicateTrack) -> list[str]:
    track = item.track
    marker = "MASTER" if item.is_recommended_master else "COPY"
    playlists = editable_playlist_names(track.playlists)
    warning_count = len(track.warnings) + (1 if track.location_error else 0)
    lines = [
        f"  {marker}: {track.name or '<unknown>'}",
        f"    persistent ID: {track.persistent_id or '<missing>'}",
        f"    album: {track.album or '<missing>'}",
        f"    format: {track.kind or '<missing>'}; {track.bit_rate or '<missing>'} kbps; {track.sample_rate or '<missing>'} Hz",
        f"    quality: {item.quality.score} ({', '.join(item.quality.reasons)})",
        f"    editable playlists: {', '.join(playlists) if playlists else '<none captured>'}",
        f"    warnings: {warning_count}",
        f"    path: {track.location or '<missing>'}",
    ]
    return lines


def _render_markdown(report: DuplicateReport, groups: list[DuplicateGroup]) -> str:
    lines = [
        "# Dupe Hunt Duplicate Review",
        "",
        f"- Generated at: `{report.generated_at}`",
        f"- Source scan: `{report.source_scan or 'fresh scan'}`",
        f"- Artist filter: `{report.artist_filter or 'none'}`",
        f"- Duplicate groups: `{len(groups)}` shown of `{report.duplicate_group_count}`",
        f"- Trailing-number rule: `{'on' if report.allow_trailing_number_duplicates else 'off'}`",
        f"- Different-album rule: `{'on' if report.allow_different_albums else 'off'}`",
        f"- Master preference: `{report.master_preference}`",
        "",
        "Safety: read-only review; no Music.app or file changes.",
    ]
    if report.warnings:
        lines.extend(["", "## Report Warnings", *[f"- {warning}" for warning in report.warnings]])
    if not groups and report.groups:
        available = ", ".join(f"`{group.group_id}`" for group in report.groups[:20])
        suffix = " ..." if len(report.groups) > 20 else ""
        lines.extend(["", f"No groups matched the review filters. Available group IDs: {available}{suffix}"])
    for index, group in enumerate(groups, start=1):
        lines.extend(_render_markdown_group(group, index, len(groups)))
    return "\n".join(lines) + "\n"


def _render_markdown_group(group: DuplicateGroup, index: int, total: int) -> list[str]:
    lines = [
        "",
        f"## Group {index}/{total}: {group.key.get('name') or '<unknown>'}",
        "",
        f"- ID: `{group.group_id}`",
        f"- Confidence: `{group.confidence}`",
        f"- Album: `{group.key.get('album') or '<unknown>'}`",
        f"- Reason: {group.reason}",
    ]
    if group.warnings:
        lines.extend(f"- Warning: {warning}" for warning in group.warnings)
    lines.extend(["", "| Role | Name | Kind | Quality | Editable Playlists | Path |", "| --- | --- | --- | ---: | --- | --- |"])
    for item in sorted(group.tracks, key=lambda candidate: not candidate.is_recommended_master):
        track = item.track
        role = "MASTER" if item.is_recommended_master else "COPY"
        playlists = ", ".join(editable_playlist_names(track.playlists))
        lines.append(
            f"| {role} | {_escape(track.name or '<unknown>')} | {_escape(track.kind or '<missing>')} | "
            f"{item.quality.score} | {_escape(playlists or '<none captured>')} | `{track.location or '<missing>'}` |"
        )
    return lines


def _render_csv(groups: list[DuplicateGroup]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "group_id",
            "confidence",
            "role",
            "persistent_id",
            "name",
            "artist",
            "album",
            "kind",
            "bit_rate",
            "sample_rate",
            "cloud_status",
            "location",
            "quality_score",
            "quality_reasons",
            "editable_playlist_count",
        ]
    )
    for group in groups:
        for item in sorted(group.tracks, key=lambda candidate: not candidate.is_recommended_master):
            track = item.track
            writer.writerow(
                [
                    group.group_id,
                    group.confidence,
                    "master" if item.is_recommended_master else "copy",
                    track.persistent_id or "",
                    track.name or "",
                    track.artist or "",
                    track.album or "",
                    track.kind or "",
                    track.bit_rate or "",
                    track.sample_rate or "",
                    track.cloud_status or "",
                    track.location or "",
                    item.quality.score,
                    "; ".join(item.quality.reasons),
                    len(editable_playlist_names(track.playlists)),
                ]
            )
    return output.getvalue()


def _track_has_warnings(item: DuplicateTrack) -> bool:
    return bool(item.track.warnings or item.track.location_error)


def _group_contains(group: DuplicateGroup, needle: str) -> bool:
    haystack = [
        group.group_id,
        group.confidence,
        group.reason,
        *(str(value) for value in group.key.values()),
    ]
    for item in group.tracks:
        track = item.track
        haystack.extend(
            [
                track.name or "",
                track.artist or "",
                track.album_artist or "",
                track.album or "",
                track.composer or "",
                track.genre or "",
                track.kind or "",
                track.cloud_status or "",
                track.location or "",
                track.comment or "",
            ]
        )
        haystack.extend(playlist.playlist_name for playlist in track.playlists)
    return needle in " ".join(haystack).casefold()


def _escape(value: str) -> str:
    return value.replace("|", "\\|")
