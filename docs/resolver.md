# Resolver Design

The resolver is the first hard boundary in Codex Careflow. Codex may start from a monorepo root, subdirectory, polyrepo parent, child repo, managed worktree, Codex-managed worktree, or an unknown folder. The resolver must answer where the agent is before any mutation policy is evaluated.

## Inputs

- Current working directory
- Environment variables
- Optional Codex hook payload from stdin
- Local workspace manifests
- Git metadata
- Runtime state indexes in later phases

## Precedence

1. Walk upward for `.aidlc/workspace.yaml`
2. Walk upward for `aidlc.workspace.yaml`
3. Detect git root with `git rev-parse --show-toplevel`
4. Detect worktree shape and Codex worktree environment
5. Use attached assignment state when cwd is inside a recorded worktree
6. Fall back to `unknown`

Local manifest and git evidence have priority over user-level defaults. This prevents a stale user config from authorizing mutation in the wrong repository.

## Search Boundary

Tests and controlled probes may set:

```text
CAREFLOW_RESOLVER_STOP_AT=/path/to/root
```

When set, parent traversal stops at that directory. This prevents unrelated parent manifests, such as a temporary probe under `/tmp/.aidlc`, from contaminating isolated resolver tests.

## Workspace Classification

- `monorepo`: `.aidlc/workspace.yaml` or `aidlc.workspace.yaml` declares `kind: monorepo`
- `polyrepo_parent`: manifest declares `kind: polyrepo` and cwd is the workspace root
- `child_repo`: manifest declares `kind: polyrepo` and cwd falls under one of `repos[].path`
- `plain_repo`: no Careflow manifest, but git root exists
- `unknown`: no manifest and no git root

For manifest workspaces, `repo_key` and `repo_root` are resolved from `repos[].path`.

Active case and assignment can be provided through:

```text
CAREFLOW_CASE_ID
CAREFLOW_ASSIGNMENT_ID
```

If those variables are absent, the resolver scans the state store for an assignment whose attached worktree contains the current directory. This lets Codex start inside an attached AI-DLC-managed or Codex-managed worktree without manual environment setup.

## Failure Behavior

Unknown context is not fatal for read-only commands. It is fatal for mutation and escalation until a workspace, case, assignment, lease, and managed worktree are resolved.
