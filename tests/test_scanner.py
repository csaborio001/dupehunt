import unittest

from music_deduper.models import Playlist, Track
from music_deduper.scanner import Scanner


def make_track(persistent_id: str, database_id: int) -> Track:
    return Track(
        persistent_id=persistent_id,
        database_id=database_id,
        object_id=None,
        index=None,
        track_class=None,
        name=None,
        artist=None,
        album=None,
        album_artist=None,
        composer=None,
        genre=None,
        year=None,
        track_number=None,
        track_count=None,
        disc_number=None,
        disc_count=None,
        duration=None,
        time=None,
        bit_rate=None,
        sample_rate=None,
        size=None,
        media_kind=None,
        kind=None,
        cloud_status=None,
        location=None,
        date_added=None,
        modification_date=None,
        release_date=None,
        played_count=None,
        played_date=None,
        skipped_count=None,
        skipped_date=None,
        rating=None,
        rating_kind=None,
        favorited=None,
        disliked=None,
        album_rating=None,
        album_rating_kind=None,
        album_favorited=None,
        album_disliked=None,
        comment=None,
        compilation=None,
        bpm=None,
        grouping=None,
        work=None,
        movement=None,
        movement_number=None,
        movement_count=None,
        sort_name=None,
        sort_artist=None,
        sort_album=None,
        sort_album_artist=None,
        sort_composer=None,
        purchaser_account=None,
        purchaser_name=None,
        downloader_account=None,
        downloader_name=None,
    )


def make_track_with_artist(persistent_id: str, database_id: int, artist: str, album_artist: str | None = None) -> Track:
    track = make_track(persistent_id, database_id)
    track.artist = artist
    track.album_artist = album_artist
    return track


class ScannerTests(unittest.TestCase):
    def test_attach_memberships_deduplicates_persistent_and_database_matches(self) -> None:
        track = make_track("T1", 10)
        playlist = Playlist(
            persistent_id="P1",
            object_id=100,
            index=1,
            name="Favorites",
            playlist_class="userPlaylist",
            special_kind="none",
            visible=True,
            smart=False,
            genius=False,
            shared=False,
            duration=None,
            size=None,
            time=None,
            track_count=1,
            track_persistent_ids=["T1"],
            track_database_ids=[10],
        )

        Scanner._attach_memberships([track], [playlist])

        self.assertEqual(len(track.playlists), 1)
        self.assertEqual(track.playlists[0].playlist_name, "Favorites")

    def test_attach_memberships_ignores_playlist_folders(self) -> None:
        track = make_track("T1", 10)
        folder = Playlist(
            persistent_id="P1",
            object_id=100,
            index=1,
            name="80s",
            playlist_class="folderPlaylist",
            special_kind="folder",
            visible=True,
            smart=True,
            genius=False,
            shared=False,
            duration=None,
            size=None,
            time=None,
            track_count=1,
            track_persistent_ids=["T1"],
            track_database_ids=[],
        )
        child_playlist = Playlist(
            persistent_id="P2",
            object_id=101,
            index=2,
            name="80's Drinks",
            playlist_class="userPlaylist",
            special_kind="none",
            visible=True,
            smart=False,
            genius=False,
            shared=False,
            duration=None,
            size=None,
            time=None,
            track_count=1,
            track_persistent_ids=["T1"],
            track_database_ids=[],
        )

        Scanner._attach_memberships([track], [folder, child_playlist])

        self.assertEqual([playlist.playlist_name for playlist in track.playlists], ["80's Drinks"])

    def test_scan_defaults_to_local_file_tracks(self) -> None:
        class FakeClient:
            def version(self) -> str:
                return "test"

            def track_count(self) -> int:
                return 10

            def local_track_count(self) -> int:
                return 2

            def playlist_count(self) -> int:
                return 0

            def fetch_track_batch(self, start: int, limit: int, *, include_non_local: bool = False) -> list[Track]:
                self.last_include_non_local = include_non_local
                return [make_track(f"T{start + i}", start + i) for i in range(limit)]

        client = FakeClient()
        report = Scanner(client).scan(include_playlists=False)

        self.assertFalse(client.last_include_non_local)
        self.assertFalse(report.include_non_local)
        self.assertEqual(report.track_count_reported, 10)
        self.assertEqual(report.local_track_count_reported, 2)
        self.assertEqual(report.scanned_track_count, 2)

    def test_scan_artist_filter_matches_artist_or_album_artist_case_insensitively(self) -> None:
        class FakeClient:
            def version(self) -> str:
                return "test"

            def track_count(self) -> int:
                return 3

            def local_track_count(self) -> int:
                return 3

            def playlist_count(self) -> int:
                return 0

            def fetch_track_batch(self, start: int, limit: int, *, include_non_local: bool = False) -> list[Track]:
                return [
                    make_track_with_artist("T1", 1, "Counting Crows"),
                    make_track_with_artist("T2", 2, "Adam Duritz", "Counting Crows"),
                    make_track_with_artist("T3", 3, "The Wallflowers"),
                ][start : start + limit]

            def fetch_tracks_by_artist(
                self,
                artist: str,
                *,
                limit: int | None = None,
                include_non_local: bool = False,
            ) -> list[Track]:
                self.last_artist = artist
                self.last_include_non_local = include_non_local
                tracks = [
                    make_track_with_artist("T1", 1, "Counting Crows"),
                    make_track_with_artist("T2", 2, "Adam Duritz", "Counting Crows"),
                ]
                return tracks if limit is None else tracks[:limit]

        client = FakeClient()
        report = Scanner(client).scan(include_playlists=False, artist="counting crows")

        self.assertEqual(client.last_artist, "counting crows")
        self.assertFalse(client.last_include_non_local)
        self.assertEqual(report.artist_filter, "counting crows")
        self.assertEqual([track.persistent_id for track in report.tracks], ["T1", "T2"])

    def test_scan_can_reuse_cached_playlist_memberships(self) -> None:
        class FakeClient:
            playlist_fetches = 0

            def version(self) -> str:
                return "test"

            def track_count(self) -> int:
                return 1

            def local_track_count(self) -> int:
                return 1

            def playlist_count(self) -> int:
                return 10

            def fetch_track_batch(self, start: int, limit: int, *, include_non_local: bool = False) -> list[Track]:
                return [make_track("T1", 1)]

            def fetch_playlist_batch(
                self,
                start: int,
                limit: int,
                *,
                include_track_ids: bool = True,
            ) -> list[Playlist]:
                self.playlist_fetches += 1
                return []

        playlist = Playlist(
            persistent_id="P1",
            object_id=100,
            index=1,
            name="Road Trip",
            playlist_class="userPlaylist",
            special_kind="none",
            visible=True,
            smart=False,
            genius=False,
            shared=False,
            duration=None,
            size=None,
            time=None,
            track_count=1,
            track_persistent_ids=["T1"],
            track_database_ids=[],
        )
        cache = Scanner(FakeClient()).scan(include_playlists=False)
        cache.playlists = [playlist]

        client = FakeClient()
        report = Scanner(client).scan(playlist_cache=cache, playlist_cache_source="cached_scan.json")

        self.assertEqual(client.playlist_fetches, 0)
        self.assertEqual(report.playlist_cache_source, "cached_scan.json")
        self.assertEqual(report.scanned_playlist_count, 1)
        self.assertEqual([membership.playlist_name for membership in report.tracks[0].playlists], ["Road Trip"])
        self.assertEqual(report.warnings[-1].scope, "playlist_cache")

    def test_scan_can_scope_tracks_to_named_playlist(self) -> None:
        class FakeClient:
            playlist_fetches = 0

            def version(self) -> str:
                return "test"

            def track_count(self) -> int:
                return 99

            def local_track_count(self) -> int:
                return 50

            def playlist_count(self) -> int:
                return 3

            def fetch_tracks_by_playlist(
                self,
                playlist_name: str,
                *,
                limit: int | None = None,
                include_non_local: bool = False,
            ):
                self.last_playlist_name = playlist_name
                self.last_include_non_local = include_non_local
                track = make_track("T1", 1)
                playlist = Playlist(
                    persistent_id="P1",
                    object_id=100,
                    index=1,
                    name=playlist_name,
                    playlist_class="userPlaylist",
                    special_kind="none",
                    visible=True,
                    smart=False,
                    genius=False,
                    shared=False,
                    duration=None,
                    size=None,
                    time=None,
                    track_count=1,
                    track_persistent_ids=["T1"],
                    track_database_ids=[],
                )
                return playlist, [track], []

            def fetch_playlist_batch(
                self,
                start: int,
                limit: int,
                *,
                include_track_ids: bool = True,
            ) -> list[Playlist]:
                self.playlist_fetches += 1
                return []

        client = FakeClient()
        report = Scanner(client).scan(playlist="80's Drinks", include_non_local=True)

        self.assertEqual(client.last_playlist_name, "80's Drinks")
        self.assertTrue(client.last_include_non_local)
        self.assertEqual(client.playlist_fetches, 0)
        self.assertEqual(report.playlist_filter, "80's Drinks")
        self.assertEqual([track.persistent_id for track in report.tracks], ["T1"])
        self.assertEqual([membership.playlist_name for membership in report.tracks[0].playlists], ["80's Drinks"])

    def test_failed_playlist_scope_does_not_fall_back_to_full_playlist_scan(self) -> None:
        class FakeClient:
            playlist_fetches = 0

            def version(self) -> str:
                return "test"

            def track_count(self) -> int:
                return 99

            def local_track_count(self) -> int:
                return 50

            def playlist_count(self) -> int:
                return 3

            def fetch_tracks_by_playlist(
                self,
                playlist_name: str,
                *,
                limit: int | None = None,
                include_non_local: bool = False,
            ):
                raise RuntimeError("playlist fetch timed out")

            def fetch_playlist_batch(
                self,
                start: int,
                limit: int,
                *,
                include_track_ids: bool = True,
            ) -> list[Playlist]:
                self.playlist_fetches += 1
                return []

        client = FakeClient()
        report = Scanner(client).scan(playlist="Mellow Drama")

        self.assertEqual(client.playlist_fetches, 0)
        self.assertEqual(report.playlist_filter, "Mellow Drama")
        self.assertEqual(report.scanned_track_count, 0)
        self.assertEqual(report.scanned_playlist_count, 0)
        self.assertEqual(report.warnings[0].scope, "playlist_search")

    def test_playlist_against_library_uses_playlist_tracks_as_seeds_and_scans_library(self) -> None:
        class FakeClient:
            def version(self) -> str:
                return "test"

            def track_count(self) -> int:
                return 3

            def local_track_count(self) -> int:
                return 3

            def playlist_count(self) -> int:
                return 1

            def fetch_tracks_by_playlist(
                self,
                playlist_name: str,
                *,
                limit: int | None = None,
                include_non_local: bool = False,
            ):
                self.playlist_limit = limit
                playlist_track = make_track("T1", 1)
                playlist = Playlist(
                    persistent_id="P1",
                    object_id=100,
                    index=1,
                    name=playlist_name,
                    playlist_class="userPlaylist",
                    special_kind="none",
                    visible=True,
                    smart=False,
                    genius=False,
                    shared=False,
                    duration=None,
                    size=None,
                    time=None,
                    track_count=1,
                    track_persistent_ids=["T1"],
                    track_database_ids=[1],
                )
                return playlist, [playlist_track], []

            def fetch_track_batch(self, start: int, limit: int, *, include_non_local: bool = False) -> list[Track]:
                return [make_track(f"T{start + i + 1}", start + i + 1) for i in range(limit)]

            def fetch_playlist_batch(
                self,
                start: int,
                limit: int,
                *,
                include_track_ids: bool = True,
            ) -> list[Playlist]:
                return []

        client = FakeClient()
        report = Scanner(client).scan(playlist="Road Trip", playlist_against_library=True, limit=1)

        self.assertEqual(client.playlist_limit, 1)
        self.assertEqual(report.scanned_track_count, 3)
        self.assertEqual(report.playlist_seed_persistent_ids, ["T1"])
        self.assertEqual(report.playlist_seed_database_ids, [1])
        self.assertEqual([track.persistent_id for track in report.tracks], ["T1", "T2", "T3"])

    def test_scan_splits_failed_track_batches_into_smaller_retries(self) -> None:
        class FakeClient:
            def __init__(self) -> None:
                self.calls = []

            def version(self) -> str:
                return "test"

            def track_count(self) -> int:
                return 4

            def local_track_count(self) -> int:
                return 4

            def playlist_count(self) -> int:
                return 0

            def fetch_track_batch(self, start: int, limit: int, *, include_non_local: bool = False) -> list[Track]:
                self.calls.append((start, limit))
                if start == 0 and limit == 4:
                    raise RuntimeError("batch timed out")
                return [make_track(f"T{start + i + 1}", start + i + 1) for i in range(limit)]

        client = FakeClient()
        report = Scanner(client).scan(track_batch_size=4, include_playlists=False)

        self.assertEqual([track.persistent_id for track in report.tracks], ["T1", "T2", "T3", "T4"])
        self.assertEqual(client.calls, [(0, 4), (0, 2), (2, 2)])
        self.assertEqual(report.warnings, [])


if __name__ == "__main__":
    unittest.main()
