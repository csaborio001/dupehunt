from __future__ import annotations

from collections import defaultdict
from typing import Callable, Iterable

from .models import PlaylistMembership, ScanReport, ScanWarning, Track, utc_now_iso
from .music_client import MusicClient
from .playlist_rules import is_playlist_folder


ProgressCallback = Callable[[str], None]


class Scanner:
    def __init__(self, client: MusicClient, progress: ProgressCallback | None = None) -> None:
        self.client = client
        self.progress = progress

    def scan(
        self,
        *,
        track_batch_size: int = 500,
        playlist_batch_size: int = 25,
        limit: int | None = None,
        playlist_limit: int | None = None,
        include_playlists: bool = True,
        include_playlist_track_ids: bool = True,
        include_non_local: bool = False,
        artist: str | None = None,
    ) -> ScanReport:
        warnings: list[ScanWarning] = []
        music_version = self._safe("music.version", self.client.version, warnings)
        total_tracks = self._safe("music.track_count", self.client.track_count, warnings) or 0
        local_tracks = self._safe("music.local_track_count", self.client.local_track_count, warnings)
        total_playlists = self._safe("music.playlist_count", self.client.playlist_count, warnings) or 0
        source_track_count = total_tracks if include_non_local else int(local_tracks or 0)
        target_tracks = min(source_track_count, limit) if limit is not None else source_track_count

        tracks: list[Track] = []
        artist_filter = artist.strip() if artist else None
        if artist_filter:
            scope = "tracks" if include_non_local else "local file tracks"
            self._emit(f"Searching {scope} for artist: {artist_filter}")
            try:
                tracks.extend(
                    self.client.fetch_tracks_by_artist(
                        artist_filter,
                        limit=limit,
                        include_non_local=include_non_local,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                warnings.append(ScanWarning(scope="artist_search", item_id=artist_filter, message=str(exc)))
        else:
            for start in range(0, target_tracks, track_batch_size):
                batch_limit = min(track_batch_size, target_tracks - start)
                scope = "tracks" if include_non_local else "local file tracks"
                self._emit(f"Scanning {scope} {start + 1}-{start + batch_limit} of {target_tracks}")
                try:
                    tracks.extend(
                        self.client.fetch_track_batch(
                            start,
                            batch_limit,
                            include_non_local=include_non_local,
                        )
                    )
                except Exception as exc:  # noqa: BLE001 - scan should continue after batch errors
                    warnings.append(ScanWarning(scope="track_batch", item_id=start, message=str(exc)))

        playlists = []
        if include_playlists:
            target_playlists = min(total_playlists, playlist_limit) if playlist_limit is not None else total_playlists
            for start in range(0, target_playlists, playlist_batch_size):
                batch_limit = min(playlist_batch_size, target_playlists - start)
                self._emit(f"Scanning playlists {start + 1}-{start + batch_limit} of {target_playlists}")
                try:
                    playlists.extend(
                        self.client.fetch_playlist_batch(
                            start,
                            batch_limit,
                            include_track_ids=include_playlist_track_ids,
                        )
                    )
                except Exception as exc:  # noqa: BLE001
                    warnings.append(ScanWarning(scope="playlist_batch", item_id=start, message=str(exc)))

        self._attach_memberships(tracks, playlists)
        return ScanReport(
            generated_at=utc_now_iso(),
            music_app_version=music_version,
            track_count_reported=total_tracks,
            local_track_count_reported=local_tracks if isinstance(local_tracks, int) else None,
            playlist_count_reported=total_playlists,
            include_non_local=include_non_local,
            artist_filter=artist_filter,
            tracks=tracks,
            playlists=playlists,
            warnings=warnings,
        )

    def _safe(self, scope: str, func: Callable[[], object], warnings: list[ScanWarning]) -> object | None:
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            warnings.append(ScanWarning(scope=scope, message=str(exc)))
            return None

    def _emit(self, message: str) -> None:
        if self.progress:
            self.progress(message)

    @staticmethod
    def _attach_memberships(tracks: Iterable[Track], playlists: Iterable) -> None:
        by_persistent_id: dict[str, list[PlaylistMembership]] = defaultdict(list)
        by_database_id: dict[int, list[PlaylistMembership]] = defaultdict(list)

        for playlist in playlists:
            if is_playlist_folder(playlist):
                continue
            membership = PlaylistMembership(
                playlist_persistent_id=playlist.persistent_id or "",
                playlist_id=playlist.object_id,
                playlist_name=playlist.name or "",
                playlist_class=playlist.playlist_class,
                special_kind=playlist.special_kind,
                smart=playlist.smart,
            )
            for persistent_id in playlist.track_persistent_ids:
                by_persistent_id[persistent_id].append(membership)
            for database_id in playlist.track_database_ids:
                by_database_id[database_id].append(membership)

        for track in tracks:
            memberships = []
            seen = set()
            candidates = []
            if track.persistent_id:
                candidates.extend(by_persistent_id.get(track.persistent_id, []))
            if track.database_id is not None:
                candidates.extend(by_database_id.get(track.database_id, []))
            for membership in candidates:
                key = (membership.playlist_persistent_id, membership.playlist_id, membership.playlist_name)
                if key not in seen:
                    memberships.append(membership)
                    seen.add(key)
            track.playlists = memberships
