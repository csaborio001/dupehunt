import unittest
import tempfile
from pathlib import Path
from copy import deepcopy

from music_deduper.review_stage_report import build_review_stage_summary
from music_deduper.review_stager import build_review_stage_report
from music_deduper.state import DupeHuntState, record_review_stage_report
from test_playlist_applier import make_plan_with_playlist_migration


class FakeStageClient:
    def __init__(self, *, already_present: bool = False, ok: bool = True) -> None:
        self.already_present = already_present
        self.ok = ok
        self.calls: list[tuple[str, str, bool]] = []

    def add_track_to_named_playlist(self, *, track_persistent_id: str, playlist_name: str, create: bool = True) -> dict:
        self.calls.append((track_persistent_id, playlist_name, create))
        if not self.ok:
            return {"ok": False, "message": "could not add track"}
        return {
            "ok": True,
            "already_present": self.already_present,
            "message": "track already present" if self.already_present else "track added",
            "playlist_persistent_id": "REVIEW",
        }


class ReviewStagerTests(unittest.TestCase):
    def test_missing_memberships_prevent_staging(self) -> None:
        plan = make_plan_with_playlist_migration()
        plan.groups[0].blockers.append("playlist memberships were not captured")
        client = FakeStageClient()
        report = build_review_stage_report(plan, apply=True, client=client)
        self.assertEqual(client.calls, [])
        self.assertEqual(report.skipped_count, 1)
        self.assertIn("memberships were not captured", report.actions[0].message)

    def test_failed_playlist_group_prevents_staging(self) -> None:
        plan = make_plan_with_playlist_migration()
        client = FakeStageClient()
        report = build_review_stage_report(
            plan, apply=True, client=client, blocked_group_ids={plan.groups[0].group_id},
        )
        self.assertEqual(client.calls, [])
        self.assertEqual(report.skipped_count, 1)
        self.assertIn("playlist application failed", report.actions[0].message)

    def test_shared_file_routing_mixed_group_and_state(self) -> None:
        plan = make_plan_with_playlist_migration()
        group = plan.groups[0]
        group.master.location = "/missing/shared-song.mp3"
        group.copies[0].track.location = group.master.location
        separate = deepcopy(group.copies[0])
        separate.track.persistent_id = "C"
        separate.track.location = "/missing/other-song.mp3"
        group.copies.append(separate)
        client = FakeStageClient()
        report = build_review_stage_report(plan, apply=True, client=client)
        special = "DupeHunt Review - Shared File - Keep File"
        self.assertEqual(client.calls, [("B", special, True), ("C", "DupeHunt Review", True)])
        self.assertTrue(report.actions[0].shared_file)
        self.assertFalse(report.actions[1].shared_file)
        self.assertIn("KEEP FILE", report.actions[0].message)
        state = DupeHuntState.empty()
        self.assertEqual(record_review_stage_report(state, report), 2)
        self.assertEqual(state.staged_for_review[0].playlist_name, special)
        self.assertEqual(state.staged_persistent_ids, {"B", "C"})

    def test_shared_file_aliases_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            original = Path(directory) / "song.mp3"
            original.touch()
            symlink = Path(directory) / "alias.mp3"
            symlink.symlink_to(original)
            hardlink = Path(directory) / "hardlink.mp3"
            hardlink.hardlink_to(original)
            for alias in (original, symlink, hardlink):
                with self.subTest(alias=alias):
                    plan = make_plan_with_playlist_migration()
                    plan.groups[0].master.location = str(original)
                    plan.groups[0].copies[0].track.location = str(alias)
                    report = build_review_stage_report(plan, playlist_name="Artist Review")
                    self.assertEqual(report.actions[0].status, "dry_run")
                    self.assertTrue(report.actions[0].shared_file)
                    self.assertEqual(report.actions[0].playlist_name, "Artist Review - Shared File - Keep File")
                    self.assertIn("Shared-file actions (KEEP FILE): 1", build_review_stage_summary(report))

    def test_shared_copies_with_separate_master(self) -> None:
        plan = make_plan_with_playlist_migration()
        group = plan.groups[0]
        group.master.location = "/missing/master.mp3"
        group.copies[0].track.location = "/missing/shared.mp3"
        other = deepcopy(group.copies[0])
        other.track.persistent_id = "C"
        group.copies.append(other)
        report = build_review_stage_report(plan)
        self.assertTrue(all(action.shared_file for action in report.actions))

    def test_missing_locations_are_not_shared_files(self) -> None:
        plan = make_plan_with_playlist_migration()
        plan.groups[0].master.location = None
        plan.groups[0].copies[0].track.location = None
        report = build_review_stage_report(plan)
        self.assertFalse(report.actions[0].shared_file)

    def test_dry_run_records_duplicate_copies_without_music_client(self) -> None:
        plan = make_plan_with_playlist_migration()

        report = build_review_stage_report(plan, source_cleanup_plan="cleanup.json")

        self.assertTrue(report.dry_run)
        self.assertEqual(report.playlist_name, "DupeHunt Review")
        self.assertEqual(report.action_count, 1)
        self.assertEqual(report.actions[0].status, "dry_run")
        self.assertEqual(report.actions[0].copy_track_persistent_id, "B")
        self.assertIn("No Music.app changes", build_review_stage_summary(report))

    def test_apply_adds_duplicate_copy_to_named_review_playlist(self) -> None:
        plan = make_plan_with_playlist_migration()
        client = FakeStageClient()

        report = build_review_stage_report(plan, apply=True, client=client)

        self.assertEqual(client.calls, [("B", "DupeHunt Review", True)])
        self.assertEqual(report.applied_count, 1)
        self.assertEqual(report.failed_count, 0)

    def test_apply_records_already_present_without_failure(self) -> None:
        plan = make_plan_with_playlist_migration()
        client = FakeStageClient(already_present=True)

        report = build_review_stage_report(plan, apply=True, client=client)

        self.assertEqual(report.applied_count, 0)
        self.assertEqual(report.already_present_count, 1)
        self.assertEqual(report.failed_count, 0)

    def test_apply_records_client_failure(self) -> None:
        plan = make_plan_with_playlist_migration()
        client = FakeStageClient(ok=False)

        report = build_review_stage_report(plan, apply=True, client=client)

        self.assertEqual(report.failed_count, 1)
        self.assertEqual(report.actions[0].message, "could not add track")

    def test_skips_staging_when_group_has_no_master(self) -> None:
        plan = make_plan_with_playlist_migration()
        plan.groups[0].master = None
        client = FakeStageClient()

        report = build_review_stage_report(plan, apply=True, client=client)

        self.assertEqual(client.calls, [])
        self.assertEqual(report.skipped_count, 1)
        self.assertEqual(report.actions[0].message, "group has no verified master track")


if __name__ == "__main__":
    unittest.main()
