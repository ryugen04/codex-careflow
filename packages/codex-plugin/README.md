# Codex Careflow Plugin

This plugin wires Codex hook events to the `careflow` CLI and exposes AI-DLC workflow skills.

## Install

1. Install the CLI:

   ```bash
   uv tool install -e /path/to/codex-careflow --python python3.12 --reinstall
   ```

2. Install the dotfiles package:

   ```bash
   /path/to/dotfiles/install.sh codex codex-careflow
   ```

3. Verify:

   ```bash
   /path/to/dotfiles/packages/codex-careflow/doctor.sh
   careflow doctor
   ```

## Runtime Contract

- Hook commands delegate to `careflow codex-hook <event>`.
- Source mutation requires an approved plan, claimed assignment, active lease, managed worktree, and writable path scope.
- Verification and evaluation reports are required before discharge readiness can be recorded.
- Runtime state is stored under `${XDG_STATE_HOME:-$HOME/.local/state}/codex-careflow`, not in the repository.
