import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from music_deduper.gui import App, build_command, HTML
from music_deduper.cli import build_parser


class GuiTests(unittest.TestCase):
    def test_catalog_discovers_nested_gui_scans_and_accepts_selection(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            scan = root / "reports/gui/run-one/music_scan_test.json"
            scan.parent.mkdir(parents=True)
            scan.write_text(json.dumps({"tracks": [], "artist_filter": "The Ramones"}))
            catalog = App(root).catalog()
            self.assertIn(str(scan.resolve()), [item["path"] for item in catalog["caches"]])
            command = build_command({"name": "The Ramones", "playlist_cache": str(scan.resolve())}, root, root / "reports")
            self.assertIn(str(scan.resolve()), command)

    def test_worker_launches_cli_without_reading_module_launcher(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "music_deduper"
            package.mkdir()
            (package / "__init__.py").write_text("")
            (package / "__main__.py").write_text("raise TimeoutError('unavailable module launcher')")
            (package / "cli.py").write_text("def main():\n    print('CLI entry point reached')\n    return 0\n")
            command = build_command({"name": "Odd Nosdam"}, root, root / "reports")
            result = subprocess.run(command, cwd=root, env=dict(os.environ, PYTHONPATH=str(root)),
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("CLI entry point reached", result.stdout)

    def test_preview_uses_existing_parser_and_never_applies_by_default(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            command = build_command({"scope": "artist", "name": "Ana Torroja", "stage": True,
                                     "playlists": True}, root, root / "reports/gui/test")
            args = build_parser().parse_args(command[3:])
            self.assertTrue(args.accept_all)
            self.assertFalse(args.apply)
            self.assertEqual(args.artist, "Ana Torroja")
            self.assertEqual(args.review_limit, 20)

    def test_apply_requires_explicit_confirmation(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "Confirm"):
                build_command({"name": "Artist", "apply": True}, root, root)
            command = build_command({"name": "Artist", "apply": True, "confirm": True}, root, root)
            self.assertIn("--apply", command)

    def test_cache_and_user_text_are_not_shell_commands(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "available"):
                build_command({"name": "Artist", "library_cache": "/etc/passwd"}, root, root)
            name = 'Artist; $(touch surprise)'
            args = build_parser().parse_args(build_command({"name": name}, root, root)[3:])
            self.assertEqual(args.artist, name)

    def test_history_joins_only_matching_plan_actions(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            reports = root / "reports"
            reports.mkdir()
            plan = reports / "cleanup_plan_test.json"
            plan.write_text(json.dumps({"groups": []}))
            (reports / "review_stage_test.json").write_text(json.dumps({
                "source_cleanup_plan": "reports/cleanup_plan_test.json", "dry_run": False,
                "actions": [{"group_id": "G1", "status": "failed", "message": "ambiguous"}],
            }))
            app = App(root)
            result = app.result("reports/cleanup_plan_test.json")
            self.assertEqual(result["actions"][0]["status"], "failed")
            with self.assertRaises(ValueError):
                app.result("../../etc/passwd")
            self.assertEqual(len(app.catalog()["runs"]), 1)

    def test_html_contains_no_remote_resources(self):
        self.assertNotIn('src="http', HTML)
        self.assertNotIn('href="http', HTML)
