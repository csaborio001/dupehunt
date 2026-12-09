import unittest

from music_deduper.decision import build_decision_report
from music_deduper.models import DuplicateGroup, DuplicateTrack, PlaylistMembership, QualityAssessment
from music_deduper.plan_report import build_cleanup_plan_summary
from music_deduper.planner import build_cleanup_plan
from test_review import make_duplicate_report


class PlannerTests(unittest.TestCase):
    def test_missing_master_in_subscription_playlist_blocks_staging(self) -> None:
        from music_deduper.review_stager import build_review_stage_report

        report = make_duplicate_report()
        master, copy = [item.track for item in report.groups[0].tracks]
        master.playlists = []
        copy.playlists = [PlaylistMembership(
            playlist_persistent_id="HEAVY", playlist_id=10, playlist_name="Heavy Covers",
            playlist_class="subscriptionPlaylist", special_kind="none",
        )]
        plan = build_cleanup_plan(report)
        self.assertTrue(any(b.startswith("playlist preservation blocked:") for b in plan.groups[0].blockers))
        staging = build_review_stage_report(plan)
        self.assertTrue(all(a.status == "skipped" for a in staging.actions))
        master.playlists = list(copy.playlists)
        plan = build_cleanup_plan(report)
        self.assertFalse(any(b.startswith("playlist preservation blocked:") for b in plan.groups[0].blockers))

    def test_master_memberships_do_not_hide_missing_copy_memberships(self) -> None:
        from music_deduper.review_stager import build_review_stage_report

        report = make_duplicate_report()
        report.groups[0].tracks[0].track.playlists = [PlaylistMembership(
            playlist_persistent_id="LIB", playlist_id=1, playlist_name="Library",
            playlist_class="libraryPlaylist", special_kind="Library",
        )]
        report.groups[0].tracks[1].track.playlists = []
        plan = build_cleanup_plan(report)
        self.assertIn("playlist memberships were not captured", plan.groups[0].blockers)
        staging = build_review_stage_report(plan)
        self.assertTrue(staging.actions)
        self.assertTrue(all(action.status == "skipped" for action in staging.actions))

    def test_plan_includes_hard_blockers(self) -> None:
        duplicate_report = make_duplicate_report()

        plan = build_cleanup_plan(duplicate_report, source_duplicate_report="dupes.json")

        self.assertTrue(plan.dry_run)
        self.assertIn("duplicate removal is not implemented", plan.global_blockers)
        self.assertIn("backup has not been verified", plan.global_blockers)
        self.assertIn("playlist memberships were not captured", plan.groups[0].blockers)
        self.assertEqual(plan.executable_group_count, 0)

    def test_plan_identifies_playlist_migration_and_metadata_preservation(self) -> None:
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
                playlist_persistent_id="P1",
                playlist_id=1,
                playlist_name="Library",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
            PlaylistMembership(
                playlist_persistent_id="P2",
                playlist_id=2,
                playlist_name="French",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
        ]
        master.played_count = 1
        copy.played_count = 5
        copy.comment = "keep this note"

        plan = build_cleanup_plan(duplicate_report)

        self.assertEqual(plan.playlist_migration_count, 1)
        self.assertEqual(plan.groups[0].playlist_migrations[0].playlist_name, "French")
        fields = {item.field for item in plan.groups[0].metadata_preservation}
        self.assertEqual(fields, {"played_count", "comment"})

    def test_plan_builds_union_of_copy_playlists_missing_from_master(self) -> None:
        duplicate_report = make_duplicate_report()
        master = duplicate_report.groups[0].tracks[0].track
        copy_one = duplicate_report.groups[0].tracks[1].track
        copy_two = make_duplicate_report().groups[0].tracks[1].track
        copy_two.persistent_id = "C"
        copy_two.name = "Lesson 201 3"
        duplicate_report.groups[0].tracks.append(
            DuplicateTrack(
                track=copy_two,
                quality=QualityAssessment(score=80, format_family="mp3", lossless=False),
            )
        )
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
        copy_one.playlists = [
            PlaylistMembership(
                playlist_persistent_id="P1",
                playlist_id=1,
                playlist_name="Library",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
            PlaylistMembership(
                playlist_persistent_id="P2",
                playlist_id=2,
                playlist_name="French",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
        ]
        copy_two.playlists = [
            PlaylistMembership(
                playlist_persistent_id="P2",
                playlist_id=2,
                playlist_name="French",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
            PlaylistMembership(
                playlist_persistent_id="P3",
                playlist_id=3,
                playlist_name="Lessons",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
        ]

        plan = build_cleanup_plan(duplicate_report)
        migrations = plan.groups[0].playlist_migrations

        self.assertEqual(plan.playlist_migration_count, 2)
        self.assertEqual([migration.playlist_name for migration in migrations], ["French", "Lessons"])
        self.assertEqual([migration.to_track_persistent_id for migration in migrations], ["A", "A"])
        self.assertEqual(migrations[0].from_track_persistent_id, "B")
        self.assertEqual(migrations[1].from_track_persistent_id, "C")

    def test_plan_has_no_playlist_migration_when_master_already_has_union(self) -> None:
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
            ),
            PlaylistMembership(
                playlist_persistent_id="P2",
                playlist_id=2,
                playlist_name="French",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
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

        plan = build_cleanup_plan(duplicate_report)

        self.assertEqual(plan.groups[0].playlist_migrations, [])
        self.assertIn("none needed", build_cleanup_plan_summary(plan))

    def test_plan_migrations_only_target_editable_user_playlists(self) -> None:
        duplicate_report = make_duplicate_report()
        master = duplicate_report.groups[0].tracks[0].track
        copy = duplicate_report.groups[0].tracks[1].track
        master.playlists = []
        copy.playlists = [
            PlaylistMembership(
                playlist_persistent_id="LIB",
                playlist_id=1,
                playlist_name="Library",
                playlist_class="libraryPlaylist",
                special_kind="Library",
                smart=None,
            ),
            PlaylistMembership(
                playlist_persistent_id="FOLDER",
                playlist_id=2,
                playlist_name="80s",
                playlist_class="folderPlaylist",
                special_kind="folder",
                smart=True,
            ),
            PlaylistMembership(
                playlist_persistent_id="SMART",
                playlist_id=3,
                playlist_name="Recently Added",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=True,
            ),
            PlaylistMembership(
                playlist_persistent_id="USER",
                playlist_id=4,
                playlist_name="80's Drinks",
                playlist_class="userPlaylist",
                special_kind="none",
                smart=False,
            ),
        ]

        plan = build_cleanup_plan(duplicate_report)

        self.assertEqual(plan.playlist_migration_count, 1)
        self.assertEqual(plan.groups[0].playlist_migrations[0].playlist_name, "80's Drinks")

    def test_plan_summary_is_read_only(self) -> None:
        summary = build_cleanup_plan_summary(build_cleanup_plan(make_duplicate_report()))

        self.assertIn("This is a read-only plan", summary)
        self.assertIn("Executable groups now: 0", summary)
        self.assertIn("Required editable playlist memberships before any future removal", summary)

    def test_plan_with_decisions_only_includes_accepted_groups(self) -> None:
        duplicate_report = make_duplicate_report()
        second_group = DuplicateGroup(
            group_id="high-2",
            confidence="high",
            reason="same name, artist, album, and duration",
            key={"name": "other", "artist": "artist", "album": "album", "duration_seconds": "100"},
            tracks=[
                DuplicateTrack(
                    track=duplicate_report.groups[0].tracks[0].track,
                    quality=QualityAssessment(score=1, format_family="mp3", lossless=False),
                    is_recommended_master=True,
                )
            ],
        )
        duplicate_report.groups.append(second_group)
        decision_report = build_decision_report(
            duplicate_report,
            accepted_group_ids=["trailing-number-1"],
            rejected_group_ids=["high-2"],
        )

        plan = build_cleanup_plan(
            duplicate_report,
            source_duplicate_report="dupes.json",
            decision_report=decision_report,
            source_decision_report="decisions.json",
        )

        self.assertEqual([group.group_id for group in plan.groups], ["trailing-number-1"])
        self.assertEqual(plan.source_decision_report, "decisions.json")
        self.assertEqual(plan.accepted_decision_count, 1)
        self.assertEqual(plan.rejected_decision_count, 1)
        self.assertEqual(plan.unresolved_decision_count, 0)

        summary = build_cleanup_plan_summary(plan)

        self.assertIn("Source decision report: decisions.json", summary)
        self.assertIn("Only accepted groups were included", summary)


if __name__ == "__main__":
    unittest.main()
