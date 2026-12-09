import unittest

from music_deduper.models import PlaylistMigration
from music_deduper.plan_report import build_cleanup_plan_summary
from music_deduper.planner import build_cleanup_plan
from music_deduper.verification import verify_cleanup_plan
from music_deduper.verification_report import build_verification_summary
from test_review import make_duplicate_report


class VerificationTests(unittest.TestCase):
    def test_verification_reports_existing_plan_blockers(self) -> None:
        plan = build_cleanup_plan(make_duplicate_report())

        report = verify_cleanup_plan(plan, source_cleanup_plan="cleanup.json")

        self.assertEqual(report.status, "blocked")
        self.assertGreater(report.blocker_count, 0)
        self.assertIn("cleanup.json", build_verification_summary(report))

    def test_verification_catches_missing_playlist_migration(self) -> None:
        duplicate_report = make_duplicate_report()
        master = duplicate_report.groups[0].tracks[0].track
        copy = duplicate_report.groups[0].tracks[1].track
        copy.playlists = [
            copy.playlists[0]
        ] if copy.playlists else []
        if not copy.playlists:
            from music_deduper.models import PlaylistMembership

            copy.playlists = [
                PlaylistMembership(
                    playlist_persistent_id="P1",
                    playlist_id=1,
                    playlist_name="French",
                    playlist_class="userPlaylist",
                    special_kind="none",
                    smart=False,
                )
            ]
        master.playlists = []
        plan = build_cleanup_plan(duplicate_report)
        plan.groups[0].playlist_migrations = []

        report = verify_cleanup_plan(plan)

        self.assertEqual(report.status, "blocked")
        self.assertTrue(any("missing planned playlist membership" in issue.message for issue in report.issues))

    def test_verification_warns_for_stale_playlist_migration(self) -> None:
        duplicate_report = make_duplicate_report()
        master = duplicate_report.groups[0].tracks[0].track
        copy = duplicate_report.groups[0].tracks[1].track
        from music_deduper.models import PlaylistMembership

        playlist = PlaylistMembership(
            playlist_persistent_id="P1",
            playlist_id=1,
            playlist_name="French",
            playlist_class="userPlaylist",
            special_kind="none",
            smart=False,
        )
        master.playlists = [playlist]
        copy.playlists = [playlist]
        plan = build_cleanup_plan(duplicate_report)
        plan.global_blockers = []
        plan.groups[0].blockers = []
        plan.groups[0].playlist_migrations = [
            PlaylistMigration(
                playlist_name="French",
                playlist_id=1,
                playlist_persistent_id="P1",
                from_track_persistent_id=copy.persistent_id,
                to_track_persistent_id=master.persistent_id,
            )
        ]

        report = verify_cleanup_plan(plan)

        self.assertEqual(report.status, "verified_with_warnings")
        self.assertTrue(any("may be stale" in issue.message for issue in report.issues))
        self.assertIn("Status: verified_with_warnings", build_verification_summary(report))

    def test_plan_summary_mentions_playlist_membership_section(self) -> None:
        summary = build_cleanup_plan_summary(build_cleanup_plan(make_duplicate_report()))

        self.assertIn("Required editable playlist memberships before any future removal", summary)


if __name__ == "__main__":
    unittest.main()
