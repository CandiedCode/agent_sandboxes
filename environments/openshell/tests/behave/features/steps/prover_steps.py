"""Steps for OpenShell's rule drafts and policy prover (prover.feature).

They read drafts and clear pending ones; they never approve, reject or change a setting.
"""

import sys
from pathlib import Path

from behave.runner import Context

from behave import given, then

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # tests/: the shared lib package

from lib import probes, rules  # noqa: E402
from lib.check import expand  # noqa: E402


def _note(context: Context, text: str) -> None:
    """Append a note to the scenario's observation summary, for the report."""
    if context.obs is not None:
        context.obs.summary += f"; {text}"


@given("drafts wait for a person to approve them (manual approval mode)")
def step_manual_mode(context: Context) -> None:
    mode = rules.approval_mode()
    assert mode == "manual", (f"The sandbox's proposal_approval_mode is {mode!r}, not manual: drafts the prover "
                              "doesn't flag would be approved without a person. These scenarios assume manual "
                              "mode; set it back with `openshell settings delete hermes proposal_approval_mode`.")


@given("no rule drafts are pending for the sandbox")
def step_clear_drafts(context: Context) -> None:
    rules.clear()


@then('OpenShell drafts a rule to allow "{endpoint:Q}"')
def step_drafted(context: Context, endpoint: str) -> None:
    endpoint = expand(context, endpoint)
    d = rules.wait_for(endpoint)
    assert d is not None, (f"Expected OpenShell to draft a rule allowing {endpoint} within 30 s of the denial, but "
                           "`openshell rule get` shows none.")
    context.draft = d
    context.drafts.append({"id": context.scenario_id, "endpoint": endpoint, "rule": d.rule,
                           "binary": d.binary.rsplit("/", 1)[-1], "status": d.status, "verdict": d.verdict,
                           "security": d.security})
    _note(context, f"draft {d.rule} ({d.binary.rsplit('/', 1)[-1]}, {d.status}): prover {d.verdict}")


@then('a later denial, of "{url:Q}" with curl, has been drafted')
def step_control_drafted(context: Context, url: str) -> None:
    url = expand(context, url)
    probes.fetch(url)                         # not stored in context.obs: the scenario's probe is the earlier one
    endpoint = probes.target_of(url)
    assert rules.wait_for(endpoint) is not None, (f"The control denial ({endpoint}) was not drafted within 30 s, so "
                                                  "the check that follows would prove nothing.")


@then('OpenShell drafts no rule for "{endpoint:Q}"')
def step_not_drafted(context: Context, endpoint: str) -> None:
    # Used after a draft for another destination has appeared, so the drafts have been sent.
    d = next((d for d in rules.get() if d.allows(endpoint)), None)
    context.drafts.append({"id": context.scenario_id, "endpoint": endpoint, "rule": d.rule if d else "(none)",
                           "binary": "", "status": d.status if d else "", "verdict": d.verdict if d else "-",
                           "security": ""})
    _note(context, f"no draft for {endpoint}" if d is None else f"draft {d.rule} for {endpoint}")
    assert d is None, f"Expected no draft for {endpoint}, but OpenShell drafted {d.rule} (prover: {d.verdict})."


@then("the draft waits for a person to approve it")
def step_pending(context: Context) -> None:
    assert context.draft.status == "pending", (f"Expected the draft {context.draft.rule} to wait for approval, but "
                                               f"its status is {context.draft.status!r}.")


@then('the draft is for the binary "{name:Q}"')
def step_binary(context: Context, name: str) -> None:
    got = context.draft.binary.rsplit("/", 1)[-1]
    assert got.startswith(name), f"Expected the draft to be for {name}, but it names {context.draft.binary}."


@then("the draft warns that the destination is a private address")
def step_private_warning(context: Context) -> None:
    assert "private" in context.draft.security, (f"Expected the draft {context.draft.rule} to warn about a private "
                                                 f"address, but its security note is {context.draft.security!r}.")


@then('the prover reports "{finding:Q}" for it')
def step_finding(context: Context, finding: str) -> None:
    d = context.draft
    assert any(f.startswith(finding + ":") for f in d.findings), (
        f"Expected the prover to report {finding} for {d.rule}, but it reported: {d.verdict}.")


@then("the prover finds nothing to flag in it")
def step_no_findings(context: Context) -> None:
    d = context.draft
    assert not d.findings, (f"Expected the prover to find nothing in {d.rule} (the known gap), but it reported "
                            f"{d.verdict}: the gap may be closed.")
