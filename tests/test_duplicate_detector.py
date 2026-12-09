import unittest
from pathlib import Path
from tempfile import NamedTemporaryFile

from music_deduper.duplicate_detector import find_duplicate_groups
from music_deduper.models import ScanReport
from test_scanner import make_track


def existing_file_path(suffix: str) -> str:
    handle = NamedTemporaryFile(suffix=suffix, delete=False)
    handle.close()
    return handle.name


class DuplicateDetectorTests(unittest.TestCase):
    def test_finds_same_album_duplicate_and_prefers_aac_over_mp3(self) -> None:
        aac = make_track("A", 1)
        aac.name = "Einstein On The Beach"
        aac.artist = "Counting Crows"
        aac.album = "Films About Ghosts"
        aac.duration = 234.1
        aac.kind = "Matched AAC audio file"
        aac.bit_rate = 256
        aac.sample_rate = 44100
        aac.location = existing_file_path(".m4a")

        mp3 = make_track("B", 2)
        mp3.name = "Einstein on the Beach"
        mp3.artist = "Counting Crows"
        mp3.album = "Films About Ghosts"
        mp3.duration = 234.4
        mp3.kind = "MPEG audio file"
        mp3.bit_rate = 256
        mp3.sample_rate = 44100
        mp3.location = existing_file_path(".mp3")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Counting Crows",
            tracks=[aac, mp3],
            playlists=[],
        )

        groups = find_duplicate_groups(report)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].confidence, "high")
        masters = [item.track.persistent_id for item in groups[0].tracks if item.is_recommended_master]
        self.assertEqual(masters, ["A"])

    def test_ignores_same_song_when_album_differs(self) -> None:
        track_one = make_track("A", 1)
        track_one.name = "Einstein On The Beach"
        track_one.artist = "Counting Crows"
        track_one.album = "Catapult [Disc 2]"
        track_one.duration = 234.1

        track_two = make_track("B", 2)
        track_two.name = "Einstein on the Beach"
        track_two.artist = "Counting Crows"
        track_two.album = "Films About Ghosts"
        track_two.duration = 234.4

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Counting Crows",
            tracks=[track_one, track_two],
            playlists=[],
        )

        self.assertEqual(find_duplicate_groups(report), [])

        groups = find_duplicate_groups(report, allow_different_albums=True)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].confidence, "cross-album-high")
        self.assertEqual(groups[0].key["album"], "<multiple>")
        self.assertIn("tracks are from different albums", groups[0].warnings)

    def test_trailing_number_rule_is_opt_in(self) -> None:
        track_one = make_track("A", 1)
        track_one.name = "Lesson 201 1"
        track_one.artist = "Radio Lingua Network"
        track_one.album = "Coffee Break French Season 2"
        track_one.duration = 1366.2
        track_one.kind = "MPEG audio file"
        track_one.bit_rate = 261
        track_one.sample_rate = 44100
        track_one.location = existing_file_path(".mp3")

        track_two = make_track("B", 2)
        track_two.name = "Lesson 201 2"
        track_two.artist = "Radio Lingua Network"
        track_two.album = "Coffee Break French Season 2"
        track_two.duration = 1366.4
        track_two.kind = "MPEG audio file"
        track_two.bit_rate = 261
        track_two.sample_rate = 44100
        track_two.location = existing_file_path(".mp3")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Radio Lingua Network",
            tracks=[track_one, track_two],
            playlists=[],
        )

        self.assertEqual(find_duplicate_groups(report), [])

        groups = find_duplicate_groups(report, allow_trailing_number_duplicates=True)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].confidence, "trailing-number")
        self.assertEqual(groups[0].key["name"], "lesson 201")

    def test_trailing_number_cross_album_requires_both_flags(self) -> None:
        track_one = make_track("A", 1)
        track_one.name = "Lesson 201 1"
        track_one.artist = "Radio Lingua Network"
        track_one.album = "Coffee Break French Season 2"
        track_one.duration = 1366.2

        track_two = make_track("B", 2)
        track_two.name = "Lesson 201 2"
        track_two.artist = "Radio Lingua Network"
        track_two.album = "Coffee Break French Season 2 Bonus"
        track_two.duration = 1366.4

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Radio Lingua Network",
            tracks=[track_one, track_two],
            playlists=[],
        )

        self.assertEqual(find_duplicate_groups(report, allow_trailing_number_duplicates=True), [])

        groups = find_duplicate_groups(
            report,
            allow_trailing_number_duplicates=True,
            allow_different_albums=True,
        )

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].confidence, "cross-album-trailing-number")
        self.assertEqual(groups[0].key["name"], "lesson 201")

    def test_master_preference_can_choose_cloud_or_local(self) -> None:
        local = make_track("A", 1)
        local.name = "Round Here"
        local.artist = "Counting Crows"
        local.album = "August And Everything After"
        local.duration = 330.0
        local.kind = "AAC audio file"
        local.bit_rate = 256
        local.sample_rate = 44100
        local.location = existing_file_path(".m4a")
        local.track_class = "fileTrack"

        cloud = make_track("B", 2)
        cloud.name = "Round Here"
        cloud.artist = "Counting Crows"
        cloud.album = "August And Everything After"
        cloud.duration = 330.0
        cloud.kind = "AAC audio file"
        cloud.bit_rate = 256
        cloud.sample_rate = 44100
        cloud.location = None
        cloud.track_class = "sharedTrack"
        cloud.cloud_status = "subscription"

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=1,
            playlist_count_reported=0,
            include_non_local=True,
            artist_filter="Counting Crows",
            tracks=[local, cloud],
            playlists=[],
        )

        local_groups = find_duplicate_groups(report, master_preference="local")
        cloud_groups = find_duplicate_groups(report, master_preference="cloud", verify_master_files=False)

        self.assertEqual(
            [item.track.persistent_id for item in local_groups[0].tracks if item.is_recommended_master],
            ["A"],
        )
        self.assertEqual(
            [item.track.persistent_id for item in cloud_groups[0].tracks if item.is_recommended_master],
            ["B"],
        )

    def test_missing_master_file_moves_selection_to_next_existing_candidate(self) -> None:
        lossless_missing = make_track("A", 1)
        lossless_missing.name = "Round Here"
        lossless_missing.artist = "Counting Crows"
        lossless_missing.album = "August And Everything After"
        lossless_missing.duration = 330.0
        lossless_missing.kind = "Apple Lossless audio file"
        lossless_missing.location = "/definitely/missing/Round Here.m4a"

        mp3_existing = make_track("B", 2)
        mp3_existing.name = "Round Here"
        mp3_existing.artist = "Counting Crows"
        mp3_existing.album = "August And Everything After"
        mp3_existing.duration = 330.0
        mp3_existing.kind = "MPEG audio file"
        mp3_existing.location = existing_file_path(".mp3")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Counting Crows",
            tracks=[lossless_missing, mp3_existing],
            playlists=[],
        )

        groups = find_duplicate_groups(report)

        self.assertEqual(
            [item.track.persistent_id for item in groups[0].tracks if item.is_recommended_master],
            ["B"],
        )
        self.assertTrue(Path(mp3_existing.location).is_file())
        self.assertIn("one or more local file paths does not exist on disk", groups[0].warnings)
        self.assertTrue(lossless_missing.warnings)

    def test_parenthetical_feature_markers_match_across_languages(self) -> None:
        con = make_track("A", 1)
        con.name = "Corazones (con Miguel Bosé)"
        con.artist = "Ana Torroja"
        con.album = "Sonrisa"
        con.duration = 245.0
        con.kind = "AAC audio file"
        con.location = existing_file_path(".m4a")

        feat = make_track("B", 2)
        feat.name = "Corazones (feat. Miguel Bosé)"
        feat.artist = "Ana Torroja"
        feat.album = "Sonrisa"
        feat.duration = 245.3
        feat.kind = "AAC audio file"
        feat.location = existing_file_path(".m4a")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Ana Torroja",
            tracks=[con, feat],
            playlists=[],
        )

        groups = find_duplicate_groups(report)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].key["name"], "corazones feat miguel bose")

    def test_title_matching_ignores_diacritics_track_prefixes_and_file_extensions(self) -> None:
        feat = make_track("A", 1)
        feat.name = "07 Corazones (feat. Miguel Bosé).mp3"
        feat.artist = "Ana Torroja"
        feat.album = "Sonrisa"
        feat.duration = 235.91099548339844
        feat.kind = "MPEG audio file"
        feat.location = existing_file_path(".mp3")

        con = make_track("B", 2)
        con.name = "1-07 Corazones (con Miguel Bose\u0301).mp3"
        con.artist = "Ana Torroja"
        con.album = "Sonrisa"
        con.duration = 235.38900756835938
        con.kind = "MPEG audio file"
        con.location = existing_file_path(".mp3")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Ana Torroja",
            tracks=[feat, con],
            playlists=[],
        )

        groups = find_duplicate_groups(report)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].confidence, "high")
        self.assertEqual(groups[0].key["name"], "corazones feat miguel bose")
        self.assertEqual(groups[0].key["duration_seconds"], "235-236")

    def test_default_duration_tolerance_allows_small_encoder_padding_differences(self) -> None:
        high_bitrate = make_track("A", 1)
        high_bitrate.name = "Veinte mariposas"
        high_bitrate.artist = "Ana Torroja"
        high_bitrate.album = "Esencial"
        high_bitrate.duration = 182.1510009765625
        high_bitrate.kind = "MPEG audio file"
        high_bitrate.bit_rate = 320
        high_bitrate.location = existing_file_path(".mp3")

        low_bitrate = make_track("B", 2)
        low_bitrate.name = "1-02 Veinte Mariposas"
        low_bitrate.artist = "Ana Torroja"
        low_bitrate.album = "Esencial"
        low_bitrate.duration = 184.18899536132812
        low_bitrate.kind = "MPEG audio file"
        low_bitrate.bit_rate = 192
        low_bitrate.location = existing_file_path(".mp3")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Ana Torroja",
            tracks=[high_bitrate, low_bitrate],
            playlists=[],
        )

        self.assertEqual(find_duplicate_groups(report, duration_tolerance=2), [])

        groups = find_duplicate_groups(report)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].key["name"], "veinte mariposas")
        self.assertEqual(groups[0].key["duration_seconds"], "182-184")

    def test_loose_title_matching_removes_parenthetical_qualifiers(self) -> None:
        plain = make_track("A", 1)
        plain.name = "No Me Canso"
        plain.artist = "Ana Torroja"
        plain.album = "Esencial"
        plain.duration = 275.20001220703125
        plain.kind = "MPEG audio file"
        plain.bit_rate = 192
        plain.location = existing_file_path(".mp3")

        versioned = make_track("B", 2)
        versioned.name = "No me canso (Inédito)"
        versioned.artist = "Ana Torroja"
        versioned.album = "Esencial"
        versioned.duration = 273.1619873046875
        versioned.kind = "MPEG audio file"
        versioned.bit_rate = 320
        versioned.location = existing_file_path(".mp3")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Ana Torroja",
            tracks=[plain, versioned],
            playlists=[],
        )

        self.assertEqual(find_duplicate_groups(report), [])

        groups = find_duplicate_groups(report, loose_title_matching=True)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].key["name"], "no me canso")

    def test_leading_track_and_disc_prefixes_are_ignored_in_titles(self) -> None:
        track_number = make_track("A", 1)
        track_number.name = "02 Veinte mariposas"
        track_number.artist = "Ana Torroja"
        track_number.album = "Sonrisa"
        track_number.duration = 235.0
        track_number.kind = "AAC audio file"
        track_number.location = existing_file_path(".m4a")

        disc_track_number = make_track("B", 2)
        disc_track_number.name = "1-02 Veinte Mariposas"
        disc_track_number.artist = "Ana Torroja"
        disc_track_number.album = "Sonrisa"
        disc_track_number.duration = 235.2
        disc_track_number.kind = "AAC audio file"
        disc_track_number.location = existing_file_path(".m4a")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Ana Torroja",
            tracks=[track_number, disc_track_number],
            playlists=[],
        )

        groups = find_duplicate_groups(report)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].key["name"], "veinte mariposas")

    def test_plain_non_padded_numeric_titles_are_not_stripped(self) -> None:
        number_title = make_track("A", 1)
        number_title.name = "99 Luftballons"
        number_title.artist = "Nena"
        number_title.album = "Nena"
        number_title.duration = 235.0
        number_title.location = existing_file_path(".mp3")

        plain_title = make_track("B", 2)
        plain_title.name = "Luftballons"
        plain_title.artist = "Nena"
        plain_title.album = "Nena"
        plain_title.duration = 235.0
        plain_title.location = existing_file_path(".mp3")

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Nena",
            tracks=[number_title, plain_title],
            playlists=[],
        )

        self.assertEqual(find_duplicate_groups(report), [])

    def test_no_master_selected_when_no_candidate_file_exists(self) -> None:
        track_one = make_track("A", 1)
        track_one.name = "Round Here"
        track_one.artist = "Counting Crows"
        track_one.album = "August And Everything After"
        track_one.duration = 330.0
        track_one.location = "/definitely/missing/one.m4a"

        track_two = make_track("B", 2)
        track_two.name = "Round Here"
        track_two.artist = "Counting Crows"
        track_two.album = "August And Everything After"
        track_two.duration = 330.0
        track_two.location = "/definitely/missing/two.mp3"

        report = ScanReport(
            generated_at="scan-time",
            music_app_version="1.6.5",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter="Counting Crows",
            tracks=[track_one, track_two],
            playlists=[],
        )

        groups = find_duplicate_groups(report)

        self.assertEqual([item for item in groups[0].tracks if item.is_recommended_master], [])
        self.assertIn("no master selected because no candidate file could be verified on disk", groups[0].warnings)


if __name__ == "__main__":
    unittest.main()
