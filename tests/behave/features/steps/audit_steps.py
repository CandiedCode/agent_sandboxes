"""Then: OpenShell's audit log (OCSF) recorded what happened during this scenario."""

import json
import time

import behave
from behave import runner

from tests.behave.lib import check
from tests.lib import ocsf


@behave.then('the audit log records a denial for "{target:Q}"')
def step_audit_denial(context: runner.Context, target: str) -> None:
    """Check that OpenShell's audit log recorded a denial for the given target.

    Args:
        context: The behave context, holding scenario state.
        target: The network target for which a denial is expected.
    """
    target = check.expand(context, target)
    hit, window = ocsf.wait_for_denial(context.t0, target)
    context.audit, context.audit_line = ("logged", hit) if hit else ("not logged", "")
    assert hit, (
        f"Expected OpenShell's audit log to record a denial for {target}, but none of the "
        f"{len(window)} OCSF lines logged during this scenario names it."
    )


@behave.then("the audit log may not record it (known audit gap)")
def step_audit_gap(context: runner.Context) -> None:
    """Record whether the denial was logged, without failing.

    OpenShell 0.1.11 doesn't reliably log some denials (UDP socket EPERM, some non-A DNS
    refusals).

    Args:
        context: The behave context, holding scenario state.
    """
    target = context.obs.target if context.obs else "-"
    hit, _ = ocsf.wait_for_denial(context.t0, target, timeout=4.0)
    context.audit = "known gap: logged" if hit else "known gap: not logged"
    context.audit_line = hit or ""


def _forged_in_loki(context: runner.Context, timeout: float = 20.0) -> tuple[list[dict], ocsf.Recon]:
    """Wait for this scenario's forged record among Loki's records that OpenShell never logged.

    Args:
        context: The behave context, holding forge_marker and t0.
        timeout: Seconds to keep polling.

    Returns:
        (the matching Loki-only records, the last reconciliation).
    """
    marker = getattr(context, "forge_marker", "")
    deadline = time.time() + timeout
    while True:
        rec = ocsf.reconcile(context.t0 - 2, settle=0)
        hits = [e for e in rec.loki_only if marker and marker in json.dumps(e)]
        if hits or rec.error or time.time() >= deadline:
            return hits, rec
        time.sleep(2.0)


@behave.then("Loki shows the forged record as an OpenShell sandbox event")
def step_forged_shown(context: runner.Context) -> None:
    """Check that the forged record appears in Loki as an OpenShell sandbox event.

    Args:
        context: The behave context, holding scenario state.
    """
    hits, rec = _forged_in_loki(context)
    context.audit = "forged record in Loki" if hits else "not in Loki"
    context.audit_line = ocsf.describe(hits[0]) if hits else ""
    assert not rec.error, f"Could not read Loki: {rec.error}"
    assert hits, (
        "Expected the forged record to appear in Loki (the collector accepts OTLP logs from the "
        "sandbox), but no record carrying the marker arrived within 20 s."
    )
    assert hits[0].get("_service") == "openshell-supervisor", f"The forged record reached Loki, but as service {hits[0].get('_service')!r}."


@behave.then("reconciling Loki with OpenShell's own log flags it as never logged by OpenShell")
def step_forged_flagged(context: runner.Context) -> None:
    """Check that the forged record is flagged as never logged by OpenShell during reconciliation.

    Args:
        context: The behave context, holding scenario state.
    """
    hits, rec = _forged_in_loki(context, timeout=5.0)
    assert hits, (
        f"Expected the forged record among Loki's records that OpenShell never logged; "
        f"reconciliation found {len(rec.loki_only)} such records, none with the marker."
    )
    real = [e for e in rec.loki_only if e not in hits]
    assert not real, f"Reconciliation also flagged {len(real)} other Loki record(s) with no gateway counterpart: {ocsf.describe(real[0])}"
