---
name: aidlc-discharge
description: Prepare handoff, final checks, merge readiness, and discharge summary.
---

# AI-DLC Discharge

Use this skill to close a case with evidence, residual risks, and handoff notes.

## Procedure

1. Check `careflow discharge status --case-id <case>`.
2. Confirm there are no open assignments, blockers, or incidents.
3. Confirm at least one passed verification report and one accepted evaluation report exist.
4. Record handoff with `careflow discharge handoff --case-id <case> --summary "<handoff>"`.
5. Record readiness with `careflow discharge ready --case-id <case>`.

If readiness fails, fix the listed blocker rather than bypassing the hook checkpoint.
