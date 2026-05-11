---
name: aidlc-policy-improvement
description: Turn repeated incidents, blockers, and stale assignments into approved policy improvement cases.
---

# AI-DLC Policy Improvement

Use this skill to propose changes to policies, hooks, rules, skills, schemas, or tests.

## Procedure

1. Run `careflow audit run` or inspect the latest audit report.
2. Identify the repeated failure mode, missing guardrail, or unclear workflow step.
3. Create an improvement case with `careflow improvement propose --improvement-id <id> --title "<title>" --finding "<finding>"`.
4. Link the source case with `--source-case-id` when the improvement comes from a concrete case.

Policy improvement work should change the system behavior, documentation, or defaults so the same failure is less likely to recur.
