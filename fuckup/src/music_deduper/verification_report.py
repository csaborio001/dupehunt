from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import PlanVerificationReport


def write_verification_report(
    report: PlanVerificationReport,
    output_dir: Path,
    prefix: str = "plan_verification",
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = report.generated_at.replace("-", "").replace(":", "").split(".")[0].replace("T", "_")
    json_path = output_dir / f"{prefix}_{stamp}.json"
    summary_path = output_dir / f"{prefix}_{stamp}_summary.txt"

    json_path.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(build_verification_summary(report), encoding="utf-8")
    return json_path, summary_path


def build_verification_summary(report: PlanVerificationReport) -> str:
    lines = [
        "Dupe Hunt Plan Verification Summary",
        "===================================",
        f"Generated at: {report.generated_at}",
        f"Source cleanup plan: {report.source_cleanup_plan or '<in-memory plan>'}",
        f"Cleanup plan generated at: {report.cleanup_plan_generated_at}",
        f"Status: {report.status}",
        f"Dry run: {'yes' if report.dry_run else 'no'}",
        f"Groups checked: {report.group_count}",
        f"Issues: {report.issue_count}",
        f"Blockers: {report.blocker_count}",
        f"Warnings: {report.warning_count}",
        "",
        "Safety:",
        "- This is a read-only verification report.",
        "- No Music.app or file changes were made.",
    ]
    if report.issues:
        lines.append("")
        lines.append("Issues:")
        for issue in report.issues:
            scope = issue.group_id or "global"
            lines.append(f"- {issue.severity.upper()} [{scope}]: {issue.message}")
    return "\n".join(lines) + "\n"
