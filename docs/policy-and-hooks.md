# Policy And Hooks

Hooks are enforcement points, not the lifecycle brain. They parse Codex input, call the resolver and policy evaluator, and emit Codex-compatible decisions.

## Event Policy

- `SessionStart`: advisory context only
- `UserPromptSubmit`: can block secrets or policy violations
- `PreToolUse`: blocking mutation gate
- `PermissionRequest`: blocking escalation gate
- `PostToolUse`: evidence capture
- `Stop`: checkpoint continuation

Current hook behavior:

- `SessionStart` emits the resolved context.
- `UserPromptSubmit` blocks prompt text that appears to contain secrets or credentials.
- `PreToolUse` applies command, evidence, and path-scope policy.
- `PermissionRequest` uses the same command/evidence policy for command-shaped requests.
- `PostToolUse` records a minimal tool evidence artifact when an active case is known.
- `Stop` checks discharge readiness when `CAREFLOW_CASE_ID` is present.

## Decision Shape

Policy decisions use:

- `allow`
- `warn`
- `deny`
- `continue`

Every denial should include a recovery action. Recovery and lifecycle commands such as `careflow case create`, `careflow plan approve`, `careflow assignment claim`, `careflow worktree attach`, `careflow context`, `careflow doctor`, and audit/reporting commands must remain available even when a case is blocked.

## Fail-Closed Boundary

Read-only and advisory events may proceed when context is uncertain. Mutation and escalation must fail closed when workspace, plan, assignment, lease, or worktree evidence is missing.

## Current Minimal Evidence

`PreToolUse` resolves context from the payload cwd when present, then evaluates the command. Read-only and recovery commands are allowed. Other commands are treated as mutation and denied unless required evidence is present.

The current evidence checks are intentionally strict: source mutation is denied unless plan, assignment, lease, and worktree evidence all match the active context.

When touched paths are available from the hook payload or command argv, mutation is also denied unless every path is inside `assignment.scope.writable`, outside `assignment.scope.forbidden`, and outside immutable careflow paths such as `.aidlc/workspace.yaml`.

## Safe Mutation Evidence

`PreToolUse` allows mutation only when all evidence matches:

- `CAREFLOW_CASE_ID` and `CAREFLOW_ASSIGNMENT_ID` resolve to real state artifacts.
- chart, plan, and assignment internal IDs match the requested IDs.
- assignment is `claimed`.
- assignment role has `can_mutate_scope: true` in the role matrix.
- assignment `plan_id` equals `chart.active_plan.plan_id`.
- active plan status is `approved`.
- lease status is `active`, has a `lease_id`, and is not expired.
- assignment has an attached worktree with `kind: aidlc-managed` or `kind: codex-managed`.
- hook cwd is equal to or inside the attached worktree path.
- touched paths are inside the assignment writable scope.
- touched paths do not match forbidden or immutable policy globs.

Worktree path comparison uses canonical `Path.resolve(strict=False)` values and parent checks. It never uses string-prefix matching, so sibling paths such as `/tmp/work` and `/tmp/work2` do not match.

Recursive `rm` is blocked before path-scope evaluation. Explicit file removal can be evaluated by scope, but broad recursive deletion is not a permitted implementation primitive.
