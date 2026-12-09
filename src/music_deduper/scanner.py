from __future__ import annotations

from collections import defaultdict
from typing import Callable, Iterable

from .models import Playlist, PlaylistMembership, ScanReport, ScanWarning, Track, utc_now_iso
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
        playlist: str | None = None,
        playlist_against_library: bool = False,
        playlist_cache: ScanReport | None = None,
        playlist_cache_source: str | None = None,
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
        playlist_filter = playlist.strip() if playlist else None
        scoped_playlist: Playlist | None = None
        playlist_seed_persistent_ids: list[str] = []
        playlist_seed_database_ids: list[int] = []
        if playlist_filter:
            scope = "tracks" if include_non_local else "local file tracks"
            self._emit(f"Scanning {scope} from playlist: {playlist_filter}")
            try:
                scoped_playlist, playlist_tracks, playlist_warnings = self.client.fetch_tracks_by_playlist(
                    playlist_filter,
                    limit=limit,
                    include_non_local=include_non_local,
                )
                playlist_seed_persistent_ids = [track.persistent_id for track in playlist_tracks if track.persistent_id]
                playlist_seed_database_ids = [
                    int(track.database_id) for track in playlist_tracks if track.database_id is not None
                ]
                if playlist_against_library:
                    target_tracks = source_track_count
                    self._emit(f"Scanning library for duplicates of playlist tracks: {target_tracks} tracks")
                    tracks.extend(
                        self._scan_library_tracks(
                            target_tracks=target_tracks,
                            track_batch_size=track_batch_size,
                            include_non_local=include_non_local,
                            warnings=warnings,
                        )
                    )
                else:
                    tracks.extend(playlist_tracks)
                warnings.extend(playlist_warnings)
            except Exception as exc:  # noqa: BLE001
                warnings.append(ScanWarning(scope="playlist_search", item_id=playlist_filter, message=str(exc)))
        elif artist_filter:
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
            tracks.extend(
                self._scan_library_tracks(
                    target_tracks=target_tracks,
                    track_batch_size=track_batch_size,
                    include_non_local=include_non_local,
                    warnings=warnings,
                )
            )

        playlists: list[Playlist] = []
        if include_playlists:
            if playlist_cache:
                playlists = playlist_cache.playlists
                source = playlist_cache_source or "<scan report>"
                self._emit(f"Using cached playlist memberships from {source}")
                warnings.append(
                    ScanWarning(
                        scope="playlist_cache",
                        item_id=source,
                        message="playlist memberships were reused from a previous scan",
                    )
                )
            elif scoped_playlist:
                playlists = [scoped_playlist]
            elif playlist_filter:
                playlists = []
            else:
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
            playlist_filter=playlist_filter,
            tracks=tracks,
            playlists=playlists,
            playlist_seed_persistent_ids=playlist_seed_persistent_ids,
            playlist_seed_database_ids=playlist_seed_database_ids,
            playlist_cache_source=playlist_cache_source if playlist_cache else None,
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

    def _scan_library_tracks(
        self,
        *,
        target_tracks: int,
        track_batch_size: int,
        include_non_local: bool,
        warnings: list[ScanWarning],
    ) -> list[Track]:
        tracks: list[Track] = []
        for start in range(0, target_tracks, track_batch_size):
            batch_limit = min(track_batch_size, target_tracks - start)
            scope = "tracks" if include_non_local else "local file tracks"
            self._emit(f"Scanning {scope} {start + 1}-{start + batch_limit} of {target_tracks}")
            try:
                tracks.extend(self._fetch_track_batch_with_split(start, batch_limit, include_non_local=include_non_local))
            except Exception as exc:  # noqa: BLE001 - scan should continue after batch errors
                warnings.append(ScanWarning(scope="track_batch", item_id=start, message=str(exc)))
        return tracks

    def _fetch_track_batch_with_split(
        self,
        start: int,
        limit: int,
        *,
        include_non_local: bool,
    ) -> list[Track]:
        try:
            return self.client.fetch_track_batch(
                start,
                limit,
                include_non_local=include_non_local,
            )
        except Exception:
            if limit <= 1:
                raise
            midpoint = limit // 2
            self._emit(
                f"Retrying slow track batch {start + 1}-{start + limit} as smaller chunks"
            )
            return (
                self._fetch_track_batch_with_split(
                    start,
                    midpoint,
                    include_non_local=include_non_local,
                )
                + self._fetch_track_batch_with_split(
                    start + midpoint,
                    limit - midpoint,
                    include_non_local=include_non_local,
                )
            )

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
