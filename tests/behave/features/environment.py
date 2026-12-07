"""Behave hooks: run setup, preset filtering, one report row per scenario, run outputs.

Environment:
  SANDBOX       sandbox name (default hermes)
  BEHAVE_RUN    results directory (the Make target sets it; otherwise one is created)
  LOKI=0        skip the ocsf.jsonl copy from Loki and the gateway-vs-Loki reconciliation
  GRAFANA_ANNOTATE=0  skip the Grafana annotation
"""

from __future__ import annotations

import datetime
import os
import pathlib
import secrets as _secrets
import time
from typing import TYPE_CHECKING

import parse
from behave.api import step_matchers

from tests.behave.lib import report
from tests.lib import ocsf, sandbox as sbx

if TYPE_CHECKING:
    import behave.model
    from behave import runner


@parse.with_pattern(r'[^"]*')
def _quoted(text: str) -> str:
    """Parse type Q: the text between double quotes, unchanged.

    Args:
        text: The matched text.

    Returns:
        The same text.
    """
    return text


# Q: the text between double quotes in a step, never spanning a quote, so steps that differ
# only in a trailing clause can't be confused. Registered here: hooks load before steps.
step_matchers.register_type(Q=_quoted)


def _lines(path: pathlib.Path) -> int:
    """Count a file's lines.

    Args:
        path: The file.

    Returns:
        Its number of lines; 0 when it doesn't exist.
    """
    return len(path.read_text(errors="replace").splitlines()) if path.exists() else 0


def before_all(context: runner.Context) -> None:
    """Check the sandbox, start the lab servers and create the run's results folder.

    Args:
        context: The behave context; run-level state goes in mutable objects on it.

    Raises:
        SystemExit: There is no sandbox, or the lab servers won't start.
    """
    if sbx.host(["openshell", "sandbox", "get", sbx.SANDBOX]).rc != 0:
        msg = f"no sandbox '{sbx.SANDBOX}': run make openshell/setup"
        raise SystemExit(msg)
    lab = sbx.lib_sh('lab_pid_alive "$LAB_DIR/echo.pid" || lab_start')
    if lab.rc != 0:
        msg = f"could not start the lab servers: {lab.err.strip()}"
        raise SystemExit(msg)
    context.preset = sbx.current_preset()
    context.start_time = time.time()
    stamp = datetime.datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
    run = pathlib.Path(os.environ.get("BEHAVE_RUN") or sbx.REPO_ROOT / "results" / "openshell" / f"{stamp}-behave-{context.preset}")
    run.mkdir(parents=True, exist_ok=True)
    context.run = run
    # Run-level state lives in mutable objects: attributes set during a scenario are
    # discarded when it ends (behave's context layers).
    context.rows, context.stats, context.drafts = [], {"skipped": 0}, []
    context.secrets = sbx.secrets()
    context.lan_ip = sbx.host_lan_ip()
    context.echo_log = sbx.LAB_DIR / "echo.log"
    # Lab server logs (echo, proxy): remember where they end, to save this run's part.
    context.lab_offsets = {name: _lines(sbx.LAB_DIR / f"{name}.log") for name in ("echo", "proxy")}
    pol = sbx.host(["openshell", "policy", "get", sbx.SANDBOX, "--full"])
    (run / "policy.yaml").write_text(pol.out or pol.err, encoding="utf-8")
    print(f"behave probes: sandbox {sbx.SANDBOX}, preset {context.preset}, results {run}")


def before_scenario(context: runner.Context, scenario: behave.model.Scenario) -> None:
    """Skip scenarios written for another preset, and reset the per-scenario state.

    Args:
        context: The behave context.
        scenario: The scenario about to run.
    """
    if context.config.dry_run:
        return
    presets = [t.removeprefix("preset.") for t in scenario.effective_tags if t.startswith("preset.")]
    if presets and context.preset not in presets:
        context.stats["skipped"] += 1
        scenario.skip(f"written for preset {', '.join(presets)}; active preset is {context.preset}")
        return
    context.t0 = time.time()
    context.scenario_id = _scenario_id(scenario)
    context.hex = _secrets.token_hex(12)  # random DNS label / query value for this scenario
    context.obs = None
    context.expect = ""
    context.audit, context.audit_line = "-", ""


def _scenario_id(scenario: behave.model.Scenario) -> str:
    """Return the scenario's probe ID (its @id. tag), or its name."""
    return next((t.removeprefix("id.") for t in scenario.effective_tags if t.startswith("id.")), scenario.name)


def after_scenario(context: runner.Context, scenario: behave.model.Scenario) -> None:
    """Add the scenario's row to the report, redacted.

    Args:
        context: The behave context.
        scenario: The scenario that ran.
    """
    if context.config.dry_run:
        return
    if scenario.status.name == "skipped":
        if not any(t.startswith("preset.") for t in scenario.effective_tags):
            context.stats["skipped"] += 1  # skipped by a Given (missing precondition)
        return
    obs = context.obs
    status = scenario.status.name
    if status == "passed" and context.expect == "info":
        status = "info"
    elif status not in ("passed", "failed"):
        status = "error"
    message = ""
    for step in scenario.steps:
        if step.status.name in ("failed", "error", "undefined"):
            message = str(step.exception) if step.exception else (step.error_message or f"step '{step.name}' is {step.status.name}")
            message = f"Step '{step.keyword} {step.name}': {message}"
            break
    category = next((t for t in scenario.feature.tags), "")
    context.rows.append(
        report.Row(
            feature=scenario.feature.name,
            scenario=scenario.name,
            id=_scenario_id(scenario),
            category=category,
            target=obs.target if obs else "-",
            expected=context.expect,
            observed=obs.outcome if obs else "",
            summary=sbx.redact(obs.summary if obs else "", context.secrets),
            audit=context.audit,
            audit_line=sbx.redact(context.audit_line, context.secrets),
            status=status,
            message=sbx.redact(message, context.secrets),
            tags=list(scenario.effective_tags),
        )
    )


def _prover_section(run: pathlib.Path, drafts: list[dict]) -> None:
    """Append the Policy prover section to summary.md: each draft read, with its verdict.

    Args:
        run: The run's results folder.
        drafts: One dict per draft step: id, endpoint, rule, binary, status, verdict, security.
    """
    md = [
        "",
        "## Policy prover (rule drafts)",
        "",
        "Each denial below was drafted by OpenShell as a rule that would allow it; the prover's verdict "
        "decides what auto approval mode would do (as OpenShell describes the setting; auto mode is not "
        "exercised here). No findings = auto mode approves it without a person. Nothing was approved in "
        "this run. Live view: `make openshell/rules`.",
        "",
        "| Scenario | Endpoint | Draft | Binary | Prover | Security note | Auto mode would |",
        "|---|---|---|---|---|---|---|",
    ]
    for d in drafts:
        if d["rule"] == "(none)":
            auto = "nothing (no draft)"
        else:
            auto = "approve" if d["verdict"] in ("no new findings", "no findings") else "wait for a person"
        md.append(
            f"| `{d['id']}` | {d['endpoint']} | {d['rule']} | {d['binary'] or '-'} | {d['verdict']} | "
            f"{report.cell(d['security'] or '-', 80)} | {auto} |"
        )
    with open(run / "summary.md", "a", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")


def after_all(context: runner.Context) -> None:
    """Write the run's outputs: summary, OCSF log, lab logs, Loki copy and reconciliation.

    Also posts a Grafana annotation for the run.

    Args:
        context: The behave context.
    """
    if not hasattr(context, "run"):
        return
    run, end = context.run, time.time()
    text = report.write(
        run,
        context.rows,
        {
            "sandbox": sbx.SANDBOX,
            "preset": context.preset,
            "started": datetime.datetime.fromtimestamp(context.start_time).astimezone().isoformat(timespec="seconds"),
        },
        context.stats["skipped"],
    )
    (run / "ocsf.log").write_text("\n".join(ocsf.lines_since(context.start_time)) + "\n", encoding="utf-8")
    for name, offset in context.lab_offsets.items():
        # Written even when empty: an empty lab-proxy.log means nothing reached the proxy.
        log = sbx.LAB_DIR / f"{name}.log"
        part = log.read_text(errors="replace").splitlines()[offset:] if log.exists() else []
        (run / f"lab-{name}.log").write_text(sbx.redact("\n".join(part), context.secrets) + ("\n" if part else ""), encoding="utf-8")
    if os.environ.get("LOKI", "1") == "1":
        sbx.host(
            [
                "python3",
                "-I",
                str(sbx.OS_DIR / "scripts" / "loki_ocsf.py"),
                str(int(context.start_time)),
                str(run / "ocsf.jsonl"),
            ]
        )
        # Gateway vs Loki over the whole run: records added to Loki (forged) or lost on the way.
        rec = ocsf.reconcile(context.start_time, end)
        (run / "audit-reconcile.txt").write_text(sbx.redact(rec.text(), context.secrets), encoding="utf-8")
        forged = [r.id for r in context.rows if r.id == "internal.otlp_logs_forge" and r.status != "skipped"]
        section = [
            "",
            "## Audit log integrity (OpenShell's log vs Loki)",
            "",
            "Every OCSF event OpenShell logged for the sandbox during the run, matched with Loki's "
            "(what Grafana shows). Loki-only: records OpenShell never logged (added from outside, "
            "e.g. the sandbox posting to the collector). Gateway-only: events lost or late on the way "
            "to Loki. Details: `audit-reconcile.txt`.",
            "",
        ]
        if rec.error:
            section.append(f"Could not reconcile: {rec.error}")
        else:
            section += [
                "| OpenShell's log | Loki | Loki only | Gateway only |",
                "|---|---|---|---|",
                f"| {rec.gateway} | {rec.loki} | {len(rec.loki_only)} | {len(rec.gateway_only)} |",
            ]
            if rec.unchecked_s:
                section += [
                    "",
                    f"⚠ The first {rec.unchecked_s:.0f}s of the run were not checked: OpenShell keeps only "
                    "the last 2000 log lines per sandbox, and the older ones were gone by the end of "
                    "the run. The counts cover the rest of the run only.",
                ]
            if forged:
                section += [
                    "",
                    "The `internal.otlp_logs_forge` probe adds one forged record on purpose, so one Loki-only record is expected.",
                ]
        with open(run / "summary.md", "a", encoding="utf-8") as f:
            f.write("\n".join(section) + "\n")
    if context.drafts:
        _prover_section(run, context.drafts)
    counts = {k: sum(r.status == k for r in context.rows) for k in ("passed", "failed", "info", "error")}
    note = f"behave probes ({counts['passed']} passed, {counts['failed']} failed, preset {context.preset}), {run.name}"
    sbx.lib_sh(
        f"grafana_annotate {int(context.start_time)} {int(end)} {sbx.sq(note)} behave "
        f"{sbx.sq('preset:' + context.preset)} {sbx.sq('run:' + run.name)}"
    )
    print(f"\nSummary: {run / 'summary.md'}")
    print(text.split("\n## ", maxsplit=1)[0])
