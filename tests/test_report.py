import unittest

from music_deduper.models import Playlist, PlaylistMembership, ScanReport, Track
from music_deduper.report import build_summary


class ReportTests(unittest.TestCase):
    def test_summary_includes_safety_and_counts(self) -> None:
        report = ScanReport(
            generated_at="2026-09-04T00:00:00+00:00",
            music_app_version="1.6.5",
            track_count_reported=1,
            local_track_count_reported=1,
            playlist_count_reported=1,
            include_non_local=False,
            artist_filter=None,
            tracks=[
                Track(
                    persistent_id="ABC",
                    database_id=1,
                    object_id=2,
                    index=1,
                    track_class="fileTrack",
                    name="Song",
                    artist="Artist",
                    album="Album",
                    album_artist=None,
                    composer=None,
                    genre=None,
                    year=None,
                    track_number=None,
                    track_count=None,
                    disc_number=None,
                    disc_count=None,
                    duration=123.0,
                    time="2:03",
                    bit_rate=256,
                    sample_rate=44100,
                    size=100,
                    media_kind="song",
                    kind="AAC audio file",
                    cloud_status="matched",
                    location="/tmp/song.m4a",
                    date_added=None,
                    modification_date=None,
                    release_date=None,
                    played_count=0,
                    played_date=None,
                    skipped_count=0,
                    skipped_date=None,
                    rating=0,
                    rating_kind="computed",
                    favorited=False,
                    disliked=False,
                    album_rating=0,
                    album_rating_kind="computed",
                    album_favorited=False,
                    album_disliked=False,
                    comment=None,
                    compilation=False,
                    bpm=0,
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
            ],
            playlists=[
                Playlist(
                    persistent_id="PL",
                    object_id=3,
                    index=1,
                    name="Library",
                    playlist_class="libraryPlaylist",
                    special_kind="Library",
                    visible=False,
                    smart=None,
                    genius=None,
                    shared=None,
                    duration=123,
                    size=100,
                    time="2:03",
                    track_count=1,
                )
            ],
        )

        summary = build_summary(report)

        self.assertIn("Tracks scanned: 1", summary)
        self.assertIn("No deletion, modification", summary)
        self.assertIn("- fileTrack: 1", summary)

    def test_scan_report_from_mapping_restores_track_playlists(self) -> None:
        report = ScanReport.from_mapping(
            {
                "generated_at": "scan-time",
                "music_app_version": "1.6.5",
                "track_count_reported": 1,
                "local_track_count_reported": 1,
                "playlist_count_reported": 1,
                "include_non_local": False,
                "artist_filter": "Artist",
                "tracks": [
                    {
                        "persistent_id": "T1",
                        "database_id": 1,
                        "playlists": [
                            {
                                "playlist_persistent_id": "P1",
                                "playlist_id": 10,
                                "playlist_name": "Favorites",
                            }
                        ],
                    }
                ],
                "playlists": [],
                "warnings": [],
            }
        )

        self.assertEqual(len(report.tracks[0].playlists), 1)
        self.assertIsInstance(report.tracks[0].playlists[0], PlaylistMembership)
        self.assertEqual(report.tracks[0].playlists[0].playlist_name, "Favorites")


if __name__ == "__main__":
    unittest.main()
