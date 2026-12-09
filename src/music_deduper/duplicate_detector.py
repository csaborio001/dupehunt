from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Callable

from .models import DuplicateGroup, DuplicateTrack, ScanReport, Track
from .quality import assess_quality


ANY_ALBUM = "<any-album>"


def find_duplicate_groups(
    report: ScanReport,
    duration_tolerance: int = 3,
    allow_trailing_number_duplicates: bool = False,
    master_preference: str = "local",
    allow_different_albums: bool = False,
    loose_title_matching: bool = False,
    verify_master_files: bool = True,
) -> list[DuplicateGroup]:
    candidates: list[DuplicateGroup] = []
    high_key = (
        (lambda track: _high_cross_album_key(track, loose_title_matching=loose_title_matching))
        if allow_different_albums
        else (lambda track: _high_key(track, loose_title_matching=loose_title_matching))
    )
    candidates.extend(
        _groups_for_strategy(
            report.tracks,
            "high",
            "same name, artist, album, and duration"
            if not allow_different_albums
            else "same name, artist, and duration; albums may differ",
            high_key,
            master_preference,
            duration_tolerance=duration_tolerance,
            allow_different_albums=allow_different_albums,
            verify_master_files=verify_master_files,
        )
    )
    if allow_trailing_number_duplicates:
        trailing_key = (
            (lambda track: _trailing_number_cross_album_key(track, loose_title_matching=loose_title_matching))
            if allow_different_albums
            else (lambda track: _trailing_number_key(track, loose_title_matching=loose_title_matching))
        )
        candidates.extend(
            _groups_for_strategy(
                report.tracks,
                "trailing-number",
                "same title after removing a trailing number, artist, album, and duration"
                if not allow_different_albums
                else "same title after removing a trailing number, artist, and duration; albums may differ",
                trailing_key,
                master_preference,
                duration_tolerance=duration_tolerance,
                allow_different_albums=allow_different_albums,
                verify_master_files=verify_master_files,
            )
        )

    chosen: list[DuplicateGroup] = []
    used_track_ids: set[str] = set()
    for group in sorted(candidates, key=_group_sort_key):
        ids = {_track_identity(item.track) for item in group.tracks}
        if ids & used_track_ids:
            continue
        if not _durations_close([item.track for item in group.tracks], duration_tolerance):
            continue
        _choose_master(group, verify_master_files=verify_master_files)
        chosen.append(group)
        used_track_ids.update(ids)
    return chosen


def _groups_for_strategy(
    tracks: list[Track],
    confidence: str,
    reason: str,
    key_func: Callable[[Track], tuple[str, ...]],
    master_preference: str,
    duration_tolerance: int,
    allow_different_albums: bool = False,
    verify_master_files: bool = True,
) -> list[DuplicateGroup]:
    buckets: dict[tuple[str, ...], list[Track]] = defaultdict(list)
    for track in tracks:
        key = key_func(track)
        base_key = key[:-1]
        if all(base_key) and key[-1]:
            buckets[base_key].append(track)

    groups = []
    group_number = 1
    for base_key, bucket_tracks in sorted(buckets.items()):
        for grouped_tracks in _duration_clusters(bucket_tracks, duration_tolerance):
            key = (*base_key, _duration_display_key(grouped_tracks))
            duplicate_tracks = [
                DuplicateTrack(track=track, quality=assess_quality(track, master_preference=master_preference))
                for track in grouped_tracks
            ]
            actual_confidence = confidence
            actual_reason = reason
            if allow_different_albums and _album_count(grouped_tracks) > 1:
                actual_confidence = f"cross-album-{confidence}"
                actual_reason = f"{reason}; different source albums"
            groups.append(
                DuplicateGroup(
                    group_id=f"{actual_confidence}-{group_number}",
                    confidence=actual_confidence,
                    reason=actual_reason,
                    key=_key_mapping(key, grouped_tracks),
                    tracks=duplicate_tracks,
                    warnings=_group_warnings(grouped_tracks, verify_master_files=verify_master_files),
                )
            )
            group_number += 1

    return groups


def _duration_clusters(tracks: list[Track], tolerance: int) -> list[list[Track]]:
    if len(tracks) < 2:
        return []
    sorted_tracks = sorted(tracks, key=lambda track: _duration_value(track) or 0.0)
    clusters: list[list[Track]] = []
    seen: set[frozenset[str]] = set()
    for index, track in enumerate(sorted_tracks):
        start = _duration_value(track)
        if start is None:
            continue
        cluster = [
            candidate
            for candidate in sorted_tracks[index:]
            if _duration_value(candidate) is not None and (_duration_value(candidate) or 0.0) - start <= tolerance
        ]
        if len(cluster) < 2:
            continue
        identities = frozenset(_track_identity(candidate) for candidate in cluster)
        if identities in seen:
            continue
        seen.add(identities)
        clusters.append(cluster)
    return clusters


def _choose_master(group: DuplicateGroup, *, verify_master_files: bool = True) -> None:
    eligible = group.tracks
    if verify_master_files:
        verified = [(item, _track_file_exists(item.track)) for item in group.tracks]
        eligible = [item for item, exists in verified if exists]
        missing = [item.track for item, exists in verified if not exists]
        for track in missing:
            _add_track_warning(track, "master_file_verification", "local file path does not exist on disk")
        if missing:
            group.warnings.append("one or more candidates were not eligible as master because the local file was not verified on disk")
        if not eligible:
            group.warnings.append("no master selected because no candidate file could be verified on disk")
            return

    best = max(eligible, key=_master_sort_key)
    best.is_recommended_master = True


def _high_key(track: Track, *, loose_title_matching: bool = False) -> tuple[str, str, str, str]:
    return (
        _title_norm(track.name, loose=loose_title_matching),
        _artist_key(track),
        _norm(track.album),
        _duration_key(track),
    )


def _high_cross_album_key(track: Track, *, loose_title_matching: bool = False) -> tuple[str, str, str, str]:
    return (
        _title_norm(track.name, loose=loose_title_matching),
        _artist_key(track),
        ANY_ALBUM,
        _duration_key(track),
    )


def _trailing_number_key(track: Track, *, loose_title_matching: bool = False) -> tuple[str, str, str, str]:
    name = _title_norm(track.name, loose=loose_title_matching)
    stem = re.sub(r"\s+\d+$", "", name).strip()
    if not stem or stem == name:
        return ("", "", "", "")
    return (stem, _artist_key(track), _norm(track.album), _duration_key(track))


def _trailing_number_cross_album_key(track: Track, *, loose_title_matching: bool = False) -> tuple[str, str, str, str]:
    name = _title_norm(track.name, loose=loose_title_matching)
    stem = re.sub(r"\s+\d+$", "", name).strip()
    if not stem or stem == name:
        return ("", "", "", "")
    return (stem, _artist_key(track), ANY_ALBUM, _duration_key(track))


def _key_mapping(key: tuple[str, ...], tracks: list[Track]) -> dict[str, object]:
    albums = sorted({_display_album(track) for track in tracks if _display_album(track)})
    album = key[2]
    if album == ANY_ALBUM:
        album = "<multiple>" if len(albums) > 1 else (albums[0] if albums else "<unknown>")
    return {
        "name": key[0],
        "artist": key[1],
        "album": album,
        "albums": albums,
        "duration_seconds": key[3],
    }


def _group_sort_key(group: DuplicateGroup) -> tuple[int, str]:
    confidence_rank = {"high": 0, "cross-album-high": 1, "trailing-number": 2, "cross-album-trailing-number": 3}
    return (confidence_rank.get(group.confidence, 9), group.key.get("name", ""))


def _master_sort_key(item: DuplicateTrack) -> tuple[int, int, int, str, str]:
    return (
        item.quality.score,
        int(item.track.played_count or 0),
        int(item.track.rating or 0),
        item.track.date_added or "",
        item.track.persistent_id or "",
    )


def _group_warnings(tracks: list[Track], *, verify_master_files: bool = True) -> list[str]:
    warnings = []
    if any(not track.location for track in tracks):
        warnings.append("one or more local file tracks has no readable file path")
    if any(track.warnings or track.location_error for track in tracks):
        warnings.append("one or more tracks has scan warnings")
    if _album_count(tracks) > 1:
        warnings.append("tracks are from different albums")
    if verify_master_files and any(track.location and not _track_file_exists(track) for track in tracks):
        warnings.append("one or more local file paths does not exist on disk")
    return warnings


def _track_file_exists(track: Track) -> bool:
    if not track.location:
        return False
    try:
        return Path(track.location).is_file()
    except OSError:
        return False


def _add_track_warning(track: Track, scope: str, message: str) -> None:
    from .models import ScanWarning

    if any(warning.scope == scope and warning.message == message for warning in track.warnings):
        return
    track.warnings.append(ScanWarning(scope=scope, message=message))


def _album_count(tracks: list[Track]) -> int:
    return len({_norm(track.album) for track in tracks if _norm(track.album)})


def _display_album(track: Track) -> str:
    return track.album or "<missing>"


def _durations_close(tracks: list[Track], tolerance: int) -> bool:
    durations = [float(track.duration) for track in tracks if track.duration is not None]
    return len(durations) == len(tracks) and max(durations) - min(durations) <= tolerance


def _track_identity(track: Track) -> str:
    return track.persistent_id or str(track.database_id or track.object_id or id(track))


def _artist_key(track: Track) -> str:
    return _norm(track.album_artist) or _norm(track.artist)


def _duration_key(track: Track) -> str:
    if track.duration is None:
        return ""
    return str(round(float(track.duration)))


def _duration_value(track: Track) -> float | None:
    if track.duration is None:
        return None
    return float(track.duration)


def _duration_display_key(tracks: list[Track]) -> str:
    rounded = sorted({round(float(track.duration)) for track in tracks if track.duration is not None})
    if not rounded:
        return ""
    if len(rounded) == 1:
        return str(rounded[0])
    return f"{rounded[0]}-{rounded[-1]}"


def _title_norm(value: str | None, *, loose: bool = False) -> str:
    if not value:
        return ""
    normalized = value.casefold()
    normalized = _strip_audio_extension(normalized)
    normalized = _strip_leading_track_prefix(normalized)
    if loose:
        normalized = _strip_parenthetical_qualifiers(normalized)
    normalized = re.sub(
        r"[\(\[\{]\s*(?:feat(?:uring)?\.?|ft\.?|with|con)\s+([^\)\]\}]+)[\)\]\}]",
        r" feat \1 ",
        normalized,
    )
    normalized = re.sub(r"\b(?:feat(?:uring)?\.?|ft\.?)\b", "feat", normalized)
    return _norm(normalized)


def _strip_audio_extension(value: str) -> str:
    return re.sub(r"\.(?:aac|aif|aiff|alac|flac|m4a|m4p|mp3|wav)\s*$", "", value)


def _strip_parenthetical_qualifiers(value: str) -> str:
    return re.sub(r"\s*[\(\[\{][^\)\]\}]+[\)\]\}]\s*", " ", value).strip()


def _strip_leading_track_prefix(value: str) -> str:
    value = re.sub(r"^\s*\d{1,2}\s*[-_]\s*\d{1,2}\s+", "", value)
    value = re.sub(r"^\s*0\d\s*(?:[-_.]\s*)?", "", value)
    return value


def _strip_diacritics(value: str) -> str:
    return "".join(
        character for character in unicodedata.normalize("NFKD", value) if not unicodedata.combining(character)
    )


def _norm(value: str | None) -> str:
    if not value:
        return ""
    value = _strip_diacritics(value.casefold())
    value = re.sub(r"\s+", " ", value).strip()
    value = re.sub(r"[^\w\s]", "", value)
    return value
