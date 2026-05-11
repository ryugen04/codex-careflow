from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from careflow.policy_matrix import load_policy_matrices
from careflow.resolver import ResolvedWorkspace
from careflow.store import active_evidence, load_assignment


@dataclass(frozen=True)
class PolicyDecision:
    decision: str
    reason: str
    recovery: str | None = None
    touched_paths: tuple[str, ...] = ()


def _matches(argv: list[str], prefix: tuple[str, ...]) -> bool:
    return tuple(argv[: len(prefix)]) == prefix


def _is_mutating_readonly_form(argv: list[str]) -> bool:
    if not argv:
        return False
    if argv[0] == "sed" and any(item == "-i" or item.startswith("-i") for item in argv[1:]):
        return True
    if argv[0] == "awk" and any(item == "-i" or item == "inplace" for item in argv[1:]):
        return True
    if argv[0] == "find" and any(item in {"-delete", "-exec", "-execdir"} for item in argv[1:]):
        return True
    return False


def _matrix_prefixes(name: str) -> tuple[tuple[str, ...], ...]:
    command = load_policy_matrices().command
    return getattr(command, name)


def evaluate_command(argv: list[str], has_active_assignment: bool = False) -> PolicyDecision:
    if not argv:
        return PolicyDecision("allow", "empty command")

    # Coarse command classification is deliberately conservative. The hook layer
    # should fail closed for likely mutation until resolver/state/lease evidence exists.
    if argv[0] == "rm" and any(item.startswith("-") and "r" in item.lower() for item in argv[1:]):
        return PolicyDecision("deny", "recursive removal command blocked")
    if argv[0] == "find" and "-delete" in argv[1:]:
        return PolicyDecision("deny", "recursive find delete command blocked")

    if any(_matches(argv, prefix) for prefix in _matrix_prefixes("destructive_prefixes")):
        return PolicyDecision("deny", "destructive command blocked")

    if (
        any(_matches(argv, prefix) for prefix in _matrix_prefixes("read_only_prefixes"))
        and not _is_mutating_readonly_form(argv)
    ):
        return PolicyDecision("allow", "read-only command")

    if any(_matches(argv, prefix) for prefix in _matrix_prefixes("recovery_prefixes")):
        return PolicyDecision("allow", "recovery command")

    if not has_active_assignment:
        return PolicyDecision(
            "deny",
            "mutation requires approved plan, claimed assignment, active lease, and managed worktree",
            "Run careflow context --explain, then create or claim an assignment in an AI-DLC worktree.",
        )

    return PolicyDecision("allow", "active assignment present")


def _payload_paths(payload: dict[str, Any] | None) -> list[str]:
    if not payload:
        return []
    for key in ("paths", "touched_paths", "files"):
        value = payload.get(key)
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return value
    changes = payload.get("changes")
    if isinstance(changes, list):
        paths = []
        for change in changes:
            if isinstance(change, dict) and isinstance(change.get("path"), str):
                paths.append(change["path"])
        return paths
    return []


def _command_path_args(argv: list[str]) -> list[str]:
    if not argv:
        return []
    command = argv[0]
    if command in {"touch", "mkdir", "rm"}:
        return [item for item in argv[1:] if not item.startswith("-")]
    if command in {"mv", "cp"}:
        return [item for item in argv[1:] if not item.startswith("-")]
    if argv[:2] == ["git", "add"]:
        return [item for item in argv[2:] if not item.startswith("-")]
    return []


def extract_touched_paths(argv: list[str], payload: dict[str, Any] | None = None) -> tuple[str, ...]:
    paths = _payload_paths(payload) or _command_path_args(argv)
    return tuple(path for path in paths if path and path != "--")


def _assignment_worktree(assignment: dict[str, object]) -> Path | None:
    worktree = assignment.get("worktree")
    if not isinstance(worktree, dict):
        return None
    raw = worktree.get("path")
    return Path(raw).resolve(strict=False) if isinstance(raw, str) else None


def _relative_to_worktree(raw_path: str, cwd: Path, worktree: Path) -> str | None:
    path = Path(raw_path)
    absolute = path if path.is_absolute() else cwd / path
    resolved = absolute.resolve(strict=False)
    if resolved == worktree:
        return "."
    if worktree not in resolved.parents:
        return None
    return resolved.relative_to(worktree).as_posix()


def _matches_any(path: str, patterns: list[str]) -> bool:
    if not patterns:
        return False
    if path == "." and any(pattern in {".", "**", "*"} for pattern in patterns):
        return True
    return any(fnmatch(path, pattern) or fnmatch(path + "/", pattern) for pattern in patterns)


def _scope_patterns(assignment: dict[str, object], key: str) -> list[str]:
    scope = assignment.get("scope")
    if not isinstance(scope, dict):
        return []
    raw = scope.get(key)
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, str)]


def _immutable_patterns() -> list[str]:
    path_rules = load_policy_matrices().path.get("path_rules", {})
    if not isinstance(path_rules, dict):
        return []
    immutable = path_rules.get("immutable_globs", [])
    if not isinstance(immutable, list):
        return []
    return [item for item in immutable if isinstance(item, str)]


def _role_can_mutate(assignment: dict[str, object]) -> bool:
    role = assignment.get("role")
    if not isinstance(role, str):
        return False
    roles = load_policy_matrices().role.get("roles", {})
    if not isinstance(roles, dict):
        return False
    config = roles.get(role)
    return isinstance(config, dict) and config.get("can_mutate_scope") is True


def _evaluate_path_scope(
    touched_paths: tuple[str, ...],
    ctx: ResolvedWorkspace,
    assignment: dict[str, object],
) -> PolicyDecision | None:
    if not touched_paths:
        return None
    worktree = _assignment_worktree(assignment)
    if worktree is None:
        return PolicyDecision("deny", "mutation path scope cannot be evaluated without worktree")
    cwd = Path(ctx.cwd).resolve(strict=False)
    writable = _scope_patterns(assignment, "writable")
    forbidden = _scope_patterns(assignment, "forbidden")
    immutable = _immutable_patterns()

    normalized: list[str] = []
    for raw_path in touched_paths:
        relative = _relative_to_worktree(raw_path, cwd, worktree)
        if relative is None:
            return PolicyDecision(
                "deny",
                f"mutation path is outside assignment worktree: {raw_path}",
                touched_paths=touched_paths,
            )
        normalized.append(relative)
        if _matches_any(relative, forbidden):
            return PolicyDecision(
                "deny",
                f"mutation path is forbidden by assignment scope: {relative}",
                touched_paths=touched_paths,
            )
        if _matches_any(relative, immutable):
            return PolicyDecision(
                "deny",
                f"mutation path is immutable by careflow policy: {relative}",
                touched_paths=touched_paths,
            )
        if not _matches_any(relative, writable):
            return PolicyDecision(
                "deny",
                f"mutation path is outside assignment writable scope: {relative}",
                touched_paths=touched_paths,
            )
    return PolicyDecision(
        "allow",
        "careflow evidence and path scope permit mutation",
        touched_paths=tuple(normalized),
    )


def evaluate_command_for_context(
    argv: list[str],
    ctx: ResolvedWorkspace,
    payload: dict[str, Any] | None = None,
) -> PolicyDecision:
    base = evaluate_command(argv, has_active_assignment=False)
    if base.decision == "allow":
        return base
    if base.reason in {
        "destructive command blocked",
        "recursive removal command blocked",
        "recursive find delete command blocked",
    }:
        return base

    if ctx.workspace_kind == "polyrepo_parent":
        return PolicyDecision(
            "deny",
            "mutation from a polyrepo parent is blocked; enter a child repository worktree",
            "Run careflow context --explain and cd into the assigned child repository worktree.",
        )

    evidence = active_evidence(ctx.case_id, ctx.assignment_id, cwd=ctx.cwd)
    missing = [name for name, ok in evidence.items() if not ok]
    if missing:
        return PolicyDecision(
            "deny",
            "mutation missing required careflow evidence: " + ", ".join(missing),
            "Run careflow context --explain, create or claim an assignment, and enter an AI-DLC managed worktree.",
        )
    try:
        assignment = load_assignment(str(ctx.case_id), str(ctx.assignment_id))
    except (OSError, ValueError) as exc:
        return PolicyDecision("deny", f"assignment evidence could not be loaded: {exc}")
    if not _role_can_mutate(assignment):
        return PolicyDecision(
            "deny",
            "assignment role is not allowed to mutate source scope",
            "Use a dlc_repo_worker assignment for source mutation, or record verifier/evaluator output with careflow report commands.",
        )

    scoped = _evaluate_path_scope(extract_touched_paths(argv, payload), ctx, assignment)
    if scoped:
        return scoped
    return PolicyDecision(
        "deny",
        "mutation path scope cannot be evaluated without touched paths",
        "Retry with a command or hook payload that exposes the touched paths, or split the work into explicit scoped file operations.",
    )
