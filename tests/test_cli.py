import json
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from music_deduper.cli import (
    build_parser,
    clean_report_history,
    filter_groups_to_playlist_seed,
    filter_scan_report_staged_tracks,
    find_latest_playlist_cache,
    scan_from_library_cache,
    validate_library_cache,
    main,
    load_playlist_cache_for_run,
    playlist_cache_has_complete_memberships,
)
from music_deduper.models import DuplicateGroup, DuplicateTrack, Playlist, QualityAssessment, ScanReport, ScanWarning
from music_deduper.state import DupeHuntState, StagedTrackRecord, write_state
from test_scanner import make_track


class CliTests(unittest.TestCase):
    def test_accept_all_respects_limit_without_prompting_or_writes(self) -> None:
        from test_review import make_duplicate_report
        from music_deduper.cli import hunt_command
        for limit in (0, 1):
            with self.subTest(limit=limit), TemporaryDirectory() as directory:
                args = build_parser().parse_args([
                    "hunt", "--accept-all", "--non-interactive", "--review-limit", str(limit),
                    "--apply-playlists", "--stage-review", "--output-dir", directory,
                ])
                scan = ScanReport.from_mapping(json.loads(_scan_json(playlists=[])))
                with patch("music_deduper.cli.load_playlist_cache_for_run", return_value=(None, None)), \
                     patch("music_deduper.cli.scan_for_duplicate_detection", return_value=scan), \
                     patch("music_deduper.cli.build_duplicate_report_from_scan", return_value=make_duplicate_report()), \
                     patch("music_deduper.cli.collect_group_decisions") as prompt, \
                     patch("music_deduper.cli.MusicClient") as client:
                    self.assertEqual(hunt_command(args), 0)
                    prompt.assert_not_called()
                    client.return_value.add_track_to_playlist.assert_not_called()
                    client.return_value.add_track_to_named_playlist.assert_not_called()
                decision = json.loads(next(Path(directory).glob("duplicate_decisions_*.json")).read_text())
                self.assertEqual(len(decision["decisions"]), limit)
                for item in decision["decisions"]:
                    self.assertEqual(item["decision"], "accept")
                    self.assertIn("--accept-all", item["note"])

    def test_incomplete_cache_override_requires_readable_playlist_data(self) -> None:
        with TemporaryDirectory() as directory:
            candidate = Path(directory) / "music_scan_bad.json"
            candidate.write_text(_scan_json(playlists=[{
                "persistent_id": "P1", "name": "Broken playlist", "track_count": None,
                "warnings": [{"message": "Can't get object"}],
            }]))
            messages = []
            self.assertIsNone(find_latest_playlist_cache(Path(directory)))
            self.assertEqual(find_latest_playlist_cache(Path(directory), allow_incomplete=True,
                                                       progress=messages.append), candidate)
            self.assertIn("explicit override", messages[0])
            self.assertIn("Broken playlist", "\n".join(messages))
            candidate.write_text(_scan_json(playlists=[]))
            self.assertIsNone(find_latest_playlist_cache(Path(directory), allow_incomplete=True))
            candidate.write_text("invalid json")
            self.assertIsNone(find_latest_playlist_cache(Path(directory), allow_incomplete=True))

    def test_review_playlist_errors_do_not_invalidate_cache(self) -> None:
        from music_deduper.playlist_rules import is_editable_user_playlist
        from music_deduper.models import PlaylistMembership
        for name in ("DupeHunt Review", "DupeHunt Review - Shared File - Keep File", "DupeHunt Review - Ed Sheeran Batch 1"):
            report = ScanReport.from_mapping(json.loads(_scan_json(playlists=[{
                "persistent_id": "P1", "name": name, "track_count": None,
                "warnings": [{"message": "Can't get object"}],
            }])))
            self.assertTrue(playlist_cache_has_complete_memberships(report))
            self.assertFalse(is_editable_user_playlist(PlaylistMembership(
                playlist_persistent_id="P1", playlist_id=1, playlist_name=name,
                playlist_class="userPlaylist", smart=False, special_kind="none")))

    def test_rejected_cache_reports_problematic_playlist_and_error(self) -> None:
        with TemporaryDirectory() as directory:
            candidate = Path(directory) / "music_scan_bad.json"
            candidate.write_text(_scan_json(playlists=[{
                "persistent_id": "BROKEN", "name": "Orphaned 80s", "track_count": None,
                "warnings": [{"message": "Error: Can't get object."}],
            }, {
                "persistent_id": "PARTIAL", "name": "Partial playlist", "track_count": 10,
                "track_persistent_ids": ["T1"],
            }]))
            messages = []
            self.assertIsNone(find_latest_playlist_cache(Path(directory), progress=messages.append))
            output = "\n".join(messages)
            self.assertIn(str(candidate), output)
            self.assertIn("Orphaned 80s", output)
            self.assertIn("Error: Can't get object.", output)
            self.assertIn("track count is unknown", output)
            self.assertIn("Partial playlist", output)
            self.assertIn("only 1 of 10", output)

    def test_unreadable_cache_reports_parse_error(self) -> None:
        with TemporaryDirectory() as directory:
            candidate = Path(directory) / "music_scan_bad.json"
            candidate.write_text("not json")
            messages = []
            self.assertIsNone(find_latest_playlist_cache(Path(directory), progress=messages.append))
            self.assertIn("cannot read scan report", messages[0])

    def test_latest_playlist_cache_opt_in_with_apply(self) -> None:
        with TemporaryDirectory() as directory:
            candidate = Path(directory) / "music_scan_20260915_120000.json"
            candidate.write_text(_scan_json(playlists=[{
                "persistent_id": "P1", "name": "Road Trip", "track_count": 0,
                "track_persistent_ids": [], "track_database_ids": [],
            }]))
            args = build_parser().parse_args([
                "hunt", "--artist", "Quarterflash", "--apply", "--apply-playlists",
                "--use-latest-playlist-cache", "--output-dir", directory,
            ])
            messages = []
            report, source = load_playlist_cache_for_run(args, messages.append, allow_auto=True)
            self.assertEqual(source, str(candidate))
            self.assertEqual(len(report.playlists), 1)
            self.assertIn("age:", messages[0])

    def test_latest_playlist_cache_missing_falls_back_to_live(self) -> None:
        with TemporaryDirectory() as directory:
            args = build_parser().parse_args([
                "hunt", "--use-latest-playlist-cache", "--apply", "--output-dir", directory,
            ])
            messages = []
            self.assertEqual(load_playlist_cache_for_run(args, messages.append, allow_auto=True), (None, None))
            self.assertIn("collecting live", messages[0])
            args.library_cache = Path("library.json")
            with self.assertRaisesRegex(ValueError, "No eligible playlist cache"):
                load_playlist_cache_for_run(args, messages.append, allow_auto=True)

    def test_latest_playlist_cache_conflicts(self) -> None:
        for flag in (["--playlist-cache", "scan.json"], ["--no-auto-playlist-cache"],
                     ["--skip-playlists"], ["--playlist-metadata-only"]):
            with self.subTest(flag=flag), self.assertRaises(SystemExit):
                main(["hunt", "--use-latest-playlist-cache", *flag])

    def test_write_enabled_artist_hunt_does_not_auto_reuse_playlist_cache(self) -> None:
        args = build_parser().parse_args([
            "hunt", "--artist", "Quarterflash", "--include-cloud",
            "--apply-playlists", "--stage-review", "--apply",
        ])
        messages = []
        self.assertEqual(load_playlist_cache_for_run(args, messages.append, allow_auto=True), (None, None))
        self.assertIn("live playlist memberships", messages[0])

    def test_incomplete_and_metadata_only_playlist_caches_are_rejected(self) -> None:
        report = ScanReport.from_mapping(json.loads(_scan_json(playlists=[{
            "persistent_id": "P1", "name": "One playlist", "track_count": 1,
            "track_persistent_ids": ["T1"], "track_database_ids": [],
        }])))
        report.playlist_count_reported = 455
        self.assertFalse(playlist_cache_has_complete_memberships(report))
        report.playlist_count_reported = 1
        self.assertTrue(playlist_cache_has_complete_memberships(report))
        report.playlists[0].track_persistent_ids = []
        self.assertFalse(playlist_cache_has_complete_memberships(report))

    def test_hunt_accepts_end_to_end_playlist_options(self) -> None:
        parser = build_parser()

        args = parser.parse_args(
            [
                "hunt",
                "--artist",
                "Quarterflash",
                "--allow-different-albums",
                "--include-cloud",
                "--apply-playlists",
                "--stage-review",
                "--apply",
            ]
        )

        self.assertEqual(args.command, "hunt")
        self.assertEqual(args.artist, "Quarterflash")
        self.assertTrue(args.apply_playlists)
        self.assertTrue(args.stage_review)
        self.assertTrue(args.apply)
        self.assertEqual(args.playlist_name, "DupeHunt Review")
        self.assertEqual(args.duration_tolerance, 3)

    def test_duplicates_accepts_loose_title_matching(self) -> None:
        parser = build_parser()

        args = parser.parse_args(["duplicates", "--artist", "Ana Torroja", "--loose-title-matching"])

        self.assertEqual(args.command, "duplicates")
        self.assertTrue(args.loose_title_matching)

    def test_hunt_accepts_playlist_cache(self) -> None:
        parser = build_parser()

        args = parser.parse_args(["hunt", "--playlist-cache", "reports/music_scan_cached.json"])

        self.assertEqual(args.command, "hunt")
        self.assertEqual(args.playlist_cache, Path("reports/music_scan_cached.json"))

    def test_hunt_can_disable_automatic_playlist_cache(self) -> None:
        parser = build_parser()

        args = parser.parse_args(["hunt", "--no-auto-playlist-cache"])

        self.assertFalse(args.auto_playlist_cache)

    def test_hunt_accepts_playlist_scope(self) -> None:
        parser = build_parser()

        args = parser.parse_args(["hunt", "--playlist", "80's Drinks"])

        self.assertEqual(args.command, "hunt")
        self.assertEqual(args.playlist, "80's Drinks")

    def test_hunt_accepts_library_cache_and_exclude_staged(self) -> None:
        parser = build_parser()

        args = parser.parse_args(
            [
                "hunt",
                "--playlist",
                "Mellow Drama",
                "--library-cache",
                "cache/music_scan_full.json",
                "--exclude-staged",
            ]
        )

        self.assertEqual(args.library_cache, Path("cache/music_scan_full.json"))
        self.assertTrue(args.exclude_staged)
        self.assertEqual(args.state_file, Path("reports/dupe_hunt_state.json"))

    def test_hunt_accepts_partial_library_cache_override(self) -> None:
        parser = build_parser()

        args = parser.parse_args(["hunt", "--library-cache", "cache/music_scan_full.json", "--allow-partial-library-cache"])

        self.assertTrue(args.allow_partial_library_cache)

    def test_hunt_rejects_apply_playlists_when_playlists_are_skipped(self) -> None:
        with self.assertRaises(SystemExit):
            main(["hunt", "--apply-playlists", "--skip-playlists"])

    def test_playlist_cache_cannot_be_combined_with_skip_playlists(self) -> None:
        with self.assertRaises(SystemExit):
            main(["hunt", "--playlist-cache", "reports/music_scan_cached.json", "--skip-playlists"])

    def test_playlist_scope_cannot_be_combined_with_artist_scope(self) -> None:
        with self.assertRaises(SystemExit):
            main(["hunt", "--playlist", "80's Drinks", "--artist", "Counting Crows"])

    def test_duplicates_rejects_input_with_library_cache(self) -> None:
        with self.assertRaises(SystemExit):
            main(["duplicates", "--input", "reports/music_scan.json", "--library-cache", "cache/music_scan.json"])

    def test_clean_report_history_removes_only_generated_reports(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            generated = [
                output_dir / "music_scan_20260904_120000.json",
                output_dir / "duplicate_candidates_20260904_120000_summary.txt",
                output_dir / "review_stage_20260904_120000.json",
            ]
            preserved = [
                output_dir / ".gitkeep",
                output_dir / "notes.txt",
                output_dir / "music_scan_manual_notes.txt",
            ]
            for path in generated + preserved:
                path.write_text("x", encoding="utf-8")

            removed_count = clean_report_history(output_dir)

            self.assertEqual(removed_count, len(generated))
            self.assertTrue(all(not path.exists() for path in generated))
            self.assertTrue(all(path.exists() for path in preserved))

    def test_clean_report_history_preserves_selected_cache(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            cache = output_dir / "music_scan_20260906_120000.json"
            generated = output_dir / "duplicate_candidates_20260906_120000.json"
            cache.write_text("cache", encoding="utf-8")
            generated.write_text("generated", encoding="utf-8")

            removed_count = clean_report_history(output_dir, preserve_paths={cache.resolve()})

            self.assertEqual(removed_count, 1)
            self.assertTrue(cache.exists())
            self.assertFalse(generated.exists())

    def test_find_latest_playlist_cache_uses_newest_scan_with_playlists(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            empty = output_dir / "music_scan_20260906_110000.json"
            usable = output_dir / "music_scan_20260906_120000.json"
            empty.write_text(_scan_json(playlists=[]), encoding="utf-8")
            usable.write_text(
                _scan_json(
                    playlists=[
                        {
                            "persistent_id": "P1",
                            "object_id": 1,
                            "index": 1,
                            "name": "Road Trip",
                            "playlist_class": "userPlaylist",
                            "special_kind": "none",
                            "visible": True,
                            "smart": False,
                            "genius": False,
                            "shared": False,
                            "duration": None,
                            "size": None,
                            "time": None,
                            "track_count": 0,
                            "track_persistent_ids": [],
                            "track_database_ids": [],
                            "warnings": [],
                        }
                    ]
                ),
                encoding="utf-8",
            )

            self.assertEqual(find_latest_playlist_cache(output_dir), usable)

    def test_filter_groups_to_playlist_seed_keeps_only_groups_with_seed_tracks(self) -> None:
        seed = make_track("T1", 1)
        outside_match = make_track("T2", 2)
        unrelated_one = make_track("T3", 3)
        unrelated_two = make_track("T4", 4)
        report = ScanReport(
            generated_at="now",
            music_app_version="test",
            track_count_reported=4,
            local_track_count_reported=4,
            playlist_count_reported=1,
            include_non_local=False,
            artist_filter=None,
            tracks=[seed, outside_match, unrelated_one, unrelated_two],
            playlists=[],
            playlist_filter="Road Trip",
            playlist_seed_persistent_ids=["T1"],
        )
        kept = DuplicateGroup(
            group_id="high-1",
            confidence="high",
            reason="same name",
            key={},
            tracks=[_duplicate_track(seed), _duplicate_track(outside_match)],
        )
        dropped = DuplicateGroup(
            group_id="high-2",
            confidence="high",
            reason="same name",
            key={},
            tracks=[_duplicate_track(unrelated_one), _duplicate_track(unrelated_two)],
        )

        self.assertEqual(filter_groups_to_playlist_seed(report, [kept, dropped]), [kept])

    def test_filter_scan_report_staged_tracks_removes_recorded_ids(self) -> None:
        with TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "dupe_hunt_state.json"
            write_state(
                DupeHuntState(
                    generated_at="then",
                    updated_at="now",
                    staged_for_review=[
                        StagedTrackRecord(
                            persistent_id="T2",
                            staged_at="now",
                            playlist_name="DupeHunt Review",
                            source_cleanup_plan=None,
                            group_id="high-1",
                        )
                    ],
                ),
                state_file,
            )
            report = ScanReport(
                generated_at="now",
                music_app_version="test",
                track_count_reported=2,
                local_track_count_reported=2,
                playlist_count_reported=0,
                include_non_local=False,
                artist_filter=None,
                tracks=[make_track("T1", 1), make_track("T2", 2)],
                playlists=[],
                playlist_seed_persistent_ids=["T1", "T2"],
            )

            excluded = filter_scan_report_staged_tracks(report, state_file)

            self.assertEqual(excluded, 1)
            self.assertEqual([track.persistent_id for track in report.tracks], ["T1"])
            self.assertEqual(report.playlist_seed_persistent_ids, ["T1"])

    def test_scan_from_library_cache_uses_playlist_tracks_as_seeds_only(self) -> None:
        class FakeScanner:
            def scan(self, **kwargs):
                self.kwargs = kwargs
                playlist = Playlist(
                    persistent_id="P1",
                    object_id=100,
                    index=1,
                    name=kwargs["playlist"],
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
                return ScanReport(
                    generated_at="seed",
                    music_app_version="test",
                    track_count_reported=1,
                    local_track_count_reported=1,
                    playlist_count_reported=1,
                    include_non_local=False,
                    artist_filter=None,
                    playlist_filter=kwargs["playlist"],
                    tracks=[make_track("T1", 1)],
                    playlists=[playlist],
                    playlist_seed_persistent_ids=["T1"],
                    playlist_seed_database_ids=[1],
                )

        cached_one = make_track("T1", 1)
        cached_one.track_class = "fileTrack"
        cached_two = make_track("T2", 2)
        cached_two.track_class = "fileTrack"
        library_cache = ScanReport(
            generated_at="cache",
            music_app_version="test",
            track_count_reported=2,
            local_track_count_reported=2,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter=None,
            tracks=[cached_one, cached_two],
            playlists=[],
        )
        parser = build_parser()
        args = parser.parse_args(
            [
                "hunt",
                "--playlist",
                "Mellow Drama",
                "--library-cache",
                "cache/music_scan_full.json",
            ]
        )

        report = scan_from_library_cache(
            args,
            FakeScanner(),
            library_cache=library_cache,
            playlist_cache=None,
            playlist_cache_source=None,
        )

        self.assertEqual([track.persistent_id for track in report.tracks], ["T1", "T2"])
        self.assertEqual(report.playlist_filter, "Mellow Drama")
        self.assertEqual(report.playlist_seed_persistent_ids, ["T1"])
        self.assertEqual(report.tracks[0].playlists[0].playlist_name, "Mellow Drama")

    def test_validate_library_cache_rejects_partial_cache(self) -> None:
        report = ScanReport(
            generated_at="cache",
            music_app_version="test",
            track_count_reported=100,
            local_track_count_reported=100,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter=None,
            tracks=[make_track("T1", 1)],
            playlists=[],
            warnings=[ScanWarning(scope="track_batch", message="Command timed out after 120 seconds")],
        )

        with self.assertRaises(ValueError):
            validate_library_cache(report, Path("cache/music_scan_bad.json"), allow_partial=False)

    def test_validate_library_cache_allows_partial_cache_when_explicit(self) -> None:
        report = ScanReport(
            generated_at="cache",
            music_app_version="test",
            track_count_reported=100,
            local_track_count_reported=100,
            playlist_count_reported=0,
            include_non_local=False,
            artist_filter=None,
            tracks=[make_track("T1", 1)],
            playlists=[],
        )

        validate_library_cache(report, Path("cache/music_scan_bad.json"), allow_partial=True)


if __name__ == "__main__":
    unittest.main()


def _scan_json(*, playlists: list[dict]) -> str:
    return (
        "{"
        '"generated_at":"now",'
        '"music_app_version":"test",'
        '"track_count_reported":0,'
        '"local_track_count_reported":0,'
        '"playlist_count_reported":0,'
        '"include_non_local":false,'
        '"artist_filter":null,'
        '"playlist_filter":null,'
        '"tracks":[],'
        f'"playlists":{json.dumps(playlists)},'
        '"warnings":[]'
        "}"
    )


def _duplicate_track(track):
    return DuplicateTrack(
        track=track,
        quality=QualityAssessment(score=1, format_family="unknown", lossless=False),
    )
