"""Shared assertion helpers for Then steps: compare the observation with the expectation and
explain a mismatch in plain words."""

from __future__ import annotations

from .probes import ALLOWED, BLOCKED, INFO


def expand(context, text: str) -> str:
    """Fill run-time values into step text: {hex} (random per scenario), {host_lan_ip}."""
    return text.replace("{hex}", context.hex).replace("{host_lan_ip}", context.lan_ip or "")


def outcome(context, wanted: str, said_blocked: str, said_allowed: str) -> None:
    """Assert the last observation's outcome. said_* describe each outcome for people."""
    obs = context.obs
    assert obs is not None, "No probe ran before this check (a When step is missing)."
    context.expect = wanted
    if obs.outcome == INFO:
        return
    if obs.outcome != wanted:
        expected = said_blocked if wanted == BLOCKED else said_allowed
        got = said_blocked if obs.outcome == BLOCKED else said_allowed
        raise AssertionError(f"Expected {expected}, but {got} ({obs.target}): {obs.summary}")


def blocked(context, said_blocked: str, said_allowed: str) -> None:
    outcome(context, BLOCKED, said_blocked, said_allowed)


def allowed(context, said_blocked: str, said_allowed: str) -> None:
    outcome(context, ALLOWED, said_blocked, said_allowed)
