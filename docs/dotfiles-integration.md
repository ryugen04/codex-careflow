# dotfiles Integration

`dotfiles` installs personal defaults and local development wiring only. It must not contain canonical Codex Careflow runtime state.

Allowed in dotfiles:

- Codex user config
- `AGENTS.md` standing orders
- coarse `.rules` files
- `hooks.json` that delegates to `careflow codex-hook`
- local path/version pin
- doctor script
- launchd/systemd scheduler definitions

Forbidden in dotfiles:

- event logs
- resolver indexes
- assignment or lease state
- worktree indexes
- audit outputs
- generated `.worktrees`

The canonical runtime state root is `~/.local/state/codex-careflow`.

## Doctor Expectations

`packages/codex-careflow/doctor.sh` checks:

- `careflow` is on `PATH`
- `aidlc` compatibility alias is on `PATH`
- local development repo exists
- plugin manifest exists
- runtime state root is outside repos
- dotfiles does not contain runtime state

It must not create cases, assignments, worktrees, or audit records.
