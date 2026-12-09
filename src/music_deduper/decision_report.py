from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import DecisionReport


def write_decision_report(
    report: DecisionReport,
    output_dir: Path,
    prefix: str = "duplicate_decisions",
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = report.generated_at.replace("-", "").replace(":", "").split(".")[0].replace("T", "_")
    json_path = output_dir / f"{prefix}_{stamp}.json"
    summary_path = output_dir / f"{prefix}_{stamp}_summary.txt"

    json_path.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(build_decision_summary(report), encoding="utf-8")
    return json_path, summary_path


def build_decision_summary(report: DecisionReport) -> str:
    lines = [
        "Dupe Hunt Duplicate Decision Summary",
        "====================================",
        f"Generated at: {report.generated_at}",
        f"Source duplicate report: {report.source_duplicate_report or '<unknown>'}",
        f"Duplicate report generated at: {report.duplicate_report_generated_at}",
        f"Dry run: {'yes' if report.dry_run else 'no'}",
        f"Accepted groups: {report.accepted_count}",
        f"Rejected groups: {report.rejected_count}",
        f"Unresolved groups: {report.unresolved_count}",
        f"Invalid group IDs: {len(report.invalid_group_ids)}",
        "",
        "Safety:",
        "- This is a read-only decision record.",
        "- No Music.app or file changes were made.",
    ]

    if report.warnings:
        lines.extend(["", "Warnings:", *[f"- {warning}" for warning in report.warnings]])

    if report.decisions:
        lines.append("")
        lines.append("Decisions:")
        for decision in report.decisions:
            suffix = f" ({decision.note})" if decision.note else ""
            lines.append(f"- {decision.decision}: {decision.group_id}{suffix}")

    if report.unresolved_group_ids:
        lines.append("")
        lines.append("Unresolved group IDs:")
        lines.extend(f"- {group_id}" for group_id in report.unresolved_group_ids[:100])
        if len(report.unresolved_group_ids) > 100:
            lines.append(f"- ... {len(report.unresolved_group_ids) - 100} more")

    return "\n".join(lines) + "\n"
