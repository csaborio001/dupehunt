from __future__ import annotations

from collections.abc import Callable

from .models import DuplicateGroup, DuplicateTrack, PlaylistMembership, Track
from .playlist_rules import editable_playlist_names, is_editable_user_playlist


InputFunc = Callable[[str], str]
OutputFunc = Callable[[str], None]
COMMAND_HELP = "Commands: [a]ccept, [r]eject, [s]kip, [d]etails, [p]laylists, [m]etadata, [q]uit, [?] help"


def collect_group_decisions(
    groups: list[DuplicateGroup],
    *,
    input_func: InputFunc = input,
    output_func: OutputFunc = print,
) -> tuple[list[str], list[str], bool]:
    accepted: list[str] = []
    rejected: list[str] = []
    quit_early = False

    if not groups:
        output_func("No duplicate groups to review.")
        return accepted, rejected, quit_early

    output_func("")
    output_func("Interactive duplicate review")
    output_func("Safety: read-only; decisions are written to a separate report.")
    output_func(COMMAND_HELP)

    for index, group in enumerate(groups, start=1):
        output_func("")
        output_func(render_hunt_group(group, index, len(groups), detailed=False))
        while True:
            response = input_func("Decision? [a/r/s/d/p/m/q/?] ").strip().casefold()
            if response in {"a", "accept"}:
                accepted.append(group.group_id)
                output_func(f"Accepted {group.group_id}.")
                break
            if response in {"r", "reject"}:
                rejected.append(group.group_id)
                output_func(f"Rejected {group.group_id}.")
                break
            if response in {"s", "skip", ""}:
                output_func(f"Skipped {group.group_id}; it will remain unresolved.")
                break
            if response in {"d", "details"}:
                output_func(render_hunt_group(group, index, len(groups), detailed=True))
                continue
            if response in {"p", "playlists"}:
                output_func(render_playlist_comparison(group))
                continue
            if response in {"m", "metadata"}:
                output_func(render_metadata_comparison(group))
                continue
            if response in {"?", "help"}:
                output_func(COMMAND_HELP)
                continue
            if response in {"q", "quit"}:
                quit_early = True
                output_func("Stopping review; remaining groups will stay unresolved.")
                return accepted, rejected, quit_early
            output_func("Commands: accept, reject, skip, details, playlists, metadata, quit.")

    return accepted, rejected, quit_early


def render_hunt_group(
    group: DuplicateGroup,
    index: int,
    total: int,
    *,
    detailed: bool = False,
) -> str:
    lines = [
        f"Group {index}/{total}: {group.group_id}",
        f"Confidence: {group.confidence}",
        f"Name: {group.key.get('name') or '<unknown>'}",
        f"Artist: {group.key.get('artist') or '<unknown>'}",
        f"Album: {group.key.get('album') or '<unknown>'}",
        f"Duration key: {group.key.get('duration_seconds') or '<unknown>'}",
        f"Reason: {group.reason}",
    ]
    albums = group.key.get("albums")
    if isinstance(albums, list) and albums:
        lines.append(f"Albums in group: {', '.join(str(album) for album in albums)}")
    if group.warnings:
        lines.extend(f"Warning: {warning}" for warning in group.warnings)

    lines.append("Copies:")
    for item in sorted(group.tracks, key=lambda candidate: not candidate.is_recommended_master):
        lines.extend(_render_track(item, detailed=detailed))
    return "\n".join(lines)


def render_playlist_comparison(group: DuplicateGroup) -> str:
    master_item = _master_item(group)
    if master_item is None:
        return "Playlist comparison\nNo recommended master was selected."

    master = master_item.track
    master_playlists = _playlist_map(
        [playlist for playlist in master.playlists if is_editable_user_playlist(playlist)]
    )
    copy_playlists: dict[tuple[str, int | None, str], list[str]] = {}
    for item in group.tracks:
        if item is master_item:
            continue
        copy_id = item.track.persistent_id or "<missing>"
        for playlist in item.track.playlists:
            if not is_editable_user_playlist(playlist):
                continue
            copy_playlists.setdefault(_playlist_key(playlist), []).append(copy_id)

    missing = {
        key: copy_ids
        for key, copy_ids in copy_playlists.items()
        if key not in master_playlists
    }

    lines = [
        "Playlist comparison",
        f"Master: {master.name or '<unknown>'} [{master.persistent_id or '<missing>'}]",
        "Master editable playlists:",
        *_playlist_lines(master_playlists),
        "Copy editable playlists not already on master:",
    ]
    if missing:
        for key, copy_ids in sorted(missing.items(), key=lambda item: item[0][2]):
            lines.append(f"- {key[2]}: from copies {', '.join(sorted(set(copy_ids)))}")
    else:
        lines.append("- none needed from captured editable playlist memberships")
    return "\n".join(lines)


def render_metadata_comparison(group: DuplicateGroup) -> str:
    master_item = _master_item(group)
    if master_item is None:
        return "Metadata comparison\nNo recommended master was selected."

    master = master_item.track
    lines = [
        "Metadata comparison",
        f"Master: {_metadata_track_label(master)}",
    ]
    for item in group.tracks:
        if item is master_item:
            continue
        track = item.track
        lines.append(f"Copy: {_metadata_track_label(track)}")
        preservation = _metadata_preservation_lines(master, track)
        if preservation:
            lines.extend(f"- preserve later: {line}" for line in preservation)
        else:
            lines.append("- no stronger metadata found on this copy")
    return "\n".join(lines)


def _render_track(item: DuplicateTrack, *, detailed: bool) -> list[str]:
    track = item.track
    role = "MASTER" if item.is_recommended_master else "COPY"
    playlists = editable_playlist_names(track.playlists)
    lines = [
        f"- {role}: {track.name or '<unknown>'}",
        f"  persistent ID: {track.persistent_id or '<missing>'}",
        f"  album: {track.album or '<missing>'}",
        f"  kind: {track.kind or '<missing>'}; bit rate: {track.bit_rate or '<missing>'}; sample rate: {track.sample_rate or '<missing>'}",
        f"  quality: {item.quality.score} ({', '.join(item.quality.reasons)})",
    ]
    if detailed:
        lines.extend(
            [
                f"  track class: {track.track_class or '<missing>'}; cloud status: {track.cloud_status or '<missing>'}",
                f"  editable playlists: {', '.join(playlists) if playlists else '<none captured>'}",
                f"  play count: {track.played_count or 0}; skip count: {track.skipped_count or 0}; rating: {track.rating or 0}",
                f"  favorite: {track.favorited}; comments: {track.comment or '<none>'}",
                f"  location: {track.location or '<missing>'}",
            ]
        )
    return lines


def _master_item(group: DuplicateGroup) -> DuplicateTrack | None:
    return next((item for item in group.tracks if item.is_recommended_master), None)


def _playlist_key(playlist: PlaylistMembership) -> tuple[str, int | None, str]:
    return (playlist.playlist_persistent_id, playlist.playlist_id, playlist.playlist_name)


def _playlist_map(playlists: list[PlaylistMembership]) -> dict[tuple[str, int | None, str], PlaylistMembership]:
    return {_playlist_key(playlist): playlist for playlist in playlists}


def _playlist_lines(playlists: dict[tuple[str, int | None, str], PlaylistMembership]) -> list[str]:
    if not playlists:
        return ["- <none captured>"]
    return [f"- {playlist.playlist_name}" for playlist in sorted(playlists.values(), key=lambda item: item.playlist_name)]


def _metadata_track_label(track: Track) -> str:
    return (
        f"{track.name or '<unknown>'} [{track.persistent_id or '<missing>'}] "
        f"plays={track.played_count or 0}; skips={track.skipped_count or 0}; "
        f"rating={track.rating or 0}; favorite={track.favorited}; "
        f"comment={track.comment or '<none>'}"
    )


def _metadata_preservation_lines(master: Track, copy: Track) -> list[str]:
    lines = []
    if int(copy.played_count or 0) > int(master.played_count or 0):
        lines.append(f"play count {copy.played_count} beats master {master.played_count or 0}")
    if int(copy.skipped_count or 0) > int(master.skipped_count or 0):
        lines.append(f"skip count {copy.skipped_count} beats master {master.skipped_count or 0}")
    if int(copy.rating or 0) > int(master.rating or 0):
        lines.append(f"rating {copy.rating} beats master {master.rating or 0}")
    if copy.favorited and not master.favorited:
        lines.append("favorite/loved status")
    if (copy.comment or "").strip() and (copy.comment or "") != (master.comment or ""):
        lines.append("distinct comment")
    return lines
