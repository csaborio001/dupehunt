from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .decision import build_decision_report
from .decision_report import write_decision_report
from .duplicate_detector import find_duplicate_groups
from .duplicate_report import write_duplicate_reports
from .hunt import collect_group_decisions
from .models import DecisionReport, DuplicateReport, ScanReport, utc_now_iso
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
from .verification import verify_cleanup_plan
from .verification_report import write_verification_report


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
  dupe-hunt hunt --artist "Quarterflash" --allow-different-albums --apply-playlists --stage-review --apply
  dupe-hunt scan --artist "Counting Crows"
  dupe-hunt scan --artist "Radio Lingua Network" --skip-playlists
  dupe-hunt duplicates --artist "Radio Lingua Network" --allow-trailing-number-duplicates
  dupe-hunt duplicates --artist "Counting Crows" --allow-different-albums
  dupe-hunt duplicates --artist "Counting Crows" --include-cloud --prefer-cloud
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

    hunt = subparsers.add_parser(
        "hunt",
        help="Run a read-only scan, duplicate detection, interactive decision review, and cleanup plan.",
    )
    _add_scan_arguments(hunt, fresh_scan_label=False)
    _add_duplicate_detection_arguments(hunt, fresh_scan_label=False)
    _add_review_filter_arguments(hunt, limit_option="--review-limit", limit_dest="review_limit")
    hunt.add_argument(
        "--non-interactive",
        action="store_true",
        help="Write scan, duplicate, decision, cleanup plan, and verification reports without prompting.",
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
        "--playlist-metadata-only",
        action="store_true",
        help="Scan playlists without reading their track memberships.",
    )
    parser.add_argument("--quiet", action="store_true", help="Reduce progress output.")


def _add_duplicate_detection_arguments(parser: argparse.ArgumentParser, *, fresh_scan_label: bool) -> None:
    del fresh_scan_label
    parser.add_argument("--duration-tolerance", type=int, default=2, help="Allowed duration difference in seconds.")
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
    if args.command in {"hunt", "duplicates"}:
        if args.duration_tolerance < 0:
            parser.error("--duration-tolerance must be zero or greater")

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
        client = MusicClient()
        scanner = Scanner(client, progress=progress)
        scan_report = scanner.scan(
            track_batch_size=args.batch_size,
            playlist_batch_size=args.playlist_batch_size,
            limit=args.limit,
            playlist_limit=args.playlist_limit,
            include_playlists=not args.skip_playlists,
            include_playlist_track_ids=not args.skip_playlists and not args.playlist_metadata_only,
            include_non_local=args.include_non_local,
            artist=args.artist,
        )
        scan_json_path, scan_summary_path = write_reports(scan_report, args.output_dir)
        duplicate_report = build_duplicate_report_from_scan(scan_report, args, source_scan=str(scan_json_path))
        duplicate_json_path, duplicate_summary_path = write_duplicate_reports(duplicate_report, args.output_dir)
        accepted: list[str] = []
        rejected: list[str] = []
        quit_early = False
        if not args.non_interactive:
            groups_to_review = select_duplicate_groups(duplicate_report, review_filters_from_args(args))
            accepted, rejected, quit_early = collect_group_decisions(groups_to_review)
        decision_report = build_decision_report(
            duplicate_report,
            source_duplicate_report=str(duplicate_json_path),
            accepted_group_ids=accepted,
            rejected_group_ids=rejected,
            note="hunt interactive review" if not args.non_interactive else "hunt non-interactive run",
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
            )
            review_stage_json_path, review_stage_summary_path = write_review_stage_report(
                review_stage_report,
                args.output_dir,
            )
    except MusicClientError as exc:
        print(f"Music.app hunt failed: {exc}", file=sys.stderr)
        print("Check macOS Automation permissions for your terminal app and Music.app.", file=sys.stderr)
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


def scan_command(args: argparse.Namespace) -> int:
    def progress(message: str) -> None:
        if not args.quiet:
            print(message, file=sys.stderr)

    try:
        client = MusicClient()
        scanner = Scanner(client, progress=progress)
        report = scanner.scan(
            track_batch_size=args.batch_size,
            playlist_batch_size=args.playlist_batch_size,
            limit=args.limit,
            playlist_limit=args.playlist_limit,
            include_playlists=not args.skip_playlists,
            include_playlist_track_ids=not args.skip_playlists and not args.playlist_metadata_only,
            include_non_local=args.include_non_local,
            artist=args.artist,
        )
        json_path, summary_path = write_reports(report, args.output_dir)
    except MusicClientError as exc:
        print(f"Music.app scan failed: {exc}", file=sys.stderr)
        print("Check macOS Automation permissions for your terminal app and Music.app.", file=sys.stderr)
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
            source_scan = str(args.input)
        else:
            client = MusicClient()
            scanner = Scanner(client, progress=progress)
            scan_report = scanner.scan(
                track_batch_size=args.batch_size,
                playlist_batch_size=args.playlist_batch_size,
                limit=args.limit,
                playlist_limit=args.playlist_limit,
                include_playlists=not args.skip_playlists,
                include_playlist_track_ids=not args.skip_playlists and not args.playlist_metadata_only,
                include_non_local=args.include_non_local,
                artist=args.artist,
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

    print(f"Wrote duplicate JSON report: {json_path}")
    print(f"Wrote duplicate summary: {summary_path}")
    return 0


def load_scan_report(path: Path) -> ScanReport:
    return ScanReport.from_mapping(json.loads(path.read_text(encoding="utf-8")))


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
    )
    return DuplicateReport(
        generated_at=utc_now_iso(),
        source_scan=source_scan,
        scan_generated_at=scan_report.generated_at,
        artist_filter=scan_report.artist_filter,
        include_non_local=scan_report.include_non_local,
        allow_trailing_number_duplicates=args.allow_trailing_number_duplicates,
        allow_different_albums=args.allow_different_albums,
        master_preference=args.master_preference,
        groups=groups,
        warnings=_duplicate_warnings(scan_report),
    )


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
