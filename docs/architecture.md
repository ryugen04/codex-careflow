# Architecture

Implementation order:

1. Resolver
2. State and transitions
3. Worktree manager
4. Policy evaluator
5. Codex hook dispatcher
6. Skills
7. dotfiles installer

Hooks are enforcement points, not the lifecycle brain. They call the same resolver and policy evaluator used by CLI tests.

Current status:

- Resolver, state store, plan/assignment/lease evidence, and first safe mutation allow path are implemented.
- Worktree create/list/status/remove/prune and indexed managed worktrees are implemented.
- Incident open/report/triage/contain/resolve/close is implemented as a minimal lifecycle.
- Hook handling is implemented for SessionStart, UserPromptSubmit, PreToolUse, PermissionRequest, PostToolUse, and Stop at the current policy depth.
- Mutation policy checks evidence, role, attached worktree kind, and touched path scope.

Supporting design documents:

- [Resolver](resolver.md)
- [State And Transitions](state.md)
- [Policy And Hooks](policy-and-hooks.md)
- [dotfiles Integration](dotfiles-integration.md)
