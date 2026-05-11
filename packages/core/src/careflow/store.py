from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import yaml

from careflow.state import SCHEMA_VERSION, Transition, append_event, state_root


class StateConflictError(RuntimeError):
    pass


@contextmanager
def state_lock(name: str) -> Iterator[None]:
    locks = state_root() / "locks"
    locks.mkdir(parents=True, exist_ok=True)
    path = locks / f"{name}.lock"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise StateConflictError(f"state lock is already held: {path}") from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_utc_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _write_yaml(path: Path, data: dict[str, object]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=True), encoding="utf-8")
    return path


def _read_yaml(path: Path) -> dict[str, object]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"state artifact must be a mapping: {path}")
    return data


def case_path(case_id: str) -> Path:
    return state_root() / "cases" / case_id / "chart.yaml"


def assignment_path(case_id: str, assignment_id: str) -> Path:
    return state_root() / "cases" / case_id / "assignments" / f"{assignment_id}.yaml"


def plan_path(case_id: str, plan_id: str) -> Path:
    return state_root() / "cases" / case_id / "plans" / f"{plan_id}.yaml"


def incident_path(case_id: str, incident_id: str) -> Path:
    return state_root() / "cases" / case_id / "incidents" / f"{incident_id}.yaml"


def rca_path(case_id: str, rca_id: str) -> Path:
    return state_root() / "cases" / case_id / "rca" / f"{rca_id}.yaml"


def evidence_path(case_id: str, evidence_id: str) -> Path:
    return state_root() / "cases" / case_id / "evidence" / f"{evidence_id}.yaml"


def verification_path(case_id: str, verification_id: str) -> Path:
    return state_root() / "cases" / case_id / "verification" / f"{verification_id}.yaml"


def evaluation_path(case_id: str, evaluation_id: str) -> Path:
    return state_root() / "cases" / case_id / "evaluations" / f"{evaluation_id}.yaml"


def discharge_path(case_id: str) -> Path:
    return state_root() / "cases" / case_id / "discharge.yaml"


def create_case(case_id: str, title: str, workspace_key: str | None, actor: str) -> Path:
    path = case_path(case_id)
    if path.exists():
        raise FileExistsError(f"case already exists: {case_id}")
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "case_id": case_id,
                "title": title,
                "workspace_key": workspace_key,
                "phase": "admitted",
                "created_at": _now(),
                "created_by": actor,
                "active_plan": None,
                "open_assignments": [],
                "open_blockers": [],
                "open_incidents": [],
                "handoff": None,
            },
        )
    return path


def load_case(case_id: str) -> dict[str, object]:
    case = _read_yaml(case_path(case_id))
    if case.get("case_id") != case_id:
        raise ValueError(f"case identity mismatch: {case_id}")
    return case


def create_plan(case_id: str, plan_id: str, title: str, body: str | None, actor: str) -> Path:
    load_case(case_id)
    path = plan_path(case_id, plan_id)
    if path.exists():
        raise FileExistsError(f"plan already exists: {plan_id}")
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "plan_id": plan_id,
                "case_id": case_id,
                "title": title,
                "body": body,
                "status": "draft",
                "created_at": _now(),
                "created_by": actor,
                "approved_at": None,
                "approved_by": None,
            },
        )
    return path


def load_plan(case_id: str, plan_id: str) -> dict[str, object]:
    plan = _read_yaml(plan_path(case_id, plan_id))
    if plan.get("case_id") != case_id or plan.get("plan_id") != plan_id:
        raise ValueError(f"plan identity mismatch: {case_id}/{plan_id}")
    return plan


def approve_plan(case_id: str, plan_id: str, approver: str) -> Path:
    path = plan_path(case_id, plan_id)
    with state_lock(f"case-{case_id}"):
        case = load_case(case_id)
        plan = load_plan(case_id, plan_id)
        if plan.get("status") != "draft":
            raise ValueError(f"only draft plans can be approved: {plan_id}")

        active_plan = case.get("active_plan")
        if isinstance(active_plan, dict):
            previous_plan_id = active_plan.get("plan_id")
            if not isinstance(previous_plan_id, str):
                raise ValueError("chart.active_plan is missing plan_id")
            previous = load_plan(case_id, previous_plan_id)
            if previous.get("status") == "approved":
                append_event(Transition("plan", previous_plan_id, "approved", "superseded", approver))
                previous["status"] = "superseded"
                _write_yaml(plan_path(case_id, previous_plan_id), previous)

        approved_at = _now()
        append_event(Transition("plan", plan_id, "draft", "approved", approver))
        plan["status"] = "approved"
        plan["approved_at"] = approved_at
        plan["approved_by"] = approver
        _write_yaml(path, plan)
        case["active_plan"] = {
            "plan_id": plan_id,
            "path": str(path),
            "status": "approved",
            "approved_at": approved_at,
            "approved_by": approver,
        }
        _write_yaml(case_path(case_id), case)
    return path


def create_assignment(
    case_id: str,
    assignment_id: str,
    repo_key: str,
    role: str,
    scope: list[str],
    plan_id: str | None,
    actor: str,
) -> Path:
    case = load_case(case_id)
    path = assignment_path(case_id, assignment_id)
    if path.exists():
        raise FileExistsError(f"assignment already exists: {assignment_id}")
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "assignment_id": assignment_id,
                "case_id": case_id,
                "status": "created",
                "plan_id": plan_id,
                "repo_key": repo_key,
                "role": role,
                "scope": {"writable": scope, "forbidden": []},
                "created_at": _now(),
                "created_by": actor,
                "report": None,
                "lease": {"status": "none"},
                "worktree": None,
            },
        )
        open_assignments = list(case.get("open_assignments") or [])
        if assignment_id not in open_assignments:
            open_assignments.append(assignment_id)
            case["open_assignments"] = open_assignments
            _write_yaml(case_path(case_id), case)
    return path


def load_assignment(case_id: str, assignment_id: str) -> dict[str, object]:
    assignment = _read_yaml(assignment_path(case_id, assignment_id))
    if assignment.get("case_id") != case_id or assignment.get("assignment_id") != assignment_id:
        raise ValueError(f"assignment identity mismatch: {case_id}/{assignment_id}")
    return assignment


def transition_assignment(case_id: str, assignment_id: str, new_status: str, actor: str) -> Path:
    path = assignment_path(case_id, assignment_id)
    with state_lock(f"case-{case_id}"):
        assignment = _read_yaml(path)
        old_status = str(assignment["status"])
        append_event(Transition("assignment", assignment_id, old_status, new_status, actor))
        assignment["status"] = new_status
        assignment["updated_at"] = _now()
        _write_yaml(path, assignment)
    return path


def report_assignment(case_id: str, assignment_id: str, report: str, actor: str) -> Path:
    path = assignment_path(case_id, assignment_id)
    with state_lock(f"case-{case_id}"):
        assignment = _read_yaml(path)
        old_status = str(assignment["status"])
        append_event(Transition("assignment", assignment_id, old_status, "reported", actor))
        assignment["status"] = "reported"
        assignment["report"] = {"body": report, "reported_at": _now(), "reported_by": actor}
        _write_yaml(path, assignment)
    return path


def block_assignment(case_id: str, assignment_id: str, reason: str, actor: str) -> Path:
    path = assignment_path(case_id, assignment_id)
    with state_lock(f"case-{case_id}"):
        assignment = _read_yaml(path)
        old_status = str(assignment["status"])
        append_event(Transition("assignment", assignment_id, old_status, "blocked", actor))
        assignment["status"] = "blocked"
        assignment["blocker"] = {"reason": reason, "blocked_at": _now(), "blocked_by": actor}
        _write_yaml(path, assignment)
        case = load_case(case_id)
        open_blockers = list(case.get("open_blockers") or [])
        blocker_id = f"assignment:{assignment_id}"
        if blocker_id not in open_blockers:
            open_blockers.append(blocker_id)
            case["open_blockers"] = open_blockers
            _write_yaml(case_path(case_id), case)
    return path


def release_assignment(case_id: str, assignment_id: str, actor: str) -> Path:
    path = assignment_path(case_id, assignment_id)
    with state_lock(f"case-{case_id}"):
        assignment = _read_yaml(path)
        old_status = str(assignment["status"])
        append_event(Transition("assignment", assignment_id, old_status, "released", actor))
        assignment["status"] = "released"
        assignment["updated_at"] = _now()
        _write_yaml(path, assignment)
        case = load_case(case_id)
        case["open_assignments"] = [
            item for item in list(case.get("open_assignments") or []) if item != assignment_id
        ]
        _write_yaml(case_path(case_id), case)
    return path


def open_incident(
    case_id: str,
    incident_id: str,
    severity: str,
    category: list[str],
    situation: str,
    actor: str,
) -> Path:
    case = load_case(case_id)
    path = incident_path(case_id, incident_id)
    if path.exists():
        raise FileExistsError(f"incident already exists: {incident_id}")
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "incident_id": incident_id,
                "case_id": case_id,
                "severity": severity,
                "status": "opened",
                "category": category,
                "sbar": {
                    "situation": situation,
                    "background": None,
                    "assessment": None,
                    "recommendation_or_request": None,
                },
                "opened_at": _now(),
                "opened_by": actor,
                "report": None,
            },
        )
        open_incidents = list(case.get("open_incidents") or [])
        if incident_id not in open_incidents:
            open_incidents.append(incident_id)
            case["open_incidents"] = open_incidents
            _write_yaml(case_path(case_id), case)
    return path


def load_incident(case_id: str, incident_id: str) -> dict[str, object]:
    incident = _read_yaml(incident_path(case_id, incident_id))
    if incident.get("case_id") != case_id or incident.get("incident_id") != incident_id:
        raise ValueError(f"incident identity mismatch: {case_id}/{incident_id}")
    return incident


def transition_incident(case_id: str, incident_id: str, new_status: str, actor: str) -> Path:
    path = incident_path(case_id, incident_id)
    with state_lock(f"case-{case_id}"):
        incident = load_incident(case_id, incident_id)
        old_status = str(incident["status"])
        append_event(Transition("incident", incident_id, old_status, new_status, actor))
        incident["status"] = new_status
        incident["updated_at"] = _now()
        _write_yaml(path, incident)
        if new_status in {"resolved", "closed"}:
            case = load_case(case_id)
            case["open_incidents"] = [
                item for item in list(case.get("open_incidents") or []) if item != incident_id
            ]
            _write_yaml(case_path(case_id), case)
    return path


def report_incident(
    case_id: str,
    incident_id: str,
    background: str,
    assessment: str,
    recommendation: str,
    actor: str,
) -> Path:
    path = incident_path(case_id, incident_id)
    with state_lock(f"case-{case_id}"):
        incident = load_incident(case_id, incident_id)
        sbar = incident.get("sbar")
        if not isinstance(sbar, dict):
            sbar = {}
        sbar["background"] = background
        sbar["assessment"] = assessment
        sbar["recommendation_or_request"] = recommendation
        incident["sbar"] = sbar
        incident["report"] = {"reported_at": _now(), "reported_by": actor}
        _write_yaml(path, incident)
    return path


def create_rca(
    case_id: str,
    rca_id: str,
    incident_id: str,
    analysis: str,
    corrective_action: str,
    actor: str,
) -> Path:
    load_case(case_id)
    load_incident(case_id, incident_id)
    path = rca_path(case_id, rca_id)
    if path.exists():
        raise FileExistsError(f"RCA already exists: {rca_id}")
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "case_id": case_id,
                "rca_id": rca_id,
                "incident_id": incident_id,
                "analysis": analysis,
                "corrective_action": corrective_action,
                "created_at": _now(),
                "created_by": actor,
            },
        )
    return path


def load_rca(case_id: str, rca_id: str) -> dict[str, object]:
    rca = _read_yaml(rca_path(case_id, rca_id))
    if rca.get("case_id") != case_id or rca.get("rca_id") != rca_id:
        raise ValueError(f"RCA identity mismatch: {case_id}/{rca_id}")
    return rca


def record_tool_evidence(
    case_id: str,
    event: str,
    tool_name: str | None,
    argv: list[str],
    cwd: str | None,
    actor: str,
) -> Path:
    evidence_id = _now().replace(":", "-")
    path = evidence_path(case_id, evidence_id)
    _write_yaml(
        path,
        {
            "schema_version": SCHEMA_VERSION,
            "case_id": case_id,
            "event": event,
            "tool_name": tool_name,
            "argv": argv,
            "cwd": cwd,
            "captured_at": _now(),
            "captured_by": actor,
        },
    )
    return path


def record_verification(
    case_id: str,
    verification_id: str,
    assignment_id: str,
    status: str,
    summary: str,
    evidence: list[str],
    verifier: str,
) -> Path:
    if status not in {"passed", "failed"}:
        raise ValueError("verification status must be passed or failed")
    load_case(case_id)
    load_assignment(case_id, assignment_id)
    path = verification_path(case_id, verification_id)
    if path.exists():
        raise FileExistsError(f"verification already exists: {verification_id}")
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "case_id": case_id,
                "verification_id": verification_id,
                "assignment_id": assignment_id,
                "status": status,
                "summary": summary,
                "evidence": evidence,
                "verified_at": _now(),
                "verified_by": verifier,
            },
        )
        if status == "failed":
            case = load_case(case_id)
            open_blockers = list(case.get("open_blockers") or [])
            blocker_id = f"verification:{verification_id}"
            if blocker_id not in open_blockers:
                open_blockers.append(blocker_id)
                case["open_blockers"] = open_blockers
                _write_yaml(case_path(case_id), case)
    return path


def load_verification(case_id: str, verification_id: str) -> dict[str, object]:
    verification = _read_yaml(verification_path(case_id, verification_id))
    if verification.get("case_id") != case_id or verification.get("verification_id") != verification_id:
        raise ValueError(f"verification identity mismatch: {case_id}/{verification_id}")
    return verification


def record_evaluation(
    case_id: str,
    evaluation_id: str,
    outcome: str,
    summary: str,
    evaluator: str,
) -> Path:
    if outcome not in {"accepted", "rework_required"}:
        raise ValueError("evaluation outcome must be accepted or rework_required")
    load_case(case_id)
    path = evaluation_path(case_id, evaluation_id)
    if path.exists():
        raise FileExistsError(f"evaluation already exists: {evaluation_id}")
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "case_id": case_id,
                "evaluation_id": evaluation_id,
                "outcome": outcome,
                "summary": summary,
                "evaluated_at": _now(),
                "evaluated_by": evaluator,
            },
        )
        if outcome == "rework_required":
            case = load_case(case_id)
            open_blockers = list(case.get("open_blockers") or [])
            blocker_id = f"evaluation:{evaluation_id}"
            if blocker_id not in open_blockers:
                open_blockers.append(blocker_id)
                case["open_blockers"] = open_blockers
                _write_yaml(case_path(case_id), case)
    return path


def load_evaluation(case_id: str, evaluation_id: str) -> dict[str, object]:
    evaluation = _read_yaml(evaluation_path(case_id, evaluation_id))
    if evaluation.get("case_id") != case_id or evaluation.get("evaluation_id") != evaluation_id:
        raise ValueError(f"evaluation identity mismatch: {case_id}/{evaluation_id}")
    return evaluation


def record_handoff(case_id: str, summary: str, actor: str) -> Path:
    path = case_path(case_id)
    with state_lock(f"case-{case_id}"):
        case = load_case(case_id)
        case["handoff"] = {
            "summary": summary,
            "recorded_at": _now(),
            "recorded_by": actor,
        }
        _write_yaml(path, case)
    return path


def _case_artifacts(case_id: str, directory: str) -> list[dict[str, object]]:
    root = state_root() / "cases" / case_id / directory
    if not root.exists():
        return []
    return [_read_yaml(path) for path in sorted(root.glob("*.yaml"))]


def discharge_status(case_id: str) -> dict[str, object]:
    case = load_case(case_id)
    verifications = _case_artifacts(case_id, "verification")
    evaluations = _case_artifacts(case_id, "evaluations")
    passed_verifications = [
        item for item in verifications if item.get("status") == "passed"
    ]
    accepted_evaluations = [
        item for item in evaluations if item.get("outcome") == "accepted"
    ]
    active_plan = case.get("active_plan")
    approved_plan = False
    if isinstance(active_plan, dict) and isinstance(active_plan.get("plan_id"), str):
        try:
            approved_plan = load_plan(case_id, str(active_plan["plan_id"])).get("status") == "approved"
        except (OSError, ValueError):
            approved_plan = False
    open_incidents = list(case.get("open_incidents") or [])
    critical_incidents: list[str] = []
    for incident_id in open_incidents:
        if not isinstance(incident_id, str):
            continue
        try:
            incident = load_incident(case_id, incident_id)
        except (OSError, ValueError):
            critical_incidents.append(incident_id)
            continue
        if incident.get("severity") in {"adverse_event", "sentinel_event"}:
            critical_incidents.append(incident_id)
    blockers = {
        "open_assignments": list(case.get("open_assignments") or []),
        "open_blockers": list(case.get("open_blockers") or []),
        "open_incidents": open_incidents,
        "open_critical_incidents": critical_incidents,
        "missing_approved_plan": not approved_plan,
        "missing_verification": not bool(passed_verifications),
        "missing_evaluation": not bool(accepted_evaluations),
        "missing_handoff": not isinstance(case.get("handoff"), dict),
    }
    ready = (
        not blockers["open_assignments"]
        and not blockers["open_blockers"]
        and not blockers["open_incidents"]
        and not blockers["missing_approved_plan"]
        and not blockers["missing_verification"]
        and not blockers["missing_evaluation"]
        and not blockers["missing_handoff"]
    )
    return {
        "case_id": case_id,
        "ready": ready,
        "blockers": blockers,
        "verification_reports": len(verifications),
        "evaluation_reports": len(evaluations),
    }


def mark_discharge_ready(case_id: str, actor: str) -> Path:
    status = discharge_status(case_id)
    if not status["ready"]:
        raise ValueError("case is not discharge-ready")
    path = discharge_path(case_id)
    with state_lock(f"case-{case_id}"):
        _write_yaml(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "case_id": case_id,
                "status": "ready",
                "ready_at": _now(),
                "ready_by": actor,
                "status_snapshot": status,
            },
        )
    return path


def list_case_ids() -> list[str]:
    cases_root = state_root() / "cases"
    if not cases_root.exists():
        return []
    return sorted(path.name for path in cases_root.iterdir() if (path / "chart.yaml").exists())


def _case_assignments(case_id: str) -> list[dict[str, object]]:
    root = state_root() / "cases" / case_id / "assignments"
    if not root.exists():
        return []
    return [_read_yaml(path) for path in sorted(root.glob("*.yaml"))]


def _case_incidents(case_id: str) -> list[dict[str, object]]:
    root = state_root() / "cases" / case_id / "incidents"
    if not root.exists():
        return []
    return [_read_yaml(path) for path in sorted(root.glob("*.yaml"))]


def run_audit(actor: str, case_id: str | None = None) -> Path:
    selected_cases = [case_id] if case_id else list_case_ids()
    findings: list[dict[str, object]] = []
    for current_case_id in selected_cases:
        if current_case_id is None:
            continue
        case = load_case(current_case_id)
        status = discharge_status(current_case_id)
        for assignment in _case_assignments(current_case_id):
            assignment_id = assignment.get("assignment_id")
            if assignment.get("status") == "claimed" and not _is_lease_active(assignment):
                findings.append(
                    {
                        "case_id": current_case_id,
                        "kind": "stale_claimed_assignment",
                        "assignment_id": assignment_id,
                    }
                )
        for incident_id in status["blockers"]["open_critical_incidents"]:
            findings.append(
                {
                    "case_id": current_case_id,
                    "kind": "open_critical_incident",
                    "incident_id": incident_id,
                }
            )
        if case.get("open_blockers"):
            findings.append(
                {
                    "case_id": current_case_id,
                    "kind": "open_blockers",
                    "blockers": list(case.get("open_blockers") or []),
                }
            )
        category_counts: dict[str, int] = {}
        for incident in _case_incidents(current_case_id):
            categories = incident.get("category")
            if not isinstance(categories, list):
                continue
            for category in categories:
                if isinstance(category, str):
                    category_counts[category] = category_counts.get(category, 0) + 1
        repeated = sorted(category for category, count in category_counts.items() if count > 1)
        if repeated:
            findings.append(
                {
                    "case_id": current_case_id,
                    "kind": "repeated_incident_categories",
                    "categories": repeated,
                }
            )
    path = state_root() / "audits" / f"audit-{_now().replace(':', '-')}.yaml"
    _write_yaml(
        path,
        {
            "schema_version": SCHEMA_VERSION,
            "audited_at": _now(),
            "audited_by": actor,
            "case_id": case_id,
            "findings": findings,
            "finding_count": len(findings),
        },
    )
    return path


def propose_policy_improvement(
    improvement_id: str,
    title: str,
    source_case_id: str | None,
    finding: str,
    actor: str,
) -> Path:
    path = create_case(improvement_id, title, None, actor)
    with state_lock(f"case-{improvement_id}"):
        case = load_case(improvement_id)
        case["case_type"] = "policy_improvement"
        case["source_case_id"] = source_case_id
        case["finding"] = finding
        case["phase"] = "triaged"
        _write_yaml(path, case)
    return path


def issue_lease(
    case_id: str,
    assignment_id: str,
    lease_id: str,
    expires_at: str | None,
    actor: str,
) -> Path:
    if expires_at is not None:
        _parse_utc_timestamp(expires_at)
    path = assignment_path(case_id, assignment_id)
    with state_lock(f"case-{case_id}"):
        assignment = load_assignment(case_id, assignment_id)
        current = assignment.get("lease")
        current_status = current.get("status") if isinstance(current, dict) else "none"
        if current_status in {"issued", "active"}:
            raise ValueError(f"cannot replace current {current_status} lease")
        append_event(Transition("lease", lease_id, "none", "issued", actor))
        assignment["lease"] = {
            "lease_id": lease_id,
            "status": "issued",
            "issued_at": _now(),
            "issued_by": actor,
            "activated_at": None,
            "activated_by": None,
            "released_at": None,
            "revoked_at": None,
            "expires_at": expires_at,
        }
        _write_yaml(path, assignment)
    return path


def _transition_current_lease(
    case_id: str,
    assignment_id: str,
    lease_id: str,
    allowed_from: set[str],
    new_status: str,
    actor: str,
) -> Path:
    path = assignment_path(case_id, assignment_id)
    with state_lock(f"case-{case_id}"):
        assignment = load_assignment(case_id, assignment_id)
        lease = assignment.get("lease")
        if not isinstance(lease, dict) or lease.get("lease_id") != lease_id:
            raise ValueError(f"current lease does not match: {lease_id}")
        old_status = str(lease.get("status"))
        if old_status not in allowed_from:
            raise ValueError(f"cannot transition lease from {old_status} to {new_status}")
        append_event(Transition("lease", lease_id, old_status, new_status, actor))
        lease["status"] = new_status
        if new_status == "active":
            lease["activated_at"] = _now()
            lease["activated_by"] = actor
        elif new_status == "released":
            lease["released_at"] = _now()
        elif new_status == "revoked":
            lease["revoked_at"] = _now()
        assignment["lease"] = lease
        _write_yaml(path, assignment)
    return path


def activate_lease(case_id: str, assignment_id: str, lease_id: str, actor: str) -> Path:
    return _transition_current_lease(case_id, assignment_id, lease_id, {"issued"}, "active", actor)


def release_lease(case_id: str, assignment_id: str, lease_id: str, actor: str) -> Path:
    return _transition_current_lease(
        case_id, assignment_id, lease_id, {"issued", "active"}, "released", actor
    )


def revoke_lease(case_id: str, assignment_id: str, lease_id: str, actor: str) -> Path:
    return _transition_current_lease(
        case_id, assignment_id, lease_id, {"issued", "active"}, "revoked", actor
    )


def attach_worktree(
    case_id: str,
    assignment_id: str,
    path: str,
    kind: str,
    branch: str,
    repo_key: str,
    actor: str,
) -> Path:
    assignment_file = assignment_path(case_id, assignment_id)
    with state_lock(f"case-{case_id}"):
        assignment = load_assignment(case_id, assignment_id)
        assignment["worktree"] = {
            "path": str(Path(path).resolve(strict=False)),
            "kind": kind,
            "branch": branch,
            "repo_key": repo_key,
            "attached_at": _now(),
            "attached_by": actor,
        }
        _write_yaml(assignment_file, assignment)
    return assignment_file


def _is_lease_active(assignment: dict[str, object], now: datetime | None = None) -> bool:
    if assignment.get("status") != "claimed":
        return False
    lease = assignment.get("lease")
    if not isinstance(lease, dict) or not lease.get("lease_id") or lease.get("status") != "active":
        return False
    expires_at = lease.get("expires_at")
    if expires_at is None:
        return True
    if not isinstance(expires_at, str):
        raise ValueError("expires_at must be a string")
    parsed = _parse_utc_timestamp(expires_at)
    return parsed > (now or datetime.now(timezone.utc))


def _is_cwd_under_worktree(cwd: str, worktree: dict[str, object]) -> bool:
    if worktree.get("kind") not in {"aidlc-managed", "codex-managed"}:
        return False
    raw_path = worktree.get("path")
    if not isinstance(raw_path, str):
        return False
    cwd_path = Path(cwd).resolve(strict=False)
    worktree_path = Path(raw_path).resolve(strict=False)
    return cwd_path == worktree_path or worktree_path in cwd_path.parents


def active_evidence(
    case_id: str | None,
    assignment_id: str | None,
    cwd: str | None = None,
    now: datetime | None = None,
) -> dict[str, bool]:
    if not case_id or not assignment_id:
        return {"case": False, "assignment": False, "lease": False, "plan": False, "worktree": False}
    try:
        case = load_case(case_id)
        assignment = load_assignment(case_id, assignment_id)
    except (OSError, ValueError):
        return {"case": False, "assignment": False, "lease": False, "plan": False, "worktree": False}

    active_plan = case.get("active_plan")
    assignment_plan_id = assignment.get("plan_id")
    plan_approved = False
    if isinstance(active_plan, dict) and isinstance(assignment_plan_id, str):
        active_plan_id = active_plan.get("plan_id")
        if active_plan_id == assignment_plan_id:
            try:
                plan = load_plan(case_id, assignment_plan_id)
                plan_approved = plan.get("status") == "approved"
            except (OSError, ValueError):
                plan_approved = False
    try:
        lease_active = _is_lease_active(assignment, now)
    except ValueError:
        lease_active = False

    worktree = assignment.get("worktree")
    worktree_ok = bool(cwd and isinstance(worktree, dict) and _is_cwd_under_worktree(cwd, worktree))
    return {
        "case": True,
        "assignment": assignment.get("status") == "claimed",
        "lease": lease_active,
        "plan": plan_approved,
        "worktree": worktree_ok,
    }


def find_assignment_by_worktree(cwd: str | Path) -> dict[str, str] | None:
    cwd_path = Path(cwd).resolve(strict=False)
    best: tuple[int, dict[str, str]] | None = None
    for case_id in list_case_ids():
        for assignment in _case_assignments(case_id):
            worktree = assignment.get("worktree")
            if not isinstance(worktree, dict) or not _is_cwd_under_worktree(str(cwd_path), worktree):
                continue
            raw_path = worktree.get("path")
            assignment_id = assignment.get("assignment_id")
            plan_id = assignment.get("plan_id")
            role = assignment.get("role")
            if not isinstance(raw_path, str) or not isinstance(assignment_id, str):
                continue
            worktree_path = Path(raw_path).resolve(strict=False)
            candidate = {
                "case_id": case_id,
                "assignment_id": assignment_id,
                "worktree_path": str(worktree_path),
            }
            if isinstance(plan_id, str):
                candidate["plan_id"] = plan_id
            if isinstance(role, str):
                candidate["role"] = role
            score = len(worktree_path.parts)
            if best is None or score > best[0]:
                best = (score, candidate)
    return best[1] if best else None


def to_json(data: dict[str, object]) -> str:
    return json.dumps(data, indent=2, sort_keys=True)
