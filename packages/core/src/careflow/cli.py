from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from careflow import __version__
from careflow.hooks import run_codex_hook
from careflow.manifest import default_workspace_manifest, validate_workspace_manifest
from careflow.policy import evaluate_command_for_context
from careflow.resolver import resolve_workspace
from careflow.state import state_root, transition_from_strings
from careflow.store import (
    activate_lease,
    approve_plan,
    attach_worktree,
    block_assignment,
    create_assignment,
    create_case,
    create_plan,
    create_rca,
    discharge_status,
    issue_lease,
    load_assignment,
    load_case,
    load_evaluation,
    load_plan,
    load_incident,
    load_rca,
    load_verification,
    mark_discharge_ready,
    open_incident,
    record_evaluation,
    record_handoff,
    record_verification,
    propose_policy_improvement,
    release_lease,
    release_assignment,
    report_incident,
    report_assignment,
    revoke_lease,
    run_audit,
    to_json,
    transition_assignment,
    transition_incident,
)
from careflow.worktree import create_worktree, list_worktrees, plan_worktree
from careflow.worktree import ensure_gitignore, gitignore_status, prune_worktrees, remove_worktree, worktree_status


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="careflow")
    parser.add_argument("--version", action="store_true", help="show version and exit")
    subparsers = parser.add_subparsers(dest="command")

    context = subparsers.add_parser("context", help="resolve current workspace context")
    context.add_argument("--json", action="store_true", help="emit JSON")
    context.add_argument("--explain", action="store_true", help="include resolver explanation")

    subparsers.add_parser("doctor", help="check local careflow installation")

    workspace = subparsers.add_parser("workspace", help="workspace manifest commands")
    workspace_sub = workspace.add_subparsers(dest="workspace_command")
    workspace_init = workspace_sub.add_parser("init", help="create .aidlc/workspace.yaml")
    workspace_init.add_argument("--kind", choices=["monorepo", "polyrepo"], default="monorepo")
    workspace_init.add_argument("--workspace-key", default=None)
    workspace_init.add_argument("--force", action="store_true")
    workspace_validate = workspace_sub.add_parser("validate", help="validate workspace manifest")
    workspace_validate.add_argument("--path", default=".aidlc/workspace.yaml")
    workspace_gitignore = workspace_sub.add_parser("ensure-gitignore", help="ensure local output ignores")
    workspace_gitignore.add_argument("--root", default=".")

    case = subparsers.add_parser("case", help="case commands")
    case_sub = case.add_subparsers(dest="case_command")
    case_create = case_sub.add_parser("create", help="create case chart")
    case_create.add_argument("--case-id", required=True)
    case_create.add_argument("--title", required=True)
    case_create.add_argument("--workspace-key", default=None)
    case_create.add_argument("--actor", default="careflow-cli")
    case_status = case_sub.add_parser("status", help="show case chart")
    case_status.add_argument("--case-id", required=True)

    plan = subparsers.add_parser("plan", help="plan commands")
    plan_sub = plan.add_subparsers(dest="plan_command")
    plan_create = plan_sub.add_parser("create", help="create plan artifact")
    plan_create.add_argument("--case-id", required=True)
    plan_create.add_argument("--plan-id", required=True)
    plan_create.add_argument("--title", required=True)
    plan_create.add_argument("--body", default=None)
    plan_create.add_argument("--actor", default="careflow-cli")
    plan_approve = plan_sub.add_parser("approve", help="approve a draft plan")
    plan_approve.add_argument("--case-id", required=True)
    plan_approve.add_argument("--plan-id", required=True)
    plan_approve.add_argument("--approver", required=True)
    plan_show = plan_sub.add_parser("show", help="show plan artifact")
    plan_show.add_argument("--case-id", required=True)
    plan_show.add_argument("--plan-id", required=True)

    assignment = subparsers.add_parser("assignment", help="assignment commands")
    assignment_sub = assignment.add_subparsers(dest="assignment_command")
    assignment_create = assignment_sub.add_parser("create", help="create assignment")
    assignment_create.add_argument("--case-id", required=True)
    assignment_create.add_argument("--assignment-id", required=True)
    assignment_create.add_argument("--repo-key", default="root")
    assignment_create.add_argument("--role", default="dlc_repo_worker")
    assignment_create.add_argument("--scope", action="append", default=[])
    assignment_create.add_argument("--plan-id", default=None)
    assignment_create.add_argument("--actor", default="careflow-cli")
    assignment_claim = assignment_sub.add_parser("claim", help="claim assignment")
    assignment_claim.add_argument("--case-id", required=True)
    assignment_claim.add_argument("--assignment-id", required=True)
    assignment_claim.add_argument("--actor", default="careflow-cli")
    assignment_report = assignment_sub.add_parser("report", help="report assignment")
    assignment_report.add_argument("--case-id", required=True)
    assignment_report.add_argument("--assignment-id", required=True)
    assignment_report.add_argument("--report", required=True)
    assignment_report.add_argument("--actor", default="careflow-cli")
    assignment_block = assignment_sub.add_parser("block", help="block assignment")
    assignment_block.add_argument("--case-id", required=True)
    assignment_block.add_argument("--assignment-id", required=True)
    assignment_block.add_argument("--reason", required=True)
    assignment_block.add_argument("--actor", default="careflow-cli")
    assignment_release = assignment_sub.add_parser("release", help="release assignment")
    assignment_release.add_argument("--case-id", required=True)
    assignment_release.add_argument("--assignment-id", required=True)
    assignment_release.add_argument("--actor", default="careflow-cli")
    assignment_show = assignment_sub.add_parser("show", help="show assignment")
    assignment_show.add_argument("--case-id", required=True)
    assignment_show.add_argument("--assignment-id", required=True)

    incident = subparsers.add_parser("incident", help="incident commands")
    incident_sub = incident.add_subparsers(dest="incident_command")
    incident_open = incident_sub.add_parser("open", help="open incident")
    incident_open.add_argument("--case-id", required=True)
    incident_open.add_argument("--incident-id", required=True)
    incident_open.add_argument("--severity", choices=["near_miss", "no_harm_event", "adverse_event", "sentinel_event"], required=True)
    incident_open.add_argument("--category", action="append", default=[])
    incident_open.add_argument("--situation", required=True)
    incident_open.add_argument("--actor", default="careflow-cli")
    incident_report = incident_sub.add_parser("report", help="write incident SBAR report")
    incident_report.add_argument("--case-id", required=True)
    incident_report.add_argument("--incident-id", required=True)
    incident_report.add_argument("--background", required=True)
    incident_report.add_argument("--assessment", required=True)
    incident_report.add_argument("--recommendation", required=True)
    incident_report.add_argument("--actor", default="careflow-cli")
    for name in ("triage", "contain", "resolve", "close"):
        incident_cmd = incident_sub.add_parser(name, help=f"{name} incident")
        incident_cmd.add_argument("--case-id", required=True)
        incident_cmd.add_argument("--incident-id", required=True)
        incident_cmd.add_argument("--actor", default="careflow-cli")
    incident_show = incident_sub.add_parser("show", help="show incident")
    incident_show.add_argument("--case-id", required=True)
    incident_show.add_argument("--incident-id", required=True)

    rca = subparsers.add_parser("rca", help="RCA commands")
    rca_sub = rca.add_subparsers(dest="rca_command")
    rca_create = rca_sub.add_parser("create", help="create RCA report")
    rca_create.add_argument("--case-id", required=True)
    rca_create.add_argument("--rca-id", required=True)
    rca_create.add_argument("--incident-id", required=True)
    rca_create.add_argument("--analysis", required=True)
    rca_create.add_argument("--corrective-action", required=True)
    rca_create.add_argument("--actor", default="careflow-cli")
    rca_show = rca_sub.add_parser("show", help="show RCA report")
    rca_show.add_argument("--case-id", required=True)
    rca_show.add_argument("--rca-id", required=True)

    verification = subparsers.add_parser("verification", help="verification commands")
    verification_sub = verification.add_subparsers(dest="verification_command")
    verification_report = verification_sub.add_parser("report", help="record verification report")
    verification_report.add_argument("--case-id", required=True)
    verification_report.add_argument("--verification-id", required=True)
    verification_report.add_argument("--assignment-id", required=True)
    verification_report.add_argument("--status", choices=["passed", "failed"], required=True)
    verification_report.add_argument("--summary", required=True)
    verification_report.add_argument("--evidence", action="append", default=[])
    verification_report.add_argument("--verifier", default="careflow-cli")
    verification_show = verification_sub.add_parser("show", help="show verification report")
    verification_show.add_argument("--case-id", required=True)
    verification_show.add_argument("--verification-id", required=True)

    evaluation = subparsers.add_parser("evaluation", help="evaluation commands")
    evaluation_sub = evaluation.add_subparsers(dest="evaluation_command")
    evaluation_report = evaluation_sub.add_parser("report", help="record evaluation report")
    evaluation_report.add_argument("--case-id", required=True)
    evaluation_report.add_argument("--evaluation-id", required=True)
    evaluation_report.add_argument("--outcome", choices=["accepted", "rework_required"], required=True)
    evaluation_report.add_argument("--summary", required=True)
    evaluation_report.add_argument("--evaluator", default="careflow-cli")
    evaluation_show = evaluation_sub.add_parser("show", help="show evaluation report")
    evaluation_show.add_argument("--case-id", required=True)
    evaluation_show.add_argument("--evaluation-id", required=True)

    discharge = subparsers.add_parser("discharge", help="discharge readiness commands")
    discharge_sub = discharge.add_subparsers(dest="discharge_command")
    discharge_status_cmd = discharge_sub.add_parser("status", help="show discharge readiness")
    discharge_status_cmd.add_argument("--case-id", required=True)
    discharge_ready = discharge_sub.add_parser("ready", help="record discharge-ready artifact")
    discharge_ready.add_argument("--case-id", required=True)
    discharge_ready.add_argument("--actor", default="careflow-cli")
    discharge_handoff = discharge_sub.add_parser("handoff", help="record discharge handoff")
    discharge_handoff.add_argument("--case-id", required=True)
    discharge_handoff.add_argument("--summary", required=True)
    discharge_handoff.add_argument("--actor", default="careflow-cli")

    lease = subparsers.add_parser("lease", help="lease commands")
    lease_sub = lease.add_subparsers(dest="lease_command")
    lease_issue = lease_sub.add_parser("issue", help="issue assignment lease")
    lease_issue.add_argument("--case-id", required=True)
    lease_issue.add_argument("--assignment-id", required=True)
    lease_issue.add_argument("--lease-id", required=True)
    lease_issue.add_argument("--expires-at", default=None)
    lease_issue.add_argument("--actor", default="careflow-cli")
    for name in ("activate", "release", "revoke"):
        lease_cmd = lease_sub.add_parser(name, help=f"{name} assignment lease")
        lease_cmd.add_argument("--case-id", required=True)
        lease_cmd.add_argument("--assignment-id", required=True)
        lease_cmd.add_argument("--lease-id", required=True)
        lease_cmd.add_argument("--actor", default="careflow-cli")

    hook = subparsers.add_parser("codex-hook", help="run Codex hook dispatcher")
    hook.add_argument("event", help="Codex hook event name")

    state = subparsers.add_parser("state", help="state maintenance")
    state_sub = state.add_subparsers(dest="state_command")
    state_sub.add_parser("migrate", help="run explicit state migrations")
    state_transition = state_sub.add_parser("transition", help="append a validated transition event")
    state_transition.add_argument("--entity-type", required=True)
    state_transition.add_argument("--entity-id", required=True)
    state_transition.add_argument("--from-state", required=True)
    state_transition.add_argument("--to-state", required=True)
    state_transition.add_argument("--actor", default="careflow-cli")

    audit = subparsers.add_parser("audit", help="audit commands")
    audit_sub = audit.add_subparsers(dest="audit_command")
    audit_run = audit_sub.add_parser("run", help="run read-only audit")
    audit_run.add_argument("--case-id", default=None)
    audit_run.add_argument("--actor", default="careflow-cli")

    improvement = subparsers.add_parser("improvement", help="improvement case commands")
    improvement_sub = improvement.add_subparsers(dest="improvement_command")
    improvement_propose = improvement_sub.add_parser("propose", help="propose policy improvement case")
    improvement_propose.add_argument("--improvement-id", required=True)
    improvement_propose.add_argument("--title", required=True)
    improvement_propose.add_argument("--source-case-id", default=None)
    improvement_propose.add_argument("--finding", required=True)
    improvement_propose.add_argument("--actor", default="careflow-cli")

    worktree = subparsers.add_parser("worktree", help="managed worktree commands")
    worktree_sub = worktree.add_subparsers(dest="worktree_command")
    worktree_create = worktree_sub.add_parser("create", help="create detached managed worktree")
    worktree_create.add_argument("--repo-root", default=".", help="repository root")
    worktree_create.add_argument("--repo-key", default=None, help="polyrepo repo key")
    worktree_create.add_argument("--base", default="HEAD", help="base ref")
    worktree_create.add_argument("--branch", required=True, help="target branch name")
    worktree_list = worktree_sub.add_parser("list", help="list git worktrees")
    worktree_list.add_argument("--repo-root", default=".", help="repository root")
    worktree_status_cmd = worktree_sub.add_parser("status", help="show worktree status")
    worktree_status_cmd.add_argument("--path", default=".", help="worktree path")
    worktree_remove = worktree_sub.add_parser("remove", help="remove managed worktree if clean")
    worktree_remove.add_argument("--repo-root", default=".", help="repository root")
    worktree_remove.add_argument("--path", required=True, help="worktree path")
    worktree_remove.add_argument("--force", action="store_true")
    worktree_prune = worktree_sub.add_parser("prune", help="prune indexed managed worktrees")
    worktree_prune.add_argument("--force", action="store_true")
    worktree_attach = worktree_sub.add_parser("attach", help="attach worktree to assignment")
    worktree_attach.add_argument("--case-id", required=True)
    worktree_attach.add_argument("--assignment-id", required=True)
    worktree_attach.add_argument("--path", required=True)
    worktree_attach.add_argument("--kind", default="aidlc-managed")
    worktree_attach.add_argument("--branch", required=True)
    worktree_attach.add_argument("--repo-key", required=True)
    worktree_attach.add_argument("--actor", default="careflow-cli")

    policy = subparsers.add_parser("policy", help="policy evaluator commands")
    policy_sub = policy.add_subparsers(dest="policy_command")
    policy_eval = policy_sub.add_parser("eval-command", help="evaluate a command")
    policy_eval.add_argument("argv", nargs=argparse.REMAINDER)

    return parser


def cmd_context(args: argparse.Namespace) -> int:
    resolved = resolve_workspace(Path.cwd(), os.environ)
    payload = resolved.model_dump(mode="json")
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"workspace_kind: {resolved.workspace_kind}")
        print(f"workspace_root: {resolved.workspace_root or '-'}")
        print(f"repo_root: {resolved.repo_root or '-'}")
        print(f"worktree_kind: {resolved.worktree_kind}")
        print(f"state_root: {resolved.state_root}")
    if args.explain:
        print("\nexplain:")
        for line in resolved.explain:
            print(f"- {line}")
    return 0


def cmd_doctor() -> int:
    root = state_root()
    print(f"careflow: {__version__}")
    print(f"state_root: {root}")
    print(f"state_root_exists: {root.exists()}")
    print("runtime_state_in_repo: false")
    return 0


def cmd_workspace_init(args: argparse.Namespace) -> int:
    root = Path.cwd()
    aidlc_dir = root / ".aidlc"
    manifest = aidlc_dir / "workspace.yaml"
    if manifest.exists() and not args.force:
        print(f"workspace manifest already exists: {manifest}", file=sys.stderr)
        return 1
    aidlc_dir.mkdir(exist_ok=True)
    workspace_key = args.workspace_key or root.name
    manifest.write_text(
        default_workspace_manifest(args.kind, workspace_key),
        encoding="utf-8",
    )
    print(manifest)
    return 0


def cmd_workspace_validate(args: argparse.Namespace) -> int:
    ok, message = validate_workspace_manifest(Path(args.path))
    print(message)
    return 0 if ok else 1


def cmd_workspace_ensure_gitignore(args: argparse.Namespace) -> int:
    path = ensure_gitignore(Path(args.root))
    print(to_json(gitignore_status(Path(args.root))))
    print(path)
    return 0


def cmd_case_create(args: argparse.Namespace) -> int:
    path = create_case(args.case_id, args.title, args.workspace_key, args.actor)
    print(path)
    return 0


def cmd_case_status(args: argparse.Namespace) -> int:
    print(to_json(load_case(args.case_id)))
    return 0


def cmd_plan_create(args: argparse.Namespace) -> int:
    print(create_plan(args.case_id, args.plan_id, args.title, args.body, args.actor))
    return 0


def cmd_plan_approve(args: argparse.Namespace) -> int:
    print(approve_plan(args.case_id, args.plan_id, args.approver))
    return 0


def cmd_plan_show(args: argparse.Namespace) -> int:
    print(to_json(load_plan(args.case_id, args.plan_id)))
    return 0


def cmd_assignment_create(args: argparse.Namespace) -> int:
    path = create_assignment(
        args.case_id,
        args.assignment_id,
        args.repo_key,
        args.role,
        args.scope,
        args.plan_id,
        args.actor,
    )
    print(path)
    return 0


def cmd_assignment_claim(args: argparse.Namespace) -> int:
    print(transition_assignment(args.case_id, args.assignment_id, "claimed", args.actor))
    return 0


def cmd_assignment_report(args: argparse.Namespace) -> int:
    print(report_assignment(args.case_id, args.assignment_id, args.report, args.actor))
    return 0


def cmd_assignment_block(args: argparse.Namespace) -> int:
    print(block_assignment(args.case_id, args.assignment_id, args.reason, args.actor))
    return 0


def cmd_assignment_release(args: argparse.Namespace) -> int:
    print(release_assignment(args.case_id, args.assignment_id, args.actor))
    return 0


def cmd_assignment_show(args: argparse.Namespace) -> int:
    print(to_json(load_assignment(args.case_id, args.assignment_id)))
    return 0


def cmd_incident_open(args: argparse.Namespace) -> int:
    print(open_incident(args.case_id, args.incident_id, args.severity, args.category, args.situation, args.actor))
    return 0


def cmd_incident_report(args: argparse.Namespace) -> int:
    print(
        report_incident(
            args.case_id,
            args.incident_id,
            args.background,
            args.assessment,
            args.recommendation,
            args.actor,
        )
    )
    return 0


def cmd_incident_transition(args: argparse.Namespace, new_status: str) -> int:
    print(transition_incident(args.case_id, args.incident_id, new_status, args.actor))
    return 0


def cmd_incident_show(args: argparse.Namespace) -> int:
    print(to_json(load_incident(args.case_id, args.incident_id)))
    return 0


def cmd_rca_create(args: argparse.Namespace) -> int:
    print(
        create_rca(
            args.case_id,
            args.rca_id,
            args.incident_id,
            args.analysis,
            args.corrective_action,
            args.actor,
        )
    )
    return 0


def cmd_rca_show(args: argparse.Namespace) -> int:
    print(to_json(load_rca(args.case_id, args.rca_id)))
    return 0


def cmd_verification_report(args: argparse.Namespace) -> int:
    print(
        record_verification(
            args.case_id,
            args.verification_id,
            args.assignment_id,
            args.status,
            args.summary,
            args.evidence,
            args.verifier,
        )
    )
    return 0


def cmd_verification_show(args: argparse.Namespace) -> int:
    print(to_json(load_verification(args.case_id, args.verification_id)))
    return 0


def cmd_evaluation_report(args: argparse.Namespace) -> int:
    print(
        record_evaluation(
            args.case_id,
            args.evaluation_id,
            args.outcome,
            args.summary,
            args.evaluator,
        )
    )
    return 0


def cmd_evaluation_show(args: argparse.Namespace) -> int:
    print(to_json(load_evaluation(args.case_id, args.evaluation_id)))
    return 0


def cmd_discharge_status(args: argparse.Namespace) -> int:
    print(to_json(discharge_status(args.case_id)))
    return 0


def cmd_discharge_ready(args: argparse.Namespace) -> int:
    print(mark_discharge_ready(args.case_id, args.actor))
    return 0


def cmd_discharge_handoff(args: argparse.Namespace) -> int:
    print(record_handoff(args.case_id, args.summary, args.actor))
    return 0


def cmd_lease_issue(args: argparse.Namespace) -> int:
    print(issue_lease(args.case_id, args.assignment_id, args.lease_id, args.expires_at, args.actor))
    return 0


def cmd_lease_activate(args: argparse.Namespace) -> int:
    print(activate_lease(args.case_id, args.assignment_id, args.lease_id, args.actor))
    return 0


def cmd_lease_release(args: argparse.Namespace) -> int:
    print(release_lease(args.case_id, args.assignment_id, args.lease_id, args.actor))
    return 0


def cmd_lease_revoke(args: argparse.Namespace) -> int:
    print(revoke_lease(args.case_id, args.assignment_id, args.lease_id, args.actor))
    return 0


def cmd_state_migrate() -> int:
    root = state_root()
    root.mkdir(parents=True, exist_ok=True)
    (root / "backups").mkdir(exist_ok=True)
    print("No migrations pending.")
    return 0


def cmd_state_transition(args: argparse.Namespace) -> int:
    path = transition_from_strings(
        args.entity_type,
        args.entity_id,
        args.from_state,
        args.to_state,
        args.actor,
    )
    print(path)
    return 0


def cmd_audit_run(args: argparse.Namespace) -> int:
    print(run_audit(args.actor, args.case_id))
    return 0


def cmd_improvement_propose(args: argparse.Namespace) -> int:
    print(
        propose_policy_improvement(
            args.improvement_id,
            args.title,
            args.source_case_id,
            args.finding,
            args.actor,
        )
    )
    return 0


def cmd_worktree_create(args: argparse.Namespace) -> int:
    plan = plan_worktree(Path(args.repo_root), args.branch, args.base, args.repo_key)
    path = create_worktree(plan)
    print(path)
    return 0


def cmd_worktree_list(args: argparse.Namespace) -> int:
    print(list_worktrees(Path(args.repo_root)), end="")
    return 0


def cmd_worktree_status(args: argparse.Namespace) -> int:
    print(to_json(worktree_status(Path(args.path))))
    return 0


def cmd_worktree_remove(args: argparse.Namespace) -> int:
    print(remove_worktree(Path(args.repo_root), Path(args.path), force=args.force))
    return 0


def cmd_worktree_prune(args: argparse.Namespace) -> int:
    print(to_json({"removed": prune_worktrees(force=args.force)}))
    return 0


def cmd_worktree_attach(args: argparse.Namespace) -> int:
    print(
        attach_worktree(
            args.case_id,
            args.assignment_id,
            args.path,
            args.kind,
            args.branch,
            args.repo_key,
            args.actor,
        )
    )
    return 0


def cmd_policy_eval(args: argparse.Namespace) -> int:
    argv = args.argv
    if argv and argv[0] == "--":
        argv = argv[1:]
    decision = evaluate_command_for_context(argv, resolve_workspace(Path.cwd(), os.environ))
    print(json.dumps(decision.__dict__, sort_keys=True))
    return 0 if decision.decision != "deny" else 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(__version__)
        return 0
    if args.command == "context":
        return cmd_context(args)
    if args.command == "doctor":
        return cmd_doctor()
    if args.command == "workspace" and args.workspace_command == "init":
        return cmd_workspace_init(args)
    if args.command == "workspace" and args.workspace_command == "validate":
        return cmd_workspace_validate(args)
    if args.command == "workspace" and args.workspace_command == "ensure-gitignore":
        return cmd_workspace_ensure_gitignore(args)
    if args.command == "case" and args.case_command == "create":
        return cmd_case_create(args)
    if args.command == "case" and args.case_command == "status":
        return cmd_case_status(args)
    if args.command == "plan" and args.plan_command == "create":
        return cmd_plan_create(args)
    if args.command == "plan" and args.plan_command == "approve":
        return cmd_plan_approve(args)
    if args.command == "plan" and args.plan_command == "show":
        return cmd_plan_show(args)
    if args.command == "assignment" and args.assignment_command == "create":
        return cmd_assignment_create(args)
    if args.command == "assignment" and args.assignment_command == "claim":
        return cmd_assignment_claim(args)
    if args.command == "assignment" and args.assignment_command == "report":
        return cmd_assignment_report(args)
    if args.command == "assignment" and args.assignment_command == "block":
        return cmd_assignment_block(args)
    if args.command == "assignment" and args.assignment_command == "release":
        return cmd_assignment_release(args)
    if args.command == "assignment" and args.assignment_command == "show":
        return cmd_assignment_show(args)
    if args.command == "incident" and args.incident_command == "open":
        return cmd_incident_open(args)
    if args.command == "incident" and args.incident_command == "report":
        return cmd_incident_report(args)
    if args.command == "incident" and args.incident_command == "triage":
        return cmd_incident_transition(args, "triaged")
    if args.command == "incident" and args.incident_command == "contain":
        return cmd_incident_transition(args, "contained")
    if args.command == "incident" and args.incident_command == "resolve":
        return cmd_incident_transition(args, "resolved")
    if args.command == "incident" and args.incident_command == "close":
        return cmd_incident_transition(args, "closed")
    if args.command == "incident" and args.incident_command == "show":
        return cmd_incident_show(args)
    if args.command == "rca" and args.rca_command == "create":
        return cmd_rca_create(args)
    if args.command == "rca" and args.rca_command == "show":
        return cmd_rca_show(args)
    if args.command == "verification" and args.verification_command == "report":
        return cmd_verification_report(args)
    if args.command == "verification" and args.verification_command == "show":
        return cmd_verification_show(args)
    if args.command == "evaluation" and args.evaluation_command == "report":
        return cmd_evaluation_report(args)
    if args.command == "evaluation" and args.evaluation_command == "show":
        return cmd_evaluation_show(args)
    if args.command == "discharge" and args.discharge_command == "status":
        return cmd_discharge_status(args)
    if args.command == "discharge" and args.discharge_command == "ready":
        return cmd_discharge_ready(args)
    if args.command == "discharge" and args.discharge_command == "handoff":
        return cmd_discharge_handoff(args)
    if args.command == "lease" and args.lease_command == "issue":
        return cmd_lease_issue(args)
    if args.command == "lease" and args.lease_command == "activate":
        return cmd_lease_activate(args)
    if args.command == "lease" and args.lease_command == "release":
        return cmd_lease_release(args)
    if args.command == "lease" and args.lease_command == "revoke":
        return cmd_lease_revoke(args)
    if args.command == "codex-hook":
        return run_codex_hook(args.event, sys.stdin.read())
    if args.command == "state" and args.state_command == "migrate":
        return cmd_state_migrate()
    if args.command == "state" and args.state_command == "transition":
        return cmd_state_transition(args)
    if args.command == "audit" and args.audit_command == "run":
        return cmd_audit_run(args)
    if args.command == "improvement" and args.improvement_command == "propose":
        return cmd_improvement_propose(args)
    if args.command == "worktree" and args.worktree_command == "create":
        return cmd_worktree_create(args)
    if args.command == "worktree" and args.worktree_command == "list":
        return cmd_worktree_list(args)
    if args.command == "worktree" and args.worktree_command == "status":
        return cmd_worktree_status(args)
    if args.command == "worktree" and args.worktree_command == "remove":
        return cmd_worktree_remove(args)
    if args.command == "worktree" and args.worktree_command == "prune":
        return cmd_worktree_prune(args)
    if args.command == "worktree" and args.worktree_command == "attach":
        return cmd_worktree_attach(args)
    if args.command == "policy" and args.policy_command == "eval-command":
        return cmd_policy_eval(args)

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
