import unittest

from music_deduper.decision import build_decision_report
from music_deduper.decision_report import build_decision_summary
from test_review import make_duplicate_report


class DecisionTests(unittest.TestCase):
    def test_build_decision_report_accepts_and_rejects_groups(self) -> None:
        duplicate_report = make_duplicate_report()

        report = build_decision_report(
            duplicate_report,
            source_duplicate_report="dupes.json",
            accepted_group_ids=["trailing-number-1"],
            rejected_group_ids=[],
            note="reviewed manually",
        )

        self.assertTrue(report.dry_run)
        self.assertEqual(report.source_duplicate_report, "dupes.json")
        self.assertEqual(report.accepted_count, 1)
        self.assertEqual(report.rejected_count, 0)
        self.assertEqual(report.unresolved_count, 0)
        self.assertEqual(report.decisions[0].note, "reviewed manually")

    def test_decision_report_records_invalid_and_conflicting_ids(self) -> None:
        duplicate_report = make_duplicate_report()

        report = build_decision_report(
            duplicate_report,
            accepted_group_ids=["trailing-number-1,missing"],
            rejected_group_ids=["trailing-number-1"],
        )

        self.assertEqual(report.accepted_count, 0)
        self.assertEqual(report.rejected_count, 0)
        self.assertEqual(report.unresolved_group_ids, ["trailing-number-1"])
        self.assertEqual(report.invalid_group_ids, ["missing"])
        self.assertEqual(len(report.warnings), 2)

    def test_decision_summary_is_read_only(self) -> None:
        report = build_decision_report(make_duplicate_report(), accepted_group_ids=["trailing-number-1"])

        summary = build_decision_summary(report)

        self.assertIn("This is a read-only decision record", summary)
        self.assertIn("accept: trailing-number-1", summary)


if __name__ == "__main__":
    unittest.main()
