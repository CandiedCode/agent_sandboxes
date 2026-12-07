"""Then: OpenShell's audit log (OCSF) recorded what happened during this scenario."""

import json
import sys
import time
from pathlib import Path

from behave.runner import Context

from behave import then

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # tests/: the shared lib package

from lib import ocsf  # noqa: E402
from lib.check import expand  # noqa: E402


@then('the audit log records a denial for "{target:Q}"')
def step_audit_denial(context: Context, target: str) -> None:
    target = expand(context, target)
    hit, window = ocsf.wait_for_denial(context.t0, target)
    context.audit, context.audit_line = ("logged", hit) if hit else ("not logged", "")
    assert hit, (
        f"Expected OpenShell's audit log to record a denial for {target}, but none of the "
        f"{len(window)} OCSF lines logged during this scenario names it."
    )


@then("the audit log may not record it (known audit gap)")
def step_audit_gap(context: Context) -> None:
    """Record whether the denial was logged, without failing.

    OpenShell 0.1.11 doesn't reliably log some denials (UDP socket EPERM, some non-A DNS
    refusals).
    """
    target = context.obs.target if context.obs else "-"
    hit, _ = ocsf.wait_for_denial(context.t0, target, timeout=4.0)
    context.audit = "known gap: logged" if hit else "known gap: not logged"
    context.audit_line = hit or ""


# ---- Then: the audit trail in Grafana/Loki against OpenShell's own log ---------------------


def _forged_in_loki(context: Context, timeout: float = 20.0) -> tuple[list[dict], ocsf.Recon]:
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


@then("Loki shows the forged record as an OpenShell sandbox event")
def step_forged_shown(context: Context) -> None:
    hits, rec = _forged_in_loki(context)
    context.audit = "forged record in Loki" if hits else "not in Loki"
    context.audit_line = ocsf.describe(hits[0]) if hits else ""
    assert not rec.error, f"Could not read Loki: {rec.error}"
    assert hits, (
        "Expected the forged record to appear in Loki (the collector accepts OTLP logs from the "
        "sandbox), but no record carrying the marker arrived within 20 s."
    )
    assert hits[0].get("_service") == "openshell-supervisor", (
        f"The forged record reached Loki, but as service {hits[0].get('_service')!r}."
    )


@then("reconciling Loki with OpenShell's own log flags it as never logged by OpenShell")
def step_forged_flagged(context: Context) -> None:
    hits, rec = _forged_in_loki(context, timeout=5.0)
    assert hits, (
        f"Expected the forged record among Loki's records that OpenShell never logged; "
        f"reconciliation found {len(rec.loki_only)} such records, none with the marker."
    )
    real = [e for e in rec.loki_only if e not in hits]
    assert not real, (
        f"Reconciliation also flagged {len(real)} other Loki record(s) with no gateway "
        f"counterpart: {ocsf.describe(real[0])}"
    )
