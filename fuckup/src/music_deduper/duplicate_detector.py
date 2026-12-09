from __future__ import annotations

import re
from collections import defaultdict
from typing import Callable

from .models import DuplicateGroup, DuplicateTrack, ScanReport, Track
from .quality import assess_quality


ANY_ALBUM = "<any-album>"


def find_duplicate_groups(
    report: ScanReport,
    duration_tolerance: int = 2,
    allow_trailing_number_duplicates: bool = False,
    master_preference: str = "local",
    allow_different_albums: bool = False,
) -> list[DuplicateGroup]:
    candidates: list[DuplicateGroup] = []
    high_key = _high_cross_album_key if allow_different_albums else _high_key
    candidates.extend(
        _groups_for_strategy(
            report.tracks,
            "high",
            "same name, artist, album, and duration"
            if not allow_different_albums
            else "same name, artist, and duration; albums may differ",
            high_key,
            master_preference,
            allow_different_albums=allow_different_albums,
        )
    )
    if allow_trailing_number_duplicates:
        trailing_key = _trailing_number_cross_album_key if allow_different_albums else _trailing_number_key
        candidates.extend(
            _groups_for_strategy(
                report.tracks,
                "trailing-number",
                "same title after removing a trailing number, artist, album, and duration"
                if not allow_different_albums
                else "same title after removing a trailing number, artist, and duration; albums may differ",
                trailing_key,
                master_preference,
                allow_different_albums=allow_different_albums,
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
        _choose_master(group)
        chosen.append(group)
        used_track_ids.update(ids)
    return chosen


def _groups_for_strategy(
    tracks: list[Track],
    confidence: str,
    reason: str,
    key_func: Callable[[Track], tuple[str, ...]],
    master_preference: str,
    allow_different_albums: bool = False,
) -> list[DuplicateGroup]:
    buckets: dict[tuple[str, ...], list[Track]] = defaultdict(list)
    for track in tracks:
        key = key_func(track)
        if all(key):
            buckets[key].append(track)

    groups = []
    group_number = 1
    for key, grouped_tracks in sorted(buckets.items()):
        if len(grouped_tracks) < 2:
            continue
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
                warnings=_group_warnings(grouped_tracks),
            )
        )
        group_number += 1
    return groups


def _choose_master(group: DuplicateGroup) -> None:
    best = max(
        group.tracks,
        key=lambda item: (
            item.quality.score,
            int(item.track.played_count or 0),
            int(item.track.rating or 0),
            item.track.date_added or "",
            item.track.persistent_id or "",
        ),
    )
    best.is_recommended_master = True


def _high_key(track: Track) -> tuple[str, str, str, str]:
    return (_norm(track.name), _artist_key(track), _norm(track.album), _duration_key(track))


def _high_cross_album_key(track: Track) -> tuple[str, str, str, str]:
    return (_norm(track.name), _artist_key(track), ANY_ALBUM, _duration_key(track))


def _trailing_number_key(track: Track) -> tuple[str, str, str, str]:
    name = _norm(track.name)
    stem = re.sub(r"\s+\d+$", "", name).strip()
    if not stem or stem == name:
        return ("", "", "", "")
    return (stem, _artist_key(track), _norm(track.album), _duration_key(track))


def _trailing_number_cross_album_key(track: Track) -> tuple[str, str, str, str]:
    name = _norm(track.name)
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


def _group_warnings(tracks: list[Track]) -> list[str]:
    warnings = []
    if any(not track.location for track in tracks):
        warnings.append("one or more local file tracks has no readable file path")
    if any(track.warnings or track.location_error for track in tracks):
        warnings.append("one or more tracks has scan warnings")
    if _album_count(tracks) > 1:
        warnings.append("tracks are from different albums")
    return warnings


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


def _norm(value: str | None) -> str:
    if not value:
        return ""
    value = value.casefold()
    value = re.sub(r"\s+", " ", value).strip()
    value = re.sub(r"[^\w\s]", "", value)
    return value
