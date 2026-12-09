"""Persistent, explicitly applied batches over a frozen duplicate report."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import fcntl
import json
from pathlib import Path
import sys
from uuid import uuid4

from .decision import build_decision_report
from .hunt import collect_group_decisions
from .models import DuplicateReport, utc_now_iso
from .music_client import MusicClient, MusicClientError
from .planner import build_cleanup_plan
from .plan_report import write_cleanup_plan
from .playlist_applier import build_playlist_apply_report
from .playlist_apply_report import write_playlist_apply_report
from .review_stager import build_review_stage_report
from .review_stage_report import write_review_stage_report
from .state import load_state, record_review_stage_report, write_state


def save(path: Path, data: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def session_command(args) -> int:
    directory = args.directory.resolve()
    try:
        if args.session_command == "start":
            return start_session(args, directory)
        if not (directory / "session.json").is_file():
            raise ValueError("No session.json found in this directory.")
        with (directory / ".lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("This session is already open in another process.") from None
            path = directory / "session.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            report = DuplicateReport.from_mapping(json.loads((directory / "candidates.json").read_text()))
            if args.session_command == "next":
                review_batch(args, path, data, report)
            elif args.session_command == "apply":
                apply_batch(args, path, data, report)
            elif args.session_command == "defer":
                if data["groups"].get(args.group) != "accepted":
                    raise ValueError("Only pending accepted groups can be deferred.")
                data["groups"][args.group] = "deferred"
                save(path, data)
                print("Group deferred. Any playlist additions or partial staging already performed remain in place.")
            print_status(data)
        return 0
    except (OSError, ValueError, MusicClientError) as exc:
        print(f"Session could not continue: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("Review interrupted. Previously recorded decisions are saved; resume with session next.")
        return 1


def start_session(args, directory: Path) -> int:
    from .cli import (load_library_cache, playlist_cache_problems,
                      build_duplicate_report_from_scan, filter_scan_report_staged_tracks)
    if not args.library_cache:
        raise ValueError("session start requires --library-cache PATH.")
    if args.allow_partial_library_cache or not args.verify_master_files:
        raise ValueError("Sessions require a complete cache and master-file verification.")
    if args.duration_tolerance < 0:
        raise ValueError("Duration tolerance must be zero or greater.")
    if directory.exists():
        raise ValueError("Choose a new session directory; existing sessions are never overwritten.")
    scan = load_library_cache(args)
    problems = playlist_cache_problems(scan)
    if problems:
        raise ValueError("Complete playlist memberships are required:\n" + "\n".join(problems))
    if args.include_non_local and not scan.include_non_local:
        raise ValueError("The cache does not include cloud tracks. Build a cloud-inclusive cache first.")
    if not args.include_non_local:
        scan.tracks = [track for track in scan.tracks if track.track_class == "fileTrack"]
        scan.include_non_local = False
    if args.exclude_staged:
        filter_scan_report_staged_tracks(scan, args.state_file)
    report = build_duplicate_report_from_scan(scan, args, source_scan=str(args.library_cache.resolve()))
    data = {
        "version": 1, "created_at": utc_now_iso(),
        "source_cache": str(args.library_cache.resolve()),
        "source_scan_generated_at": scan.generated_at,
        "settings": {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
        "state_file": str(args.state_file.resolve()),
        "groups": {group.group_id: "unreviewed" for group in report.groups},
        "history": [],
    }
    directory.mkdir(parents=True)
    save(directory / "candidates.json", asdict(report))
    save(directory / "session.json", data)
    print(f"Created session: {directory}")
    print("Snapshot is fixed. After broader library or playlist changes, create a new session from a refreshed cache.")
    print_status(data)
    return 0


def print_status(data: dict) -> None:
    counts = Counter(data["groups"].values())
    print("Session groups: " + ", ".join(f"{name}={counts[name]}" for name in
          ("unreviewed", "deferred", "rejected", "accepted", "staged")))
    if counts["accepted"]:
        print("Accepted groups await successful application/staging. Use session apply (dry-run), then session apply --apply.")
        print("Pending group IDs: " + ", ".join(key for key, value in data["groups"].items() if value == "accepted"))
    elif not counts["unreviewed"]:
        print("No unreviewed groups remain. Deferred/rejected groups and unmatched recordings may still exist; staged does not mean deleted.")


def review_batch(args, path: Path, data: dict, report: DuplicateReport) -> None:
    if args.batch_size <= 0:
        raise ValueError("--batch-size must be greater than zero.")
    if "accepted" in data["groups"].values():
        raise ValueError("Apply the pending accepted batch before starting another review batch.")
    wanted = "deferred" if args.revisit_deferred else "unreviewed"
    groups = [group for group in report.groups if data["groups"][group.group_id] == wanted][:args.batch_size]
    for index, group in enumerate(groups, 1):
        print(f"Batch group {index}/{len(groups)}")
        accepted, rejected, quit_early = collect_group_decisions([group])
        if quit_early:
            break
        data["groups"][group.group_id] = "accepted" if accepted else "rejected" if rejected else "deferred"
        save(path, data)
    print("Decisions saved. No Music.app writes were made.")


def apply_batch(args, path: Path, data: dict, report: DuplicateReport) -> None:
    accepted = [key for key, status in data["groups"].items() if status == "accepted"]
    if not accepted:
        print("No accepted groups await application.")
        return
    decisions = build_decision_report(report, accepted_group_ids=accepted)
    plan = build_cleanup_plan(report, decision_report=decisions)
    output = path.parent / "batches" / uuid4().hex
    output.mkdir(parents=True)
    plan_path, _ = write_cleanup_plan(plan, output)
    # Fail before Music.app writes if the persistent staging state cannot be read.
    state = load_state(Path(data["state_file"])) if args.apply else None
    client = MusicClient() if args.apply else None
    # Recheck master files before any writes, including when retrying an old batch.
    unsafe = {group.group_id for group in plan.groups
              if not group.master or not group.master.location or not Path(group.master.location).is_file()}
    safe_plan = build_cleanup_plan(report, decision_report=build_decision_report(
        report, accepted_group_ids=[key for key in accepted if key not in unsafe]))
    playlist_report = build_playlist_apply_report(safe_plan, source_cleanup_plan=str(plan_path),
                                                 apply=args.apply, client=client)
    write_playlist_apply_report(playlist_report, output)
    blocked = unsafe | {action.group_id for action in playlist_report.actions if action.status in {"failed", "skipped"}}
    stage_report = build_review_stage_report(plan, source_cleanup_plan=str(plan_path),
                                             apply=args.apply, client=client, blocked_group_ids=blocked)
    write_review_stage_report(stage_report, output)
    if args.apply:
        record_review_stage_report(state, stage_report)
        write_state(state, Path(data["state_file"]))
        for key in accepted:
            actions = [action for action in stage_report.actions if action.group_id == key]
            if actions and all(action.status in {"applied", "already_present"} for action in actions):
                data["groups"][key] = "staged"
    data["history"].append({"at": utc_now_iso(), "applied": args.apply, "reports": str(output),
                            "groups": accepted, "blocked_groups": sorted(blocked)})
    save(path, data)
    print(f"Batch reports: {output}")
    print("Inspect playlist and staging results before manual deletion. Failed groups remain pending for retry.")
