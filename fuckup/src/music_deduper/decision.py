from __future__ import annotations

from .models import DecisionReport, DuplicateReport, GroupDecision, utc_now_iso


def build_decision_report(
    duplicate_report: DuplicateReport,
    *,
    source_duplicate_report: str | None = None,
    accepted_group_ids: list[str] | None = None,
    rejected_group_ids: list[str] | None = None,
    note: str | None = None,
) -> DecisionReport:
    accepted = _normalize_ids(accepted_group_ids or [])
    rejected = _normalize_ids(rejected_group_ids or [])
    known_ids = {group.group_id for group in duplicate_report.groups}
    invalid = sorted((accepted | rejected) - known_ids)
    conflicts = sorted(accepted & rejected)
    accepted -= set(conflicts)
    rejected -= set(conflicts)

    decisions = [
        GroupDecision(group_id=group_id, decision="accept", note=note)
        for group_id in sorted(accepted & known_ids)
    ]
    decisions.extend(
        GroupDecision(group_id=group_id, decision="reject", note=note)
        for group_id in sorted(rejected & known_ids)
    )
    decided_ids = {decision.group_id for decision in decisions}
    unresolved = [group.group_id for group in duplicate_report.groups if group.group_id not in decided_ids]
    warnings = []
    if conflicts:
        warnings.append(f"group IDs cannot be both accepted and rejected: {', '.join(conflicts)}")
    if invalid:
        warnings.append(f"group IDs were not found in duplicate report: {', '.join(invalid)}")

    return DecisionReport(
        generated_at=utc_now_iso(),
        source_duplicate_report=source_duplicate_report,
        duplicate_report_generated_at=duplicate_report.generated_at,
        dry_run=True,
        decisions=decisions,
        unresolved_group_ids=unresolved,
        invalid_group_ids=invalid,
        warnings=warnings,
    )


def _normalize_ids(group_ids: list[str]) -> set[str]:
    normalized = set()
    for value in group_ids:
        for item in value.split(","):
            group_id = item.strip()
            if group_id:
                normalized.add(group_id)
    return normalized
