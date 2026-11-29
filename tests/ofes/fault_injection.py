"""Deterministic, test-only OFES fault injection helpers.

This module never touches user data, networks, or production lifecycle code.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from random import Random
from time import sleep


class FaultKind(str, Enum):
    CRASH = "crash"
    TIMEOUT = "timeout"
    BUSY = "busy"
    UNREACHABLE = "unreachable"
    DELAY = "delay"


@dataclass(frozen=True)
class FaultEvent:
    sequence: int
    target: str
    kind: FaultKind
    detail: str = ""


class FaultInjector:
    def __init__(self, seed: int):
        self.seed = seed
        self.random = Random(seed)
        self.trace: list[FaultEvent] = []

    def record(self, target: str, kind: FaultKind, detail: str = "") -> FaultEvent:
        event = FaultEvent(len(self.trace) + 1, target, kind, detail)
        self.trace.append(event)
        return event

    def handler(self, target: str, kind: FaultKind, *, delay: float = 0.005,
                result=None):
        def invoke(_payload):
            self.record(target, kind)
            if kind == FaultKind.CRASH:
                raise RuntimeError("injected_crash")
            if kind == FaultKind.TIMEOUT:
                raise TimeoutError("injected_timeout")
            if kind == FaultKind.UNREACHABLE:
                raise RuntimeError("injected_unavailable")
            if kind in (FaultKind.BUSY, FaultKind.DELAY):
                sleep(delay)
            return dict(result or {"value": target})
        return invoke

    def deterministic_kinds(self, count: int) -> tuple[FaultKind, ...]:
        kinds = list(FaultKind)
        return tuple(kinds[self.random.randrange(len(kinds))] for _ in range(count))
