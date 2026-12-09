from __future__ import annotations

import argparse
import json
import sys
from copy import deepcopy
from pathlib import Path
from .playlist_rules import is_review_playlist
from datetime import datetime, timezone
from typing import Callable

from .decision import build_decision_report
from .decision_report import write_decision_report
from .duplicate_detector import find_duplicate_groups
from .duplicate_report import write_duplicate_reports
from .hunt import collect_group_decisions
from .models import DecisionReport, DuplicateReport, ScanReport, ScanWarning, utc_now_iso
from .music_client import MusicClient, MusicClientError
from .plan_report import write_cleanup_plan
from .planner import build_cleanup_plan
from .playlist_applier import build_playlist_apply_report
from .playlist_apply_report import write_playlist_apply_report
from .report import write_reports
from .review import ReviewFilters, render_review, select_duplicate_groups
from .review_stage_report import write_review_stage_report
from .review_stager import build_review_stage_report
from .scanner import Scanner
from .state import load_state, record_review_stage_report, write_state
from .verification import verify_cleanup_plan
from .verification_report import write_verification_report


REPORT_HISTORY_PATTERNS = (
    "music_scan_*.json",
    "music_scan_*_summary.txt",
    "duplicate_candidates_*.json",
    "duplicate_candidates_*_summary.txt",
    "duplicate_decisions_*.json",
    "duplicate_decisions_*_summary.txt",
    "cleanup_plan_*.json",
    "cleanup_plan_*_summary.txt",
    "plan_verification_*.json",
    "plan_verification_*_summary.txt",
    "playlist_apply_*.json",
    "playlist_apply_*_summary.txt",
    "review_stage_*.json",
    "review_stage_*_summary.txt",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dupe-hunt",
        description="Safety-first macOS Music.app duplicate hunting for local Music.app libraries.",
        epilog="""\
Workflow:
  dupe-hunt hunt        Run scan, duplicate detection, decisions, and cleanup plan.
  dupe-hunt scan        Scan Music.app metadata into JSON/text reports.
  dupe-hunt duplicates  Find read-only duplicate candidates from a scan or fresh scan.
  dupe-hunt review      Print a compact review of duplicate candidates.
  dupe-hunt decide      Record accepted/rejected duplicate groups.
  dupe-hunt plan        Build a read-only cleanup plan with safety blockers.
  dupe-hunt apply-playlists
                        Add accepted masters to missing playlists only.
  dupe-hunt stage-review
                        Add accepted duplicate copies to a review playlist.

Common examples:
  dupe-hunt hunt --artist "Counting Crows" --allow-different-albums
  dupe-hunt hunt --artist "Counting Crows" --clean-history
  dupe-hunt hunt --artist "Counting Crows" --playlist-cache reports/music_scan_YYYYMMDD_HHMMSS.json
  dupe-hunt hunt --playlist "80's Drinks" --loose-title-matching
  dupe-hunt hunt --playlist "Mellow Drama" --library-cache cache/music_scan_YYYYMMDD_HHMMSS.json --exclude-staged
  dupe-hunt hunt --artist "Quarterflash" --allow-different-albums --apply-playlists --stage-review --apply
  dupe-hunt scan --artist "Counting Crows"
  dupe-hunt scan --artist "Radio Lingua Network" --skip-playlists
  dupe-hunt duplicates --artist "Radio Lingua Network" --allow-trailing-number-duplicates
  dupe-hunt duplicates --artist "Counting Crows" --allow-different-albums
  dupe-hunt duplicates --artist "Counting Crows" --include-cloud --prefer-cloud
  dupe-hunt duplicates --artist "Ana Torroja" --loose-title-matching
  dupe-hunt duplicates --input reports/music_scan_YYYYMMDD_HHMMSS.json
  dupe-hunt review reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --confidence high --limit 20
  dupe-hunt decide reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --accept high-1 --reject cross-album-high-2
  dupe-hunt plan reports/duplicate_candidates_YYYYMMDD_HHMMSS.json --decisions reports/duplicate_decisions_YYYYMMDD_HHMMSS.json
  dupe-hunt apply-playlists reports/cleanup_plan_YYYYMMDD_HHMMSS.json
  dupe-hunt stage-review reports/cleanup_plan_YYYYMMDD_HHMMSS.json

Get command-specific help:
  dupe-hunt hunt --help
  dupe-hunt scan --help
  dupe-hunt duplicates --help
  dupe-hunt review --help
  dupe-hunt decide --help
  dupe-hunt plan --help
  dupe-hunt apply-playlists --help
  dupe-hunt stage-review --help

Safety:
  Delete/remove is not implemented. Playlist write commands are dry-run unless
  --apply is provided.
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    gui = subparsers.add_parser("gui", help="Open the local browser interface.")
    gui.add_argument("--port", type=int, default=8765)
    gui.add_argument("--no-browser", action="store_true")
    session = subparsers.add_parser("session", help="Create and resume a saved whole-library review.")
    session_commands = session.add_subparsers(dest="session_command", required=True)
    start = session_commands.add_parser("start", help="Create a session from a complete library cache.")
    start.add_argument("directory", type=Path)
    _add_duplicate_detection_arguments(start, fresh_scan_label=False)
    start.add_argument("--include-cloud", dest="include_non_local", action="store_true")
    for name in ("next", "apply", "status", "defer"):
        command = session_commands.add_parser(name)
        command.add_argument("directory", type=Path)
        if name == "defer":
            command.add_argument("--group", required=True, help="Pending accepted group ID to defer; does not undo writes.")
        if name == "next":
            command.add_argument("--batch-size", type=int, default=20)
            command.add_argument("--revisit-deferred", action="store_true")
        if name == "apply":
            command.add_argument("--apply", action="store_true", help="Allow playlist additions and review staging.")

    hunt = subparsers.add_parser(
        "hunt",
        help="Run a read-only scan, duplicate detection, interactive decision review, and cleanup plan.",
    )
    _add_scan_arguments(hunt, fresh_scan_label=False)
    _add_duplicate_detection_arguments(hunt, fresh_scan_label=False)
    _add_review_filter_arguments(hunt, limit_option="--review-limit", limit_dest="review_limit")
    hunt.add_argument(
        "--accept-all", action="store_true",
        help="Accept all groups selected by review filters and --review-limit without prompting. Writes still require --apply.",
    )
    hunt.add_argument(
        "--allow-incomplete-playlist-cache", action="store_true",
        help="With --use-latest-playlist-cache, reuse the newest readable cache with playlists despite coverage errors. Missing memberships cannot be preserved.",
    )
    hunt.add_argument(
        "--use-latest-playlist-cache",
        action="store_true",
        help="Reuse the newest eligible playlist cache in --output-dir, including with --apply; fall back to live scanning if none exists.",
    )
    hunt.add_argument(
        "--non-interactive",
        action="store_true",
        help="Write scan, duplicate, decision, cleanup plan, and verification reports without prompting.",
    )
    hunt.add_argument(
        "--clean-history",
        action="store_true",
        help="Before running, remove old Dupe Hunt generated reports from --output-dir.",
    )
    hunt.add_argument(
        "--apply",
        action="store_true",
        help="Allow requested hunt write steps to modify Music.app playlists. No deletion is implemented.",
    )
    hunt.add_argument(
        "--apply-playlists",
        action="store_true",
        help="After decisions and planning, add accepted masters to missing editable playlists. Dry-run unless --apply is also used.",
    )
    hunt.add_argument(
        "--stage-review",
        action="store_true",
        help="After decisions and planning, add accepted duplicate copies to the review playlist. Dry-run unless --apply is also used.",
    )
    hunt.add_argument(
        "--playlist-name",
        default="DupeHunt Review",
        help="Review playlist name to create/use when --stage-review is enabled.",
    )
    hunt.add_argument(
        "--no-record-state",
        dest="record_state",
        action="store_false",
        default=True,
        help="Do not record successfully staged review tracks in --state-file.",
    )

    scan = subparsers.add_parser("scan", help="Scan Music.app read-only and write JSON/text reports.")
    _add_scan_arguments(scan, fresh_scan_label=False)

    duplicates = subparsers.add_parser(
        "duplicates",
        help="Find duplicate candidates from an existing scan or a fresh read-only scan.",
    )
    duplicates.add_argument("--input", type=Path, default=None, help="Existing scan JSON to analyze.")
    _add_scan_arguments(duplicates, fresh_scan_label=True)
    _add_duplicate_detection_arguments(duplicates, fresh_scan_label=True)

    review = subparsers.add_parser("review", help="Print a compact read-only review of a duplicate candidate JSON report.")
    review.add_argument("input", type=Path, help="Duplicate candidate JSON report to review.")
    review.add_argument("--group", type=str, default=None, help="Show one group ID, such as trailing-number-12.")
    _add_review_filter_arguments(review, limit_option="--limit", limit_dest="limit")
    review.add_argument(
        "--format",
        choices=["text", "markdown", "csv"],
        default="text",
        help="Output format.",
    )

    decide = subparsers.add_parser("decide", help="Write a read-only decision record for duplicate candidate groups.")
    decide.add_argument("input", type=Path, help="Duplicate candidate JSON report to decide from.")
    decide.add_argument(
        "--accept",
        action="append",
        default=[],
        metavar="GROUP_ID",
        help="Accept a candidate group ID. Repeat or comma-separate values.",
    )
    decide.add_argument(
        "--reject",
        action="append",
        default=[],
        metavar="GROUP_ID",
        help="Reject a candidate group ID. Repeat or comma-separate values.",
    )
    decide.add_argument("--note", type=str, default=None, help="Optional note attached to every decision in this run.")
    decide.add_argument("--output-dir", type=Path, default=Path("reports"), help="Directory for decision reports.")

    plan = subparsers.add_parser("plan", help="Build a read-only cleanup plan from a duplicate candidate JSON report.")
    plan.add_argument("input", type=Path, help="Duplicate candidate JSON report to plan from.")
    plan.add_argument(
        "--decisions",
        type=Path,
        default=None,
        help="Optional decision JSON. When provided, only accepted duplicate groups are planned.",
    )
    plan.add_argument("--output-dir", type=Path, default=Path("reports"), help="Directory for cleanup plan reports.")

    apply_playlists = subparsers.add_parser(
        "apply-playlists",
        help="Apply only missing playlist memberships from a cleanup plan.",
    )
    apply_playlists.add_argument("input", type=Path, help="Cleanup plan JSON to apply playlist memberships from.")
    apply_playlists.add_argument(
        "--apply",
        action="store_true",
        help="Actually add master tracks to missing playlists in Music.app. Without this, dry-run only.",
    )
    apply_playlists.add_argument("--output-dir", type=Path, default=Path("reports"), help="Directory for playlist apply reports.")

    stage_review = subparsers.add_parser(
        "stage-review",
        help="Add duplicate copies from a cleanup plan to a manual review playlist.",
    )
    stage_review.add_argument("input", type=Path, help="Cleanup plan JSON to stage duplicate copies from.")
    stage_review.add_argument(
        "--playlist-name",
        default="DupeHunt Review",
        help="Review playlist name to create/use.",
    )
    stage_review.add_argument(
        "--apply",
        action="store_true",
        help="Actually add duplicate copies to the review playlist in Music.app. Without this, dry-run only.",
    )
    stage_review.add_argument(
        "--state-file",
        type=Path,
        default=Path("reports/dupe_hunt_state.json"),
        help="Mutable Dupe Hunt state JSON updated after successful apply.",
    )
    stage_review.add_argument(
        "--no-record-state",
        dest="record_state",
        action="store_false",
        default=True,
        help="Do not record successfully staged review tracks in --state-file.",
    )
    stage_review.add_argument("--output-dir", type=Path, default=Path("reports"), help="Directory for review stage reports.")
    return parser


def _add_scan_arguments(parser: argparse.ArgumentParser, *, fresh_scan_label: bool) -> None:
    label = " during a fresh scan" if fresh_scan_label else ""
    parser.add_argument("--output-dir", type=Path, default=Path("reports"), help="Directory for reports.")
    parser.add_argument("--batch-size", type=int, default=500, help=f"Number of library tracks to fetch per Music.app call{label}.")
    parser.add_argument(
        "--playlist-batch-size",
        type=int,
        default=25,
        help=f"Number of playlists to fetch per Music.app call{label}.",
    )
    parser.add_argument("--limit", type=int, default=None, help=f"Limit tracks scanned{label}; useful for smoke tests.")
    parser.add_argument("--playlist-limit", type=int, default=None, help=f"Limit playlists scanned{label}; useful for smoke tests.")
    parser.add_argument(
        "--artist",
        type=str,
        default=None,
        help=f"Only include tracks whose artist or album artist exactly matches this value{label}, case-insensitively.",
    )
    parser.add_argument(
        "--playlist",
        type=str,
        default=None,
        help=f"Use this exact Music.app playlist name as the duplicate search seed{label}. For hunt/duplicates, matching is checked against the library.",
    )
    parser.add_argument(
        "--include-cloud",
        dest="include_non_local",
        action="store_true",
        help=f"Include cloud/shared/subscription tracks{label}. By default only local file tracks are scanned.",
    )
    parser.add_argument(
        "--include-non-local",
        action="store_true",
        dest="include_non_local",
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--skip-playlists", action="store_true", help=f"Skip playlist scanning and membership capture{label}.")
    parser.add_argument(
        "--playlist-cache",
        type=Path,
        default=None,
        help=f"Reuse playlists and track memberships from an existing scan JSON instead of scanning playlists live{label}.",
    )
    parser.add_argument(
        "--no-auto-playlist-cache",
        dest="auto_playlist_cache",
        action="store_false",
        default=True,
        help=f"Do not automatically reuse the newest scan JSON with playlist data from --output-dir{label}.",
    )
    parser.add_argument(
        "--playlist-metadata-only",
        action="store_true",
        help="Scan playlists without reading their track memberships.",
    )
    parser.add_argument("--quiet", action="store_true", help="Reduce progress output.")


def _add_duplicate_detection_arguments(parser: argparse.ArgumentParser, *, fresh_scan_label: bool) -> None:
    del fresh_scan_label
    parser.add_argument("--duration-tolerance", type=int, default=3, help="Allowed duration difference in seconds.")
    parser.add_argument(
        "--allow-trailing-number-duplicates",
        action="store_true",
        help="Also match same-album tracks whose names only differ by a trailing number, such as 'Lesson 201 1' and 'Lesson 201 2'.",
    )
    parser.add_argument(
        "--allow-different-albums",
        action="store_true",
        help="Also identify candidates from different albums when name, artist, and duration match. More aggressive; review carefully.",
    )
    parser.add_argument(
        "--loose-title-matching",
        action="store_true",
        help="Also match titles after removing parenthetical/bracketed qualifiers such as featured artists, versions, and edits. More aggressive; review carefully.",
    )
    parser.add_argument(
        "--no-verify-master-files",
        dest="verify_master_files",
        action="store_false",
        default=True,
        help="Do not require the recommended master to have an existing local file path on disk.",
    )
    parser.add_argument(
        "--library-cache",
        type=Path,
        default=None,
        help="Use an existing full-library scan JSON as the comparison library, especially with --playlist.",
    )
    parser.add_argument(
        "--allow-partial-library-cache",
        action="store_true",
        help="Allow --library-cache to use a partial/scoped scan. Mainly useful for tests; unsafe for real duplicate hunts.",
    )
    parser.add_argument(
        "--exclude-staged",
        action="store_true",
        help="Ignore tracks already recorded as staged for review in --state-file.",
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        default=Path("reports/dupe_hunt_state.json"),
        help="Mutable Dupe Hunt state JSON used by --exclude-staged and review staging.",
    )
    master_preference = parser.add_mutually_exclusive_group()
    master_preference.add_argument(
        "--prefer-local",
        dest="master_preference",
        action="store_const",
        const="local",
        default="local",
        help="Prefer local file tracks when choosing a recommended master copy (default).",
    )
    master_preference.add_argument(
        "--prefer-cloud",
        dest="master_preference",
        action="store_const",
        const="cloud",
        help="Prefer cloud/non-local tracks when choosing a recommended master copy. Usually combine with --include-cloud or a scan that included cloud tracks.",
    )


def _add_review_filter_arguments(
    parser: argparse.ArgumentParser,
    *,
    limit_option: str,
    limit_dest: str,
) -> None:
    parser.add_argument(
        "--confidence",
        action="append",
        default=[],
        help="Only show groups with this confidence. Repeat or comma-separate values.",
    )
    parser.add_argument("--only-warnings", action="store_true", help="Only show groups with group or track warnings.")
    parser.add_argument("--has-playlists", action="store_true", help="Only show groups where at least one track has editable playlist memberships.")
    parser.add_argument("--missing-location", action="store_true", help="Only show groups where at least one track has no file location.")
    parser.add_argument("--cloud", action="store_true", help="Only show groups containing at least one cloud/non-local track.")
    parser.add_argument("--local", action="store_true", help="Only show groups containing at least one local track.")
    parser.add_argument("--search", type=str, default=None, help="Only show groups containing this text in track, album, path, playlist, or metadata fields.")
    parser.add_argument(limit_option, dest=limit_dest, type=int, default=None, help="Maximum duplicate groups to show or prompt for.")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in {"hunt", "scan", "duplicates"}:
        if args.artist and args.playlist:
            parser.error("--artist and --playlist cannot be combined")
        if args.batch_size <= 0:
            parser.error("--batch-size must be greater than zero")
        if args.playlist_batch_size <= 0:
            parser.error("--playlist-batch-size must be greater than zero")
        if args.limit is not None and args.limit < 0:
            parser.error("--limit must be zero or greater")
        if args.playlist_limit is not None and args.playlist_limit < 0:
            parser.error("--playlist-limit must be zero or greater")
    if args.command == "review" and args.limit is not None and args.limit < 0:
        parser.error("--limit must be zero or greater")
    if args.command == "hunt" and args.review_limit is not None and args.review_limit < 0:
        parser.error("--review-limit must be zero or greater")
    if args.command == "hunt" and not args.playlist_name.strip():
        parser.error("--playlist-name must not be empty")
    if args.command == "hunt" and args.apply_playlists and args.skip_playlists:
        parser.error("--apply-playlists requires playlist membership capture; remove --skip-playlists")
    if args.command == "hunt" and args.use_latest_playlist_cache:
        if args.playlist_cache or not args.auto_playlist_cache or args.skip_playlists or args.playlist_metadata_only:
            parser.error("--use-latest-playlist-cache cannot be combined with --playlist-cache, --no-auto-playlist-cache, --skip-playlists, or --playlist-metadata-only")
    if args.command == "hunt" and args.allow_incomplete_playlist_cache and not args.use_latest_playlist_cache:
        parser.error("--allow-incomplete-playlist-cache requires --use-latest-playlist-cache")
    if args.command in {"hunt", "scan", "duplicates"}:
        if args.playlist_cache and args.skip_playlists:
            parser.error("--playlist-cache cannot be combined with --skip-playlists")
        if args.playlist_cache and args.playlist_metadata_only:
            parser.error("--playlist-cache cannot be combined with --playlist-metadata-only")
    if args.command in {"hunt", "duplicates"}:
        if args.duration_tolerance < 0:
            parser.error("--duration-tolerance must be zero or greater")
    if args.command == "duplicates" and args.input and args.library_cache:
        parser.error("--library-cache is only used for fresh duplicate scans; use --input alone for an existing scan")

    if args.command == "session":
        from .session import session_command
        return session_command(args)
    if args.command == "gui":
        from .gui import serve
        return serve(args.port, open_browser=not args.no_browser)
    if args.command == "hunt":
        return hunt_command(args)
    if args.command == "scan":
        return scan_command(args)
    if args.command == "duplicates":
        return duplicates_command(args)
    if args.command == "review":
        return review_command(args)
    if args.command == "decide":
        return decide_command(args)
    if args.command == "plan":
        return plan_command(args)
    if args.command == "apply-playlists":
        return apply_playlists_command(args)
    if args.command == "stage-review":
        if not args.playlist_name.strip():
            parser.error("--playlist-name must not be empty")
        return stage_review_command(args)

    parser.error(f"Unknown command: {args.command}")
    return 2


def hunt_command(args: argparse.Namespace) -> int:
    def progress(message: str) -> None:
        if not args.quiet:
            print(message, file=sys.stderr)

    try:
        playlist_cache, playlist_cache_source = load_playlist_cache_for_run(args, progress, allow_auto=True)
        library_cache = load_library_cache(args) if args.library_cache else None
        if args.clean_history:
            preserve = {Path(playlist_cache_source).resolve()} if playlist_cache_source else set()
            if args.library_cache:
                preserve.add(args.library_cache.resolve())
            removed_count = clean_report_history(args.output_dir, preserve_paths=preserve)
            progress(f"Cleaned {removed_count} old Dupe Hunt report files from {args.output_dir}")
        client = MusicClient()
        scanner = Scanner(client, progress=progress)
        scan_report = scan_for_duplicate_detection(
            args,
            scanner,
            playlist_cache=playlist_cache,
            playlist_cache_source=playlist_cache_source,
            library_cache=library_cache,
        )
        scan_json_path, scan_summary_path = write_reports(scan_report, args.output_dir)
        duplicate_report = build_duplicate_report_from_scan(scan_report, args, source_scan=str(scan_json_path))
        duplicate_json_path, duplicate_summary_path = write_duplicate_reports(duplicate_report, args.output_dir)
        accepted: list[str] = []
        rejected: list[str] = []
        quit_early = False
        if args.accept_all:
            groups_to_review = select_duplicate_groups(duplicate_report, review_filters_from_args(args))
            accepted = [group.group_id for group in groups_to_review]
            progress(f"Automatically accepted {len(accepted)} selected duplicate groups (--accept-all).")
        elif not args.non_interactive:
            groups_to_review = select_duplicate_groups(duplicate_report, review_filters_from_args(args))
            accepted, rejected, quit_early = collect_group_decisions(groups_to_review)
        decision_report = build_decision_report(
            duplicate_report,
            source_duplicate_report=str(duplicate_json_path),
            accepted_group_ids=accepted,
            rejected_group_ids=rejected,
            note=("hunt automatic acceptance (--accept-all)" if args.accept_all else
                  "hunt interactive review" if not args.non_interactive else "hunt non-interactive run"),
        )
        if quit_early:
            decision_report.warnings.append("interactive review quit before all groups were shown")
        decision_json_path, decision_summary_path = write_decision_report(decision_report, args.output_dir)
        cleanup_plan = build_cleanup_plan(
            duplicate_report,
            source_duplicate_report=str(duplicate_json_path),
            decision_report=decision_report,
            source_decision_report=str(decision_json_path),
        )
        cleanup_json_path, cleanup_summary_path = write_cleanup_plan(cleanup_plan, args.output_dir)
        verification_report = verify_cleanup_plan(cleanup_plan, source_cleanup_plan=str(cleanup_json_path))
        verification_json_path, verification_summary_path = write_verification_report(verification_report, args.output_dir)
        playlist_apply_json_path = None
        playlist_apply_summary_path = None
        playlist_apply_report = None
        review_stage_json_path = None
        review_stage_summary_path = None
        review_stage_report = None
        if args.apply_playlists:
            playlist_apply_report = build_playlist_apply_report(
                cleanup_plan,
                source_cleanup_plan=str(cleanup_json_path),
                apply=args.apply,
                client=client if args.apply else None,
            )
            playlist_apply_json_path, playlist_apply_summary_path = write_playlist_apply_report(
                playlist_apply_report,
                args.output_dir,
            )
        if args.stage_review:
            review_stage_report = build_review_stage_report(
                cleanup_plan,
                source_cleanup_plan=str(cleanup_json_path),
                playlist_name=args.playlist_name.strip(),
                apply=args.apply,
                client=client if args.apply else None,
                blocked_group_ids={
                    action.group_id for action in playlist_apply_report.actions
                    if action.status in {"failed", "skipped"}
                } if playlist_apply_report else None,
            )
            review_stage_json_path, review_stage_summary_path = write_review_stage_report(
                review_stage_report,
                args.output_dir,
            )
            if args.apply and args.record_state:
                recorded_count = record_staged_tracks(review_stage_report, args.state_file)
                progress(f"Recorded {recorded_count} staged review tracks in {args.state_file}")
    except MusicClientError as exc:
        print(f"Music.app hunt failed: {exc}", file=sys.stderr)
        print("Check macOS Automation permissions for your terminal app and Music.app.", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"Playlist cache scan report not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Playlist cache scan report is not valid JSON: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Library cache is not usable: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote scan JSON report: {scan_json_path}")
    print(f"Wrote scan summary: {scan_summary_path}")
    print(f"Wrote duplicate JSON report: {duplicate_json_path}")
    print(f"Wrote duplicate summary: {duplicate_summary_path}")
    print(f"Wrote decision JSON: {decision_json_path}")
    print(f"Wrote decision summary: {decision_summary_path}")
    print(f"Wrote cleanup plan JSON: {cleanup_json_path}")
    print(f"Wrote cleanup plan summary: {cleanup_summary_path}")
    print(f"Wrote plan verification JSON: {verification_json_path}")
    print(f"Wrote plan verification summary: {verification_summary_path}")
    if playlist_apply_json_path and playlist_apply_summary_path:
        print(f"Wrote playlist apply JSON: {playlist_apply_json_path}")
        print(f"Wrote playlist apply summary: {playlist_apply_summary_path}")
    if review_stage_json_path and review_stage_summary_path:
        print(f"Wrote review stage JSON: {review_stage_json_path}")
        print(f"Wrote review stage summary: {review_stage_summary_path}")
    print(f"Final status: {verification_report.status}")
    if playlist_apply_report and playlist_apply_report.failed_count:
        return 1
    if review_stage_report and review_stage_report.failed_count:
        return 1
    return 0


def clean_report_history(output_dir: Path, preserve_paths: set[Path] | None = None) -> int:
    if not output_dir.exists():
        return 0
    preserved = {path.resolve() for path in preserve_paths or set()}
    removed: set[Path] = set()
    for pattern in REPORT_HISTORY_PATTERNS:
        for path in output_dir.glob(pattern):
            if not path.is_file() or path in removed:
                continue
            if path.resolve() in preserved:
                continue
            path.unlink()
            removed.add(path)
    return len(removed)


def load_playlist_cache_for_run(
    args: argparse.Namespace,
    progress: Callable[[str], None],
    *,
    allow_auto: bool,
) -> tuple[ScanReport | None, str | None]:
    if args.playlist_cache:
        return load_scan_report(args.playlist_cache), str(args.playlist_cache)
    use_latest = getattr(args, "use_latest_playlist_cache", False)
    if getattr(args, "apply", False) and not getattr(args, "library_cache", None) and not use_latest:
        progress("Collecting live playlist memberships for this write-enabled hunt.")
        return None, None
    if not allow_auto or not args.auto_playlist_cache or args.skip_playlists or args.playlist_metadata_only:
        return None, None

    candidate = find_latest_playlist_cache(
        args.output_dir, progress=progress,
        allow_incomplete=getattr(args, "allow_incomplete_playlist_cache", False),
    )
    if not candidate:
        if use_latest:
            if getattr(args, "library_cache", None):
                raise ValueError("No eligible playlist cache found in --output-dir; refresh playlist data or specify --playlist-cache explicitly.")
            progress("No eligible playlist cache found; collecting live playlist memberships.")
        return None, None
    report = load_scan_report(candidate)
    age = "unknown"
    try:
        captured = datetime.fromisoformat(report.generated_at.replace("Z", "+00:00"))
        if captured.tzinfo is not None:
            hours = max(0, (datetime.now(timezone.utc) - captured).total_seconds()) / 3600
            age = f"{hours:.1f} hours since scan report"
    except ValueError:
        pass
    progress(f"Using newest playlist cache from {candidate} (age: {age})")
    return report, str(candidate)


def find_latest_playlist_cache(
    output_dir: Path, *, progress: Callable[[str], None] | None = None,
    allow_incomplete: bool = False,
) -> Path | None:
    if not output_dir.exists():
        return None
    candidates = sorted(
        output_dir.glob("music_scan_*.json"),
        key=lambda path: (path.stat().st_mtime, path.name),
        reverse=True,
    )
    for candidate in candidates:
        try:
            report = load_scan_report(candidate)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            if progress:
                progress(f"Rejected playlist cache {candidate}: cannot read scan report: {exc}")
            continue
        problems = playlist_cache_problems(report)
        if not problems:
            return candidate
        if allow_incomplete and report.playlists:
            if progress:
                progress(f"WARNING: Using incomplete playlist cache {candidate} by explicit override. Missing memberships cannot be preserved:")
                for problem in problems:
                    progress(f"  - {problem}")
            return candidate
        if progress:
            progress(f"Rejected playlist cache {candidate}:")
            for problem in problems:
                progress(f"  - {problem}")
    return None


def playlist_cache_has_complete_memberships(report: ScanReport) -> bool:
    return not playlist_cache_problems(report)


def playlist_cache_problems(report: ScanReport) -> list[str]:
    problems: list[str] = []
    if not report.playlists:
        problems.append("No playlists were captured.")
    if report.playlist_filter:
        problems.append(f"Scan is scoped to playlist {report.playlist_filter!r}.")
    if len(report.playlists) < report.playlist_count_reported:
        problems.append(f"Only {len(report.playlists)} of {report.playlist_count_reported} reported playlists were captured.")
    for warning in report.warnings:
        if warning.scope.startswith("playlist") and warning.scope != "playlist_cache":
            problems.append(f"{warning.scope}: {warning.message}")
    for playlist in report.playlists:
        if is_review_playlist(playlist):
            continue
        details = [warning.message for warning in playlist.warnings]
        captured = max(len(playlist.track_persistent_ids), len(playlist.track_database_ids))
        if playlist.track_count is None:
            details.append("track count is unknown; membership completeness cannot be checked")
        elif captured < playlist.track_count:
            details.append(f"only {captured} of {playlist.track_count} track membership IDs captured")
        if details:
            problems.append(f"Playlist {playlist.name!r} [{playlist.persistent_id or 'missing ID'}]: " + "; ".join(details))
    return problems


def scan_command(args: argparse.Namespace) -> int:
    def progress(message: str) -> None:
        if not args.quiet:
            print(message, file=sys.stderr)

    try:
        client = MusicClient()
        scanner = Scanner(client, progress=progress)
        playlist_cache = load_scan_report(args.playlist_cache) if args.playlist_cache else None
        report = scanner.scan(
            track_batch_size=args.batch_size,
            playlist_batch_size=args.playlist_batch_size,
            limit=args.limit,
            playlist_limit=args.playlist_limit,
            include_playlists=not args.skip_playlists,
            include_playlist_track_ids=not args.skip_playlists and not args.playlist_metadata_only,
            include_non_local=args.include_non_local,
            artist=args.artist,
            playlist=args.playlist,
            playlist_cache=playlist_cache,
            playlist_cache_source=str(args.playlist_cache) if args.playlist_cache else None,
        )
        json_path, summary_path = write_reports(report, args.output_dir)
    except MusicClientError as exc:
        print(f"Music.app scan failed: {exc}", file=sys.stderr)
        print("Check macOS Automation permissions for your terminal app and Music.app.", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"Playlist cache scan report not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Playlist cache scan report is not valid JSON: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote JSON report: {json_path}")
    print(f"Wrote summary: {summary_path}")
    return 0


def duplicates_command(args: argparse.Namespace) -> int:
    def progress(message: str) -> None:
        if not args.quiet:
            print(message, file=sys.stderr)

    try:
        if args.input:
            scan_report = load_scan_report(args.input)
            if args.playlist_cache:
                playlist_cache = load_scan_report(args.playlist_cache)
                apply_playlist_cache(scan_report, playlist_cache, str(args.playlist_cache))
            if args.exclude_staged:
                excluded_count = filter_scan_report_staged_tracks(scan_report, args.state_file)
                scan_report.warnings.append(
                    ScanWarning(
                        scope="state",
                        item_id=str(args.state_file),
                        message=f"excluded {excluded_count} tracks already staged for review",
                    )
                )
            source_scan = str(args.input)
        else:
            client = MusicClient()
            scanner = Scanner(client, progress=progress)
            playlist_cache, playlist_cache_source = load_playlist_cache_for_run(args, progress, allow_auto=True)
            library_cache = load_library_cache(args) if args.library_cache else None
            scan_report = scan_for_duplicate_detection(
                args,
                scanner,
                playlist_cache=playlist_cache,
                playlist_cache_source=playlist_cache_source,
                library_cache=library_cache,
            )
            source_scan = None
        duplicate_report = build_duplicate_report_from_scan(scan_report, args, source_scan=source_scan)
        json_path, summary_path = write_duplicate_reports(duplicate_report, args.output_dir)
    except FileNotFoundError as exc:
        print(f"Input scan report not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Input scan report is not valid JSON: {exc}", file=sys.stderr)
        return 1
    except MusicClientError as exc:
        print(f"Music.app scan failed: {exc}", file=sys.stderr)
        print("Check macOS Automation permissions for your terminal app and Music.app.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Library cache is not usable: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote duplicate JSON report: {json_path}")
    print(f"Wrote duplicate summary: {summary_path}")
    return 0


def load_scan_report(path: Path) -> ScanReport:
    return ScanReport.from_mapping(json.loads(path.read_text(encoding="utf-8")))


def load_library_cache(args: argparse.Namespace) -> ScanReport:
    report = load_scan_report(args.library_cache)
    validate_library_cache(report, args.library_cache, allow_partial=args.allow_partial_library_cache)
    return report


def validate_library_cache(report: ScanReport, source: Path, *, allow_partial: bool) -> None:
    problems: list[str] = []
    if report.artist_filter:
        problems.append(f"it is scoped to artist {report.artist_filter!r}")
    if report.playlist_filter:
        problems.append(f"it is scoped to playlist {report.playlist_filter!r}")

    expected_track_count = report.track_count_reported if report.include_non_local else report.local_track_count_reported
    if expected_track_count and report.scanned_track_count < expected_track_count:
        problems.append(
            f"it contains {report.scanned_track_count} tracks but Music.app reported {expected_track_count}"
        )

    timeout_count = sum(1 for warning in report.warnings if "timed out" in warning.message.lower())
    if timeout_count:
        problems.append(f"it has {timeout_count} timeout warnings")

    if problems and not allow_partial:
        detail = "; ".join(problems)
        raise ValueError(
            f"{source} does not look like a complete full-library cache: {detail}. "
            "Create a new cache with `dupe-hunt scan --output-dir cache` "
            "or `dupe-hunt scan --include-cloud --output-dir cache`. "
            "Use --allow-partial-library-cache only for deliberate testing."
        )


def apply_playlist_cache(scan_report: ScanReport, playlist_cache: ScanReport, source: str) -> None:
    scan_report.playlists = playlist_cache.playlists
    Scanner._attach_memberships(scan_report.tracks, scan_report.playlists)
    scan_report.playlist_cache_source = source
    scan_report.warnings.append(
        ScanWarning(
            scope="playlist_cache",
            item_id=source,
            message="playlist memberships were reused from a previous scan",
        )
    )


def scan_for_duplicate_detection(
    args: argparse.Namespace,
    scanner: Scanner,
    *,
    playlist_cache: ScanReport | None,
    playlist_cache_source: str | None,
    library_cache: ScanReport | None,
) -> ScanReport:
    if library_cache:
        scan_report = scan_from_library_cache(
            args,
            scanner,
            library_cache=library_cache,
            playlist_cache=playlist_cache,
            playlist_cache_source=playlist_cache_source,
        )
    else:
        scan_report = scanner.scan(
            track_batch_size=args.batch_size,
            playlist_batch_size=args.playlist_batch_size,
            limit=args.limit,
            playlist_limit=args.playlist_limit,
            include_playlists=not args.skip_playlists,
            include_playlist_track_ids=not args.skip_playlists and not args.playlist_metadata_only,
            include_non_local=args.include_non_local,
            artist=args.artist,
            playlist=args.playlist,
            playlist_against_library=bool(args.playlist),
            playlist_cache=playlist_cache,
            playlist_cache_source=playlist_cache_source,
        )
    if args.exclude_staged:
        excluded_count = filter_scan_report_staged_tracks(scan_report, args.state_file)
        scan_report.warnings.append(
            ScanWarning(
                scope="state",
                item_id=str(args.state_file),
                message=f"excluded {excluded_count} tracks already staged for review",
            )
        )
    return scan_report


def scan_from_library_cache(
    args: argparse.Namespace,
    scanner: Scanner,
    *,
    library_cache: ScanReport,
    playlist_cache: ScanReport | None,
    playlist_cache_source: str | None,
) -> ScanReport:
    scan_report = deepcopy(library_cache)
    library_cache_source = str(args.library_cache)
    scan_report.generated_at = utc_now_iso()
    scan_report.warnings.append(
        ScanWarning(
            scope="library_cache",
            item_id=library_cache_source,
            message="library tracks were reused from a previous scan",
        )
    )

    if not args.include_non_local and scan_report.include_non_local:
        before = len(scan_report.tracks)
        scan_report.tracks = [track for track in scan_report.tracks if is_local_track(track)]
        scan_report.include_non_local = False
        scan_report.warnings.append(
            ScanWarning(
                scope="library_cache",
                item_id=library_cache_source,
                message=f"filtered {before - len(scan_report.tracks)} non-local/cloud tracks from cached library",
            )
        )
    elif args.include_non_local and not scan_report.include_non_local:
        scan_report.warnings.append(
            ScanWarning(
                scope="library_cache",
                item_id=library_cache_source,
                message="library cache did not include non-local/cloud tracks",
            )
        )

    if args.artist:
        artist = args.artist.strip().casefold()
        scan_report.tracks = [
            track
            for track in scan_report.tracks
            if (track.artist or "").casefold() == artist or (track.album_artist or "").casefold() == artist
        ]
        scan_report.artist_filter = args.artist.strip()
        scan_report.playlist_filter = None
        scan_report.playlist_seed_persistent_ids = []
        scan_report.playlist_seed_database_ids = []

    if args.playlist:
        seed_report = scanner.scan(
            track_batch_size=args.batch_size,
            playlist_batch_size=args.playlist_batch_size,
            limit=args.limit,
            playlist_limit=args.playlist_limit,
            include_playlists=not args.skip_playlists,
            include_playlist_track_ids=not args.skip_playlists and not args.playlist_metadata_only,
            include_non_local=args.include_non_local,
            playlist=args.playlist,
            playlist_cache=playlist_cache,
            playlist_cache_source=playlist_cache_source,
        )
        scan_report.artist_filter = None
        scan_report.playlist_filter = seed_report.playlist_filter
        scan_report.playlist_seed_persistent_ids = seed_report.playlist_seed_persistent_ids
        scan_report.playlist_seed_database_ids = seed_report.playlist_seed_database_ids
        scan_report.warnings.extend(seed_report.warnings)
        if not seed_report.playlist_seed_persistent_ids and not seed_report.playlist_seed_database_ids:
            scan_report.warnings.append(
                ScanWarning(
                    scope="playlist_seed",
                    item_id=args.playlist,
                    message="playlist seed contained no tracks",
                )
            )
        merge_playlist_sources(scan_report, seed_report, playlist_cache, playlist_cache_source)
    elif playlist_cache:
        apply_playlist_cache(scan_report, playlist_cache, playlist_cache_source or "<scan report>")
    else:
        Scanner._attach_memberships(scan_report.tracks, scan_report.playlists)

    if args.limit is not None and not args.playlist:
        scan_report.tracks = scan_report.tracks[: args.limit]
        Scanner._attach_memberships(scan_report.tracks, scan_report.playlists)
    return scan_report


def merge_playlist_sources(
    scan_report: ScanReport,
    seed_report: ScanReport,
    playlist_cache: ScanReport | None,
    playlist_cache_source: str | None,
) -> None:
    playlists = list(playlist_cache.playlists if playlist_cache else scan_report.playlists)
    seen = {playlist.persistent_id for playlist in playlists if playlist.persistent_id}
    for playlist in seed_report.playlists:
        if playlist.persistent_id and playlist.persistent_id in seen:
            continue
        playlists.append(playlist)
        if playlist.persistent_id:
            seen.add(playlist.persistent_id)
    scan_report.playlists = playlists
    if playlist_cache and playlist_cache_source:
        scan_report.playlist_cache_source = playlist_cache_source
        scan_report.warnings.append(
            ScanWarning(
                scope="playlist_cache",
                item_id=playlist_cache_source,
                message="playlist memberships were reused from a previous scan",
            )
        )
    Scanner._attach_memberships(scan_report.tracks, scan_report.playlists)


def is_local_track(track) -> bool:
    return track.track_class == "fileTrack"


def filter_scan_report_staged_tracks(scan_report: ScanReport, state_file: Path) -> int:
    state = load_state(state_file)
    staged_ids = state.staged_persistent_ids
    if not staged_ids:
        return 0
    before = len(scan_report.tracks)
    scan_report.tracks = [
        track for track in scan_report.tracks if not track.persistent_id or track.persistent_id not in staged_ids
    ]
    scan_report.playlist_seed_persistent_ids = [
        persistent_id for persistent_id in scan_report.playlist_seed_persistent_ids if persistent_id not in staged_ids
    ]
    Scanner._attach_memberships(scan_report.tracks, scan_report.playlists)
    return before - len(scan_report.tracks)


def record_staged_tracks(report, state_file: Path) -> int:
    state = load_state(state_file)
    recorded_count = record_review_stage_report(state, report)
    write_state(state, state_file)
    return recorded_count


def build_duplicate_report_from_scan(
    scan_report: ScanReport,
    args: argparse.Namespace,
    *,
    source_scan: str | None,
) -> DuplicateReport:
    groups = find_duplicate_groups(
        scan_report,
        duration_tolerance=args.duration_tolerance,
        allow_trailing_number_duplicates=args.allow_trailing_number_duplicates,
        master_preference=args.master_preference,
        allow_different_albums=args.allow_different_albums,
        loose_title_matching=args.loose_title_matching,
        verify_master_files=args.verify_master_files,
    )
    groups = filter_groups_to_playlist_seed(scan_report, groups)
    return DuplicateReport(
        generated_at=utc_now_iso(),
        source_scan=source_scan,
        scan_generated_at=scan_report.generated_at,
        artist_filter=scan_report.artist_filter,
        playlist_filter=scan_report.playlist_filter,
        include_non_local=scan_report.include_non_local,
        allow_trailing_number_duplicates=args.allow_trailing_number_duplicates,
        allow_different_albums=args.allow_different_albums,
        loose_title_matching=args.loose_title_matching,
        master_preference=args.master_preference,
        groups=groups,
        warnings=_duplicate_warnings(scan_report),
    )


def filter_groups_to_playlist_seed(scan_report: ScanReport, groups):
    seed_persistent_ids = set(scan_report.playlist_seed_persistent_ids)
    seed_database_ids = set(scan_report.playlist_seed_database_ids)
    if not seed_persistent_ids and not seed_database_ids:
        return groups
    return [
        group
        for group in groups
        if any(
            item.track.persistent_id in seed_persistent_ids
            or (item.track.database_id is not None and item.track.database_id in seed_database_ids)
            for item in group.tracks
        )
    ]


def review_command(args: argparse.Namespace) -> int:
    try:
        report = load_duplicate_report(args.input)
    except FileNotFoundError as exc:
        print(f"Duplicate report not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Duplicate report is not valid JSON: {exc}", file=sys.stderr)
        return 1

    print(
        render_review(
            report,
            group_id=args.group,
            only_warnings=args.only_warnings,
            confidences=split_arg_values(args.confidence),
            has_playlists=args.has_playlists,
            missing_location=args.missing_location,
            cloud=args.cloud,
            local=args.local,
            search=args.search,
            limit=args.limit,
            output_format=args.format,
        ),
        end="",
    )
    return 0


def load_duplicate_report(path: Path) -> DuplicateReport:
    return DuplicateReport.from_mapping(json.loads(path.read_text(encoding="utf-8")))


def review_filters_from_args(args: argparse.Namespace) -> ReviewFilters:
    return ReviewFilters(
        group_id=getattr(args, "group", None),
        only_warnings=args.only_warnings,
        confidences=split_arg_values(args.confidence),
        has_playlists=args.has_playlists,
        missing_location=args.missing_location,
        cloud=args.cloud,
        local=args.local,
        search=args.search,
        limit=getattr(args, "review_limit", None) if hasattr(args, "review_limit") else args.limit,
    )


def split_arg_values(values: list[str]) -> list[str]:
    split_values: list[str] = []
    for value in values:
        split_values.extend(item.strip() for item in value.split(",") if item.strip())
    return split_values


def load_decision_report(path: Path) -> DecisionReport:
    return DecisionReport.from_mapping(json.loads(path.read_text(encoding="utf-8")))


def load_cleanup_plan(path: Path):
    from .models import CleanupPlan

    return CleanupPlan.from_mapping(json.loads(path.read_text(encoding="utf-8")))


def decide_command(args: argparse.Namespace) -> int:
    try:
        duplicate_report = load_duplicate_report(args.input)
        report = build_decision_report(
            duplicate_report,
            source_duplicate_report=str(args.input),
            accepted_group_ids=args.accept,
            rejected_group_ids=args.reject,
            note=args.note,
        )
        json_path, summary_path = write_decision_report(report, args.output_dir)
    except FileNotFoundError as exc:
        print(f"Duplicate report not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Duplicate report is not valid JSON: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote decision JSON: {json_path}")
    print(f"Wrote decision summary: {summary_path}")
    if report.warnings:
        for warning in report.warnings:
            print(f"Warning: {warning}", file=sys.stderr)
        return 2
    return 0


def plan_command(args: argparse.Namespace) -> int:
    try:
        duplicate_report = load_duplicate_report(args.input)
        decision_report = load_decision_report(args.decisions) if args.decisions else None
        plan = build_cleanup_plan(
            duplicate_report,
            source_duplicate_report=str(args.input),
            decision_report=decision_report,
            source_decision_report=str(args.decisions) if args.decisions else None,
        )
        json_path, summary_path = write_cleanup_plan(plan, args.output_dir)
    except FileNotFoundError as exc:
        print(f"Input report not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Duplicate report is not valid JSON: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote cleanup plan JSON: {json_path}")
    print(f"Wrote cleanup plan summary: {summary_path}")
    return 0


def apply_playlists_command(args: argparse.Namespace) -> int:
    try:
        plan = load_cleanup_plan(args.input)
        client = MusicClient() if args.apply else None
        report = build_playlist_apply_report(
            plan,
            source_cleanup_plan=str(args.input),
            apply=args.apply,
            client=client,
        )
        json_path, summary_path = write_playlist_apply_report(report, args.output_dir)
    except FileNotFoundError as exc:
        print(f"Cleanup plan not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Cleanup plan is not valid JSON: {exc}", file=sys.stderr)
        return 1
    except MusicClientError as exc:
        print(f"Music.app playlist apply failed: {exc}", file=sys.stderr)
        print("Check macOS Automation permissions for your terminal app and Music.app.", file=sys.stderr)
        return 1

    print(f"Wrote playlist apply JSON: {json_path}")
    print(f"Wrote playlist apply summary: {summary_path}")
    if report.failed_count:
        return 1
    return 0


def stage_review_command(args: argparse.Namespace) -> int:
    try:
        plan = load_cleanup_plan(args.input)
        client = MusicClient() if args.apply else None
        report = build_review_stage_report(
            plan,
            source_cleanup_plan=str(args.input),
            playlist_name=args.playlist_name.strip(),
            apply=args.apply,
            client=client,
        )
        json_path, summary_path = write_review_stage_report(report, args.output_dir)
        if args.apply and args.record_state:
            recorded_count = record_staged_tracks(report, args.state_file)
    except FileNotFoundError as exc:
        print(f"Cleanup plan not found: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Cleanup plan is not valid JSON: {exc}", file=sys.stderr)
        return 1
    except MusicClientError as exc:
        print(f"Music.app review staging failed: {exc}", file=sys.stderr)
        print("Check macOS Automation permissions for your terminal app and Music.app.", file=sys.stderr)
        return 1

    print(f"Wrote review stage JSON: {json_path}")
    print(f"Wrote review stage summary: {summary_path}")
    if args.apply and args.record_state:
        print(f"Recorded staged review tracks: {recorded_count}")
        print(f"Updated state file: {args.state_file}")
    if report.failed_count:
        return 1
    return 0


def _duplicate_warnings(scan_report: ScanReport) -> list[str]:
    warnings = []
    if scan_report.warnings:
        warnings.append(f"source scan had {len(scan_report.warnings)} top-level warnings")
    playlist_warning_count = sum(len(playlist.warnings) for playlist in scan_report.playlists)
    if playlist_warning_count:
        warnings.append(f"source scan had {playlist_warning_count} playlist warnings")
    track_warning_count = sum(len(track.warnings) + (1 if track.location_error else 0) for track in scan_report.tracks)
    if track_warning_count:
        warnings.append(f"source scan had {track_warning_count} track warnings/location errors")
    return warnings
