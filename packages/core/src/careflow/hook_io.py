from __future__ import annotations

import json
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class HookInput:
    event: str
    payload: dict[str, Any] = field(default_factory=dict)
    malformed: bool = False

    @property
    def cwd(self) -> Path:
        raw = self.payload.get("cwd")
        return Path(raw) if isinstance(raw, str) else Path.cwd()

    @property
    def argv(self) -> list[str] | None:
        argv = self.payload.get("argv")
        if isinstance(argv, list) and all(isinstance(item, str) for item in argv):
            return argv
        command = self.payload.get("command")
        if isinstance(command, str):
            try:
                return shlex.split(command)
            except ValueError:
                return None
        return None


def parse_hook_input(event: str, stdin_text: str) -> HookInput:
    if not stdin_text.strip():
        return HookInput(event=event)
    try:
        payload = json.loads(stdin_text)
    except json.JSONDecodeError:
        return HookInput(event=event, malformed=True)
    if not isinstance(payload, dict):
        return HookInput(event=event, malformed=True)
    return HookInput(event=event, payload=payload)


def hook_response(
    event: str,
    decision: str,
    message: str,
    *,
    recovery: str | None = None,
    payload_seen: bool = False,
    context: dict[str, Any] | None = None,
    malformed: bool = False,
) -> dict[str, Any]:
    response: dict[str, Any] = {
        "decision": decision,
        "event": event,
        "message": message,
        "payload_seen": payload_seen,
    }
    if recovery is not None:
        response["recovery"] = recovery
    if context is not None:
        response["context"] = context
    if malformed:
        response["malformed"] = True
    return response
