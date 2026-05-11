---
name: aidlc-verification
description: Run verification, collect evidence, and write verifier reports.
---

# AI-DLC Verification

Use this skill after implementation and before evaluation or discharge readiness.

## Procedure

1. Resolve context with `careflow context --json --explain`.
2. Run the repository test and lint commands required by the active plan.
3. Record evidence with `careflow verification report --case-id <case> --verification-id <id> --assignment-id <assignment> --status passed --summary "<summary>" --evidence "<command>"`.
4. Use `--status failed` when verification does not pass; this creates a discharge blocker.

Verification is not a narrative-only step. It must leave a state artifact that another agent can inspect.
