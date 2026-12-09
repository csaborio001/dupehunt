import unittest

from music_deduper.hunt import (
    collect_group_decisions,
    render_hunt_group,
    render_metadata_comparison,
    render_playlist_comparison,
)
from music_deduper.models import PlaylistMembership
from test_review import make_duplicate_report


class HuntTests(unittest.TestCase):
    def test_collect_group_decisions_accepts_group(self) -> None:
        report = make_duplicate_report()
        prompts: list[str] = []
        output: list[str] = []

        accepted, rejected, quit_early = collect_group_decisions(
            report.groups,
            input_func=lambda prompt: prompts.append(prompt) or "a",
            output_func=output.append,
        )

        self.assertEqual(accepted, ["trailing-number-1"])
        self.assertEqual(rejected, [])
        self.assertFalse(quit_early)
        self.assertTrue(prompts)

    def test_collect_group_decisions_quits_early(self) -> None:
        report = make_duplicate_report()

        accepted, rejected, quit_early = collect_group_decisions(
            report.groups,
            input_func=lambda prompt: "q",
            output_func=lambda message: None,
        )

        self.assertEqual(accepted, [])
        self.assertEqual(rejected, [])
        self.assertTrue(quit_early)

    def test_collect_group_decisions_can_show_playlists_metadata_and_help(self) -> None:
        report = make_duplicate_report()
        responses = iter(["p", "m", "?", "a"])
        output: list[str] = []

        accepted, rejected, quit_early = collect_group_decisions(
            report.groups,
            input_func=lambda prompt: next(responses),
            output_func=output.append,
        )

        rendered = "\n".join(output)
        self.assertEqual(accepted, ["trailing-number-1"])
        self.assertEqual(rejected, [])
        self.assertFalse(quit_early)
        self.assertIn("Playlist comparison", rendered)
        self.assertIn("Metadata comparison", rendered)
        self.assertIn("[p]laylists", rendered)

    def test_render_hunt_group_shows_master_and_copy(self) -> None:
        report = make_duplicate_report()

        output = render_hunt_group(report.groups[0], 1, 1, detailed=True)

        self.assertIn("Group 1/1: trailing-number-1", output)
        self.assertIn("MASTER: Lesson 201 2", output)
        self.assertIn("COPY: Lesson 201 1", output)
        self.assertIn("location:", output)

    def test_render_playlist_comparison_shows_missing_master_memberships(self) -> None:
        report = make_duplicate_report()
        master = report.groups[0].tracks[0].track
        copy = report.groups[0].tracks[1].track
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

        output = render_playlist_comparison(report.groups[0])

        self.assertIn("Master editable playlists:", output)
        self.assertIn("Library", output)
        self.assertIn("Copy editable playlists not already on master:", output)
        self.assertIn("French: from copies B", output)

    def test_render_metadata_comparison_shows_preservation_hints(self) -> None:
        report = make_duplicate_report()
        master = report.groups[0].tracks[0].track
        copy = report.groups[0].tracks[1].track
        master.played_count = 1
        master.rating = 20
        master.favorited = False
        copy.played_count = 5
        copy.rating = 80
        copy.favorited = True
        copy.comment = "keep this note"

        output = render_metadata_comparison(report.groups[0])

        self.assertIn("play count 5 beats master 1", output)
        self.assertIn("rating 80 beats master 20", output)
        self.assertIn("favorite/loved status", output)
        self.assertIn("distinct comment", output)


if __name__ == "__main__":
    unittest.main()
