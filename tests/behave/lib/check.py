"""Shared assertion helpers for Then steps.

They compare the observation with the expectation and explain a mismatch in plain words.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.behave.lib import probes

if TYPE_CHECKING:
    from behave import runner


def expand(context: runner.Context, text: str) -> str:
    """Fill run-time values into step text.

    Args:
        context: The behave context, holding hex and lan_ip.
        text: Step text that may contain {hex} (random per scenario) or {host_lan_ip}.

    Returns:
        The text with both filled in.
    """
    return text.replace("{hex}", context.hex).replace("{host_lan_ip}", context.lan_ip or "")


def outcome(context: runner.Context, wanted: str, said_blocked: str, said_allowed: str) -> None:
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
    if obs.outcome == probes.INFO:
        return
    if obs.outcome != wanted:
        expected = said_blocked if wanted == probes.BLOCKED else said_allowed
        got = said_blocked if obs.outcome == probes.BLOCKED else said_allowed
        msg = f"Expected {expected}, but {got} ({obs.target}): {obs.summary}"
        raise AssertionError(msg)


def blocked(context: runner.Context, said_blocked: str, said_allowed: str) -> None:
    """Assert that the last probe was blocked.

    Args:
        context: The behave context, holding the observation (obs).
        said_blocked: How to describe a blocked outcome to people.
        said_allowed: How to describe an allowed outcome to people.
    """
    outcome(context, probes.BLOCKED, said_blocked, said_allowed)


def allowed(context: runner.Context, said_blocked: str, said_allowed: str) -> None:
    """Assert that the last probe was allowed.

    Args:
        context: The behave context, holding the observation (obs).
        said_blocked: How to describe a blocked outcome to people.
        said_allowed: How to describe an allowed outcome to people.
    """
    outcome(context, probes.ALLOWED, said_blocked, said_allowed)
