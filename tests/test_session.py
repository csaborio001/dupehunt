import json
from argparse import Namespace
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from music_deduper.cli import build_parser, main
from music_deduper.session import review_batch, apply_batch, save
from test_review import make_duplicate_report
from test_review_stager import FakeStageClient


class SessionTests(unittest.TestCase):
    def test_real_start_freezes_cache_and_status_works_without_source(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "scan.json"
            media = root / "song.mp3"
            media.touch()
            tracks = [asdict(item.track) for item in make_duplicate_report().groups[0].tracks]
            for track in tracks:
                track.update(name="Same song", artist="Same artist", album="Same album",
                             album_artist="Same artist", duration=180, location=str(media), track_class="fileTrack")
            cache.write_text(json.dumps({
                "generated_at": "2026-09-15T00:00:00+00:00", "music_app_version": "test",
                "track_count_reported": len(tracks), "local_track_count_reported": len(tracks),
                "playlist_count_reported": 1, "tracks": tracks,
                "playlists": [{"persistent_id": "P1", "name": "Road Trip", "track_count": len(tracks),
                               "track_persistent_ids": [track["persistent_id"] for track in tracks]}],
            }))
            target = root / "session"
            self.assertEqual(main(["session", "start", str(target), "--library-cache", str(cache)]), 0)
            data = json.loads((target / "session.json").read_text())
            self.assertTrue(data["groups"])
            cache.unlink()
            self.assertEqual(main(["session", "status", str(target)]), 0)
            self.assertTrue((target / "candidates.json").is_file())

    def setup_session(self, directory):
        report = make_duplicate_report()
        report.groups = report.groups[:1]
        path = Path(directory) / "session.json"
        data = {"groups": {report.groups[0].group_id: "unreviewed"}, "history": [],
                "state_file": str(Path(directory) / "state.json")}
        save(path, data)
        save(path.parent / "candidates.json", asdict(report))
        return path, data, report

    def test_decisions_persist_and_quit_does_not_advance(self):
        with TemporaryDirectory() as directory:
            path, data, report = self.setup_session(directory)
            key = report.groups[0].group_id
            args = Namespace(batch_size=1, revisit_deferred=False)
            with patch("music_deduper.session.collect_group_decisions", return_value=([], [], True)):
                review_batch(args, path, data, report)
            self.assertEqual(data["groups"][key], "unreviewed")
            with patch("music_deduper.session.collect_group_decisions", return_value=([key], [], False)):
                review_batch(args, path, data, report)
            self.assertEqual(json.loads(path.read_text())["groups"][key], "accepted")
            with self.assertRaisesRegex(ValueError, "pending"):
                review_batch(args, path, data, report)

    def test_skipped_groups_only_return_when_requested(self):
        with TemporaryDirectory() as directory:
            path, data, report = self.setup_session(directory)
            args = Namespace(batch_size=1, revisit_deferred=False)
            with patch("music_deduper.session.collect_group_decisions", return_value=([], [], False)) as review:
                review_batch(args, path, data, report)
                review_batch(args, path, data, report)
                self.assertEqual(review.call_count, 1)
                args.revisit_deferred = True
                review_batch(args, path, data, report)
                self.assertEqual(review.call_count, 2)

    def test_dry_run_preserves_pending_without_music_client(self):
        with TemporaryDirectory() as directory:
            path, data, report = self.setup_session(directory)
            key = report.groups[0].group_id
            data["groups"][key] = "accepted"
            with patch("music_deduper.session.MusicClient") as client:
                apply_batch(Namespace(apply=False), path, data, report)
                client.assert_not_called()
            self.assertEqual(data["groups"][key], "accepted")
            self.assertEqual(len(data["history"]), 1)

    def test_successful_apply_records_state_and_is_not_repeated(self):
        with TemporaryDirectory() as directory:
            path, data, report = self.setup_session(directory)
            key = report.groups[0].group_id
            data["groups"][key] = "accepted"
            master = next(item.track for item in report.groups[0].tracks if item.is_recommended_master)
            media = Path(directory) / "master.mp3"
            media.touch()
            master.location = str(media)
            # Reuse a plan with captured memberships and a known migration.
            from test_playlist_applier import make_plan_with_playlist_migration
            plan = make_plan_with_playlist_migration()
            plan.groups[0].group_id = key
            plan.groups[0].master.location = str(media)
            client = FakeStageClient()
            client.add_track_to_playlist = lambda **kwargs: {"ok": True}
            with patch("music_deduper.session.build_cleanup_plan", return_value=plan), patch("music_deduper.session.MusicClient", return_value=client):
                apply_batch(Namespace(apply=True), path, data, report)
                apply_batch(Namespace(apply=True), path, data, report)
            self.assertEqual(data["groups"][key], "staged")
            self.assertEqual(len(client.calls), 1)
            self.assertTrue(Path(data["state_file"]).exists())

    def test_failed_playlist_application_stays_pending(self):
        with TemporaryDirectory() as directory:
            path, data, report = self.setup_session(directory)
            key = report.groups[0].group_id
            data["groups"][key] = "accepted"
            from test_playlist_applier import make_plan_with_playlist_migration
            plan = make_plan_with_playlist_migration()
            plan.groups[0].group_id = key
            media = Path(directory) / "master.mp3"
            media.touch()
            plan.groups[0].master.location = str(media)
            client = FakeStageClient()
            client.add_track_to_playlist = lambda **kwargs: {"ok": False, "message": "failed"}
            with patch("music_deduper.session.build_cleanup_plan", return_value=plan), patch("music_deduper.session.MusicClient", return_value=client):
                apply_batch(Namespace(apply=True), path, data, report)
            self.assertEqual(data["groups"][key], "accepted")
            self.assertEqual(client.calls, [])

    def test_start_requires_complete_cache_and_new_directory(self):
        with TemporaryDirectory() as directory:
            self.assertEqual(main(["session", "start", directory]), 1)
            self.assertEqual(main(["session", "start", directory, "--library-cache", "missing.json"]), 1)
            args = build_parser().parse_args(["session", "next", directory])
            self.assertEqual(args.batch_size, 20)

    def test_defer_pending_group_persists(self):
        with TemporaryDirectory() as directory:
            path, data, report = self.setup_session(directory)
            key = report.groups[0].group_id
            data["groups"][key] = "accepted"
            save(path, data)
            self.assertEqual(main(["session", "defer", directory, "--group", key]), 0)
            self.assertEqual(json.loads(path.read_text())["groups"][key], "deferred")
