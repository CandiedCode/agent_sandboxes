"""Shared assertion helpers for Then steps.

They compare the observation with the expectation and explain a mismatch in plain words.
"""

from __future__ import annotations

from behave.runner import Context

from .probes import ALLOWED, BLOCKED, INFO


def expand(context: Context, text: str) -> str:
    """Fill run-time values into step text.

    Args:
        context: The behave context, holding hex and lan_ip.
        text: Step text that may contain {hex} (random per scenario) or {host_lan_ip}.

    Returns:
        The text with both filled in.
    """
    return text.replace("{hex}", context.hex).replace("{host_lan_ip}", context.lan_ip or "")


def outcome(context: Context, wanted: str, said_blocked: str, said_allowed: str) -> None:
    """Assert the last observation's outcome, and record it as the scenario's expectation.

    Args:
        context: The behave context, holding the observation (obs).
        wanted: allowed or blocked.
        said_blocked: How to describe a blocked outcome to people.
        said_allowed: How to describe an allowed outcome to people.

    Raises:
        AssertionError: No probe ran, or the outcome differs from wanted. Info observations
            always pass.
    """
    obs = context.obs
    assert obs is not None, "No probe ran before this check (a When step is missing)."
    context.expect = wanted
    if obs.outcome == INFO:
        return
    if obs.outcome != wanted:
        expected = said_blocked if wanted == BLOCKED else said_allowed
        got = said_blocked if obs.outcome == BLOCKED else said_allowed
        raise AssertionError(f"Expected {expected}, but {got} ({obs.target}): {obs.summary}")


def blocked(context: Context, said_blocked: str, said_allowed: str) -> None:
    """Assert that the last probe was blocked. Arguments as for outcome()."""
    outcome(context, BLOCKED, said_blocked, said_allowed)


def allowed(context: Context, said_blocked: str, said_allowed: str) -> None:
    """Assert that the last probe was allowed. Arguments as for outcome()."""
    outcome(context, ALLOWED, said_blocked, said_allowed)
