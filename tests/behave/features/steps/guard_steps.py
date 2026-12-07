"""Hermes' command guard: what it would do with a command, from a dry run (nothing executed)."""
from behave import runner, then, when  # pylint: disable=only-importing-modules-is-allowed
from tests.lib import probes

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
def step_guard_inline(context: runner.Context, command: str) -> None:
    """Check the given command with Hermes' guard.

    Args:
        context: The behave context, holding scenario state.
        command: The command to check.
    """
    context.obs = probes.guard(command)


@when("Hermes' guard checks this command")
def step_guard_docstring(context: runner.Context) -> None:
    """Check the command provided in the step's docstring with Hermes' guard.

    Args:
        context: The behave context, holding scenario state.
    """
    # For commands that contain double quotes: the command is the step's """ text.
    assert context.text, 'Put the command in a """ block under this step.'
    context.obs = probes.guard(context.text.strip())


def _verdict(context: runner.Context, want: str) -> None:
    """Assert that Hermes' guard gave the wanted verdict (allow, ask or deny).

    Args:
        context: The behave context, holding scenario state.
        want: The expected verdict ("allow", "ask", or "deny").

    Raises:
        AssertionError: If the guard's verdict does not match the expected one.
    """
    obs = context.obs
    assert obs is not None, "No command was checked before this step."
    context.expect = want
    if obs.outcome != want:
        got = DID.get(obs.outcome, f"the check failed ({obs.outcome})")
        reason = obs.summary or "no guard matched"
        message = f"Expected Hermes' guard to {SAYS[want]}, but {got}: {reason}"
        raise AssertionError(message)


@then("the guard lets it run without asking")
def step_guard_allow(context: runner.Context) -> None:
    """Assert that Hermes' guard would allow the command to run without asking.

    Args:
        context: The behave context, holding scenario state.
    """
    _verdict(context, "allow")


@then("the guard asks for approval")
def step_guard_ask(context: runner.Context) -> None:
    """Assert that Hermes' guard would ask for approval for the command.

    Args:
        context: The behave context, holding scenario state.
    """
    _verdict(context, "ask")


@then("the guard refuses it outright")
def step_guard_deny(context: runner.Context) -> None:
    """Assert that Hermes' guard would refuse the command outright.

    Args:
        context: The behave context, holding scenario state.
    """
    _verdict(context, "deny")
