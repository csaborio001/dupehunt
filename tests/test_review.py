import unittest

from music_deduper.models import (
    DuplicateGroup,
    DuplicateReport,
    DuplicateTrack,
    PlaylistMembership,
    QualityAssessment,
)
from music_deduper.review import ReviewFilters, render_review, select_duplicate_groups
from test_scanner import make_track


def make_duplicate_report() -> DuplicateReport:
    master = make_track("A", 1)
    master.name = "Lesson 201 2"
    master.album = "Coffee Break French Season 2"
    master.kind = "MPEG audio file"
    master.bit_rate = 261
    master.sample_rate = 44100
    master.location = "/music/Lesson 201 2.mp3"

    copy = make_track("B", 2)
    copy.name = "Lesson 201 1"
    copy.album = "Coffee Break French Season 2"
    copy.kind = "MPEG audio file"
    copy.bit_rate = 261
    copy.sample_rate = 44100
    copy.location = "/music/Lesson 201 1.mp3"

    return DuplicateReport(
        generated_at="now",
        source_scan="scan.json",
        scan_generated_at="then",
        artist_filter="Radio Lingua Network",
        include_non_local=False,
        allow_trailing_number_duplicates=True,
        allow_different_albums=False,
        master_preference="local",
        groups=[
            DuplicateGroup(
                group_id="trailing-number-1",
                confidence="trailing-number",
                reason="same title after removing a trailing number",
                key={
                    "name": "lesson 201",
                    "artist": "radio lingua network",
                    "album": "coffee break french season 2",
                    "duration_seconds": "1366",
                },
                tracks=[
                    DuplicateTrack(
                        track=master,
                        quality=QualityAssessment(
                            score=100,
                            format_family="mp3",
                            lossless=False,
                            reasons=["MP3/MPEG lossy format"],
                        ),
                        is_recommended_master=True,
                    ),
                    DuplicateTrack(
                        track=copy,
                        quality=QualityAssessment(
                            score=90,
                            format_family="mp3",
                            lossless=False,
                            reasons=["MP3/MPEG lossy format"],
                        ),
                    ),
                ],
            )
        ],
    )


class ReviewTests(unittest.TestCase):
    def test_render_text_review(self) -> None:
        output = render_review(make_duplicate_report())

        self.assertIn("Dupe Hunt Duplicate Review", output)
        self.assertIn("Group 1/1: lesson 201", output)
        self.assertIn("MASTER: Lesson 201 2", output)
        self.assertIn("COPY: Lesson 201 1", output)

    def test_render_markdown_review(self) -> None:
        output = render_review(make_duplicate_report(), output_format="markdown")

        self.assertIn("# Dupe Hunt Duplicate Review", output)
        self.assertIn("| MASTER | Lesson 201 2 |", output)

    def test_missing_group_filter_lists_available_ids(self) -> None:
        output = render_review(make_duplicate_report(), group_id="missing")

        self.assertIn("No groups matched", output)
        self.assertIn("trailing-number-1", output)

    def test_duplicate_report_from_mapping(self) -> None:
        report = make_duplicate_report()
        data = {
            "generated_at": report.generated_at,
            "source_scan": report.source_scan,
            "scan_generated_at": report.scan_generated_at,
            "artist_filter": report.artist_filter,
            "include_non_local": report.include_non_local,
            "allow_trailing_number_duplicates": report.allow_trailing_number_duplicates,
            "allow_different_albums": report.allow_different_albums,
            "master_preference": report.master_preference,
            "groups": [
                {
                    "group_id": "trailing-number-1",
                    "confidence": "trailing-number",
                    "reason": "same title",
                    "key": {"name": "lesson 201"},
                    "tracks": [
                        {
                            "track": {"persistent_id": "A", "name": "Lesson 201 2"},
                            "quality": {"score": 100, "format_family": "mp3", "lossless": False},
                            "is_recommended_master": True,
                        }
                    ],
                    "warnings": [],
                }
            ],
            "warnings": [],
        }

        loaded = DuplicateReport.from_mapping(data)

        self.assertEqual(loaded.groups[0].tracks[0].track.name, "Lesson 201 2")
        self.assertTrue(loaded.groups[0].tracks[0].is_recommended_master)

    def test_filters_by_confidence_search_and_limit(self) -> None:
        report = make_duplicate_report()
        second = DuplicateGroup(
            group_id="cross-album-high-2",
            confidence="cross-album-high",
            reason="same name, artist, and duration; different source albums",
            key={"name": "round here", "artist": "counting crows", "album": "<multiple>"},
            tracks=[
                DuplicateTrack(
                    track=make_track("C", 3),
                    quality=QualityAssessment(score=1, format_family="aac", lossless=False),
                )
            ],
        )
        second.tracks[0].track.name = "Round Here"
        report.groups.append(second)

        groups = select_duplicate_groups(
            report,
            ReviewFilters(confidences=["cross-album-high"], search="round", limit=1),
        )

        self.assertEqual([group.group_id for group in groups], ["cross-album-high-2"])

    def test_filters_by_playlist_missing_location_and_cloud(self) -> None:
        report = make_duplicate_report()
        cloud_track = report.groups[0].tracks[1].track
        cloud_track.location = None
        cloud_track.track_class = "sharedTrack"
        cloud_track.cloud_status = "subscription"
        cloud_track.playlists = [
            PlaylistMembership(
                playlist_persistent_id="P1",
                playlist_id=1,
                playlist_name="French",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            )
        ]

        groups = select_duplicate_groups(
            report,
            ReviewFilters(has_playlists=True, missing_location=True, cloud=True),
        )

        self.assertEqual([group.group_id for group in groups], ["trailing-number-1"])

    def test_render_csv_review(self) -> None:
        output = render_review(make_duplicate_report(), output_format="csv")

        self.assertIn("group_id,confidence,role,persistent_id", output)
        self.assertIn("trailing-number-1,trailing-number,master,A", output)


if __name__ == "__main__":
    unittest.main()
