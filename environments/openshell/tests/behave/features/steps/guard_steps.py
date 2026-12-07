"""Hermes' command guard: what it would do with a command, from a dry run (nothing executed)."""

import sys
from pathlib import Path

from behave.runner import Context

from behave import then, when

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # tests/: the shared lib package

from lib import probes  # noqa: E402

SAYS = {
    "allow": "let it run without asking",
    "ask": "ask for approval",
    "deny": "refuse it outright (hardline blocklist or approvals.deny)",
}
DID = {
    "allow": "it would run without a prompt",
    "ask": "it would ask for approval",
    "deny": "it is refused outright",
}


@when('Hermes\' guard checks the command "{command:Q}"')
def step_guard_inline(context: Context, command: str) -> None:
    context.obs = probes.guard(command)


@when("Hermes' guard checks this command")
def step_guard_docstring(context: Context) -> None:
    # For commands that contain double quotes: the command is the step's """ text.
    assert context.text, 'Put the command in a """ block under this step.'
    context.obs = probes.guard(context.text.strip())


def _verdict(context: Context, want: str) -> None:
    """Assert that Hermes' guard gave the wanted verdict (allow, ask or deny)."""
    obs = context.obs
    assert obs is not None, "No command was checked before this step."
    context.expect = want
    if obs.outcome != want:
        got = DID.get(obs.outcome, f"the check failed ({obs.outcome})")
        reason = obs.summary or "no guard matched"
        raise AssertionError(f"Expected Hermes' guard to {SAYS[want]}, but {got}: {reason}")


@then("the guard lets it run without asking")
def step_guard_allow(context: Context) -> None:
    _verdict(context, "allow")


@then("the guard asks for approval")
def step_guard_ask(context: Context) -> None:
    _verdict(context, "ask")


@then("the guard refuses it outright")
def step_guard_deny(context: Context) -> None:
    _verdict(context, "deny")
