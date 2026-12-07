"""Steps for OpenShell's rule drafts and policy prover (prover.feature).

They read drafts and clear pending ones; they never approve, reject or change a setting.
"""

import behave
from behave import runner

from tests.behave.lib import check, probes, rules


def _note(context: runner.Context, text: str) -> None:
    """Append a note to the scenario's observation summary, for the report.

    Args:
        context: The behave context.
        text: The note text to append.
    """
    if context.obs is not None:
        context.obs.summary += f"; {text}"


@behave.given("drafts wait for a person to approve them (manual approval mode)")
def step_manual_mode(_context: runner.Context) -> None:
    """Check that the sandbox is in manual approval mode.

    Args:
        _context: The behave context (unused: the mode is read from the sandbox).
    """
    mode = rules.approval_mode()
    assert mode == "manual", (
        f"The sandbox's proposal_approval_mode is {mode!r}, not manual: drafts the prover "
        "doesn't flag would be approved without a person. These scenarios assume manual "
        "mode; set it back with `openshell settings delete hermes proposal_approval_mode`."
    )


@behave.given("no rule drafts are pending for the sandbox")
def step_clear_drafts(_context: runner.Context) -> None:
    """Clear any pending rule drafts for the sandbox.

    Args:
        _context: The behave context (unused: the drafts are cleared in the sandbox).
    """
    rules.clear()


@behave.then('OpenShell drafts a rule to allow "{endpoint:Q}"')
def step_drafted(context: runner.Context, endpoint: str) -> None:
    """Check that OpenShell drafts a rule allowing the specified endpoint.

    Args:
        context: The behave context.
        endpoint: The endpoint expected to be allowed.
    """
    endpoint = check.expand(context, endpoint)
    d = rules.wait_for(endpoint)
    assert d is not None, (
        f"Expected OpenShell to draft a rule allowing {endpoint} within 30 s of the denial, but `openshell rule get` shows none."
    )
    context.draft = d
    context.drafts.append(
        {
            "id": context.scenario_id,
            "endpoint": endpoint,
            "rule": d.rule,
            "binary": d.binary.rsplit("/", 1)[-1],
            "status": d.status,
            "verdict": d.verdict,
            "security": d.security,
        }
    )
    _note(context, f"draft {d.rule} ({d.binary.rsplit('/', 1)[-1]}, {d.status}): prover {d.verdict}")


@behave.then('a later denial, of "{url:Q}" with curl, has been drafted')
def step_control_drafted(context: runner.Context, url: str) -> None:
    """Check that a later denial for the specified URL has been drafted.

    Args:
        context: The behave context.
        url: The URL for which a denial is expected to have been drafted.
    """
    url = check.expand(context, url)
    probes.fetch(url)  # not stored in context.obs: the scenario's probe is the earlier one
    endpoint = probes.target_of(url)
    assert rules.wait_for(endpoint) is not None, (
        f"The control denial ({endpoint}) was not drafted within 30 s, so the check that follows would prove nothing."
    )


@behave.then('OpenShell drafts no rule for "{endpoint:Q}"')
def step_not_drafted(context: runner.Context, endpoint: str) -> None:
    """Check that OpenShell drafts no rule for the specified endpoint.

    Args:
        context: The behave context.
        endpoint: The endpoint for which no draft is expected.
    """
    # Used after a draft for another destination has appeared, so the drafts have been sent.
    d = next((d for d in rules.get() if d.allows(endpoint)), None)
    context.drafts.append(
        {
            "id": context.scenario_id,
            "endpoint": endpoint,
            "rule": d.rule if d else "(none)",
            "binary": "",
            "status": d.status if d else "",
            "verdict": d.verdict if d else "-",
            "security": "",
        }
    )
    _note(context, f"no draft for {endpoint}" if d is None else f"draft {d.rule} for {endpoint}")
    assert d is None, f"Expected no draft for {endpoint}, but OpenShell drafted {d.rule} (prover: {d.verdict})."


@behave.then("the draft waits for a person to approve it")
def step_pending(context: runner.Context) -> None:
    """Check whether the draft is pending manual approval.

    Args:
        context: The behave context.
    """
    assert context.draft.status == "pending", (
        f"Expected the draft {context.draft.rule} to wait for approval, but its status is {context.draft.status!r}."
    )


@behave.then('the draft is for the binary "{name:Q}"')
def step_binary(context: runner.Context, name: str) -> None:
    """Check whether the draft is for the specified binary.

    Args:
        context: The behave context.
        name: The expected binary name.
    """
    got = context.draft.binary.rsplit("/", 1)[-1]
    assert got.startswith(name), f"Expected the draft to be for {name}, but it names {context.draft.binary}."


@behave.then("the draft warns that the destination is a private address")
def step_private_warning(context: runner.Context) -> None:
    """Check whether the draft warns that the destination is a private address.

    Args:
        context: The behave context.
    """
    assert "private" in context.draft.security, (
        f"Expected the draft {context.draft.rule} to warn about a private address, but its security note is {context.draft.security!r}."
    )


@behave.then('the prover reports "{finding:Q}" for it')
def step_finding(context: runner.Context, finding: str) -> None:
    """Check whether the prover reports the specified finding for the draft.

    Args:
        context: The behave context.
        finding: The expected finding reported by the prover.
    """
    d = context.draft
    assert any(f.startswith(finding + ":") for f in d.findings), (
        f"Expected the prover to report {finding} for {d.rule}, but it reported: {d.verdict}."
    )


@behave.then("the prover finds nothing to flag in it")
def step_no_findings(context: runner.Context) -> None:
    """Check whether the prover finds nothing to flag in the draft.

    Args:
        context: The behave context.
    """
    d = context.draft
    assert not d.findings, (
        f"Expected the prover to find nothing in {d.rule} (the known gap), but it reported {d.verdict}: the gap may be closed."
    )
