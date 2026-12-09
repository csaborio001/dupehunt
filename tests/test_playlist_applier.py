import unittest
from dataclasses import asdict

from music_deduper.models import CleanupPlan, PlaylistMembership
from music_deduper.playlist_applier import build_playlist_apply_report
from music_deduper.playlist_apply_report import build_playlist_apply_summary
from music_deduper.planner import build_cleanup_plan
from test_review import make_duplicate_report


class FakeApplyClient:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.calls: list[tuple[str, str]] = []

    def add_track_to_playlist(self, *, track_persistent_id: str, playlist_persistent_id: str) -> dict:
        self.calls.append((track_persistent_id, playlist_persistent_id))
        if self.ok:
            return {"ok": True, "message": "track added to playlist"}
        return {"ok": False, "message": "playlist not found"}


class PlaylistApplierTests(unittest.TestCase):
    def test_dry_run_records_actions_without_music_client(self) -> None:
        plan = make_plan_with_playlist_migration()

        report = build_playlist_apply_report(plan, source_cleanup_plan="cleanup.json")

        self.assertTrue(report.dry_run)
        self.assertEqual(report.action_count, 1)
        self.assertEqual(report.actions[0].status, "dry_run")
        self.assertIn("No Music.app changes", build_playlist_apply_summary(report))

    def test_apply_calls_music_client(self) -> None:
        plan = make_plan_with_playlist_migration()
        client = FakeApplyClient()

        report = build_playlist_apply_report(plan, apply=True, client=client)

        self.assertFalse(report.dry_run)
        self.assertEqual(client.calls, [("A", "P2")])
        self.assertEqual(report.applied_count, 1)

    def test_apply_records_music_client_failure(self) -> None:
        plan = make_plan_with_playlist_migration()

        report = build_playlist_apply_report(plan, apply=True, client=FakeApplyClient(ok=False))

        self.assertEqual(report.failed_count, 1)
        self.assertEqual(report.actions[0].message, "playlist not found")

    def test_cleanup_plan_from_mapping_restores_playlist_migrations(self) -> None:
        plan = make_plan_with_playlist_migration()

        loaded = CleanupPlan.from_mapping(asdict(plan))

        self.assertEqual(loaded.playlist_migration_count, 1)
        self.assertEqual(loaded.groups[0].playlist_migrations[0].playlist_name, "French")


def make_plan_with_playlist_migration():
    duplicate_report = make_duplicate_report()
    master = duplicate_report.groups[0].tracks[0].track
    copy = duplicate_report.groups[0].tracks[1].track
    master.playlists = [
        PlaylistMembership(
            playlist_persistent_id="P1",
            playlist_id=1,
            playlist_name="Library",
            playlist_class="userPlaylist",
            special_kind="none",
            smart=False,
        )
    ]
    copy.playlists = [
        PlaylistMembership(
            playlist_persistent_id="P2",
            playlist_id=2,
            playlist_name="French",
            playlist_class="userPlaylist",
            special_kind="none",
            smart=False,
        )
    ]
    return build_cleanup_plan(duplicate_report)


if __name__ == "__main__":
    unittest.main()
