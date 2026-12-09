from __future__ import annotations

from .models import PlaylistMembership


def is_playlist_folder(playlist) -> bool:
    playlist_class = (playlist.playlist_class or "").casefold()
    special_kind = (playlist.special_kind or "").casefold()
    return playlist_class == "folderplaylist" or special_kind == "folder"


def is_editable_user_playlist(playlist: PlaylistMembership) -> bool:
    playlist_class = (playlist.playlist_class or "").casefold()
    special_kind = (playlist.special_kind or "").casefold()
    return playlist_class == "userplaylist" and not playlist.smart and special_kind in {"", "none"}


def editable_playlist_names(playlists: list[PlaylistMembership]) -> list[str]:
    return sorted(
        {
            playlist.playlist_name
            for playlist in playlists
            if playlist.playlist_name and is_editable_user_playlist(playlist)
        }
    )
