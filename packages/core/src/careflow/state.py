from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = 1


def state_root() -> Path:
    base = os.environ.get("XDG_STATE_HOME")
    if base:
        return Path(base) / "codex-careflow"
    return Path.home() / ".local" / "state" / "codex-careflow"


@dataclass(frozen=True)
class Transition:
    entity_type: str
    entity_id: str
    old_state: str
    new_state: str
    actor: str


CASE_TRANSITIONS = {
    "admitted": {"triaged"},
    "triaged": {"conference_planning"},
    "conference_planning": {"plan_pending_review"},
    "plan_pending_review": {"plan_approved"},
    "plan_approved": {"orders_issued"},
    "orders_issued": {"executing"},
    "executing": {"verification_pending"},
    "verification_pending": {"evaluated"},
    "evaluated": {"discharge_ready"},
    "discharge_ready": {"discharged"},
}

ASSIGNMENT_TRANSITIONS = {
    "created": {"claimed"},
    "claimed": {"reported", "blocked", "failed"},
    "reported": {"released"},
    "blocked": {"released"},
    "failed": {"released"},
}

LEASE_TRANSITIONS = {
    "none": {"issued"},
    "issued": {"active", "released", "revoked"},
    "active": {"expired", "released", "revoked"},
}

PLAN_TRANSITIONS = {
    "draft": {"approved", "superseded"},
    "approved": {"superseded"},
}

INCIDENT_TRANSITIONS = {
    "opened": {"triaged"},
    "triaged": {"contained", "resolved"},
    "contained": {"rca_pending"},
    "rca_pending": {"corrective_action_proposed"},
    "corrective_action_proposed": {"corrective_action_approved"},
    "corrective_action_approved": {"resolved"},
    "resolved": {"closed"},
}

TRANSITION_TABLES = {
    "case": CASE_TRANSITIONS,
    "assignment": ASSIGNMENT_TRANSITIONS,
    "lease": LEASE_TRANSITIONS,
    "plan": PLAN_TRANSITIONS,
    "incident": INCIDENT_TRANSITIONS,
}


def validate_transition(transition: Transition) -> None:
    table = TRANSITION_TABLES[transition.entity_type]
    allowed = table.get(transition.old_state, set())
    if transition.new_state not in allowed:
        raise ValueError(
            f"invalid {transition.entity_type} transition: "
            f"{transition.old_state} -> {transition.new_state}"
        )


def append_event(transition: Transition) -> Path:
    validate_transition(transition)
    root = state_root()
    root.mkdir(parents=True, exist_ok=True)
    event_log = root / "event-log.jsonl"
    # The event log is append-only so hook decisions and CLI transitions can be
    # audited even if future projections or YAML artifacts are rebuilt.
    payload = {
        "schema_version": SCHEMA_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": "transition",
        "entity_type": transition.entity_type,
        "entity_id": transition.entity_id,
        "old_state": transition.old_state,
        "new_state": transition.new_state,
        "actor": transition.actor,
    }
    with event_log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")
    return event_log


def transition_from_strings(
    entity_type: str,
    entity_id: str,
    old_state: str,
    new_state: str,
    actor: str,
) -> Path:
    return append_event(
        Transition(
            entity_type=entity_type,
            entity_id=entity_id,
            old_state=old_state,
            new_state=new_state,
            actor=actor,
        )
    )
