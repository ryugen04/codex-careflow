from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any

import yaml


POLICY_FILES = (
    "command-matrix.yaml",
    "path-matrix.yaml",
    "phase-matrix.yaml",
    "role-matrix.yaml",
    "event-matrix.yaml",
    "incident-severity-matrix.yaml",
)


@dataclass(frozen=True)
class CommandMatrix:
    read_only_prefixes: tuple[tuple[str, ...], ...]
    recovery_prefixes: tuple[tuple[str, ...], ...]
    destructive_prefixes: tuple[tuple[str, ...], ...]
    mutation_prefixes: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class PolicyMatrices:
    command: CommandMatrix
    path: dict[str, Any]
    phase: dict[str, Any]
    role: dict[str, Any]
    event: dict[str, Any]
    incident_severity: dict[str, Any]


def _read_policy_file(name: str) -> dict[str, Any]:
    text = resources.files("careflow").joinpath("policies", name).read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError(f"policy file must contain a mapping: {name}")
    return data


def _prefixes(data: dict[str, Any], key: str) -> tuple[tuple[str, ...], ...]:
    raw = data.get(key, [])
    if not isinstance(raw, list):
        raise ValueError(f"policy key must be a list: {key}")
    prefixes: list[tuple[str, ...]] = []
    for item in raw:
        if not isinstance(item, list) or not all(isinstance(part, str) for part in item):
            raise ValueError(f"policy prefix must be a string list: {key}")
        prefixes.append(tuple(item))
    return tuple(prefixes)


@lru_cache(maxsize=1)
def load_policy_matrices() -> PolicyMatrices:
    loaded = {name: _read_policy_file(name) for name in POLICY_FILES}
    command_data = loaded["command-matrix.yaml"]
    return PolicyMatrices(
        command=CommandMatrix(
            read_only_prefixes=_prefixes(command_data, "read_only_prefixes"),
            recovery_prefixes=_prefixes(command_data, "recovery_prefixes"),
            destructive_prefixes=_prefixes(command_data, "destructive_prefixes"),
            mutation_prefixes=_prefixes(command_data, "mutation_prefixes"),
        ),
        path=loaded["path-matrix.yaml"],
        phase=loaded["phase-matrix.yaml"],
        role=loaded["role-matrix.yaml"],
        event=loaded["event-matrix.yaml"],
        incident_severity=loaded["incident-severity-matrix.yaml"],
    )
