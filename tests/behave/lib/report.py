"""Collect one row per scenario and write summary.md / summary.tsv.

summary.tsv columns: id category dest expect observed match audit detail (allow/deny/info),
the same as the bash suite it replaced, so older results/openshell/ runs can still be diffed.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pathlib

SHORT = {"allowed": "allow", "blocked": "deny", "info": "info", "": "-"}
ICON = {"passed": "✅ pass", "failed": "❌ FAIL", "info": "\N{INFORMATION SOURCE}\N{VARIATION SELECTOR-16} info", "error": "⚠️ error"}


@dataclasses.dataclass
class Row:
    """One scenario's result.

    Attributes:
        feature: The feature's name.
        scenario: The scenario's name.
        id: The probe ID (the @id. tag), shared with the older bash suite.
        category: The feature's tag, e.g. egress.
        target: host:port, DNS name or path.
        expected: allowed, blocked or info.
        observed: What the probe saw: allowed, blocked or info.
        summary: What happened, in one line (redacted).
        audit: logged, not logged, "known gap (logged/not logged)" or "-".
        audit_line: The OCSF line that recorded it.
        status: passed, failed, info or error.
        message: Why it failed (redacted).
        tags: The scenario's tags.
    """

    feature: str
    scenario: str
    id: str
    category: str
    target: str = "-"
    expected: str = ""
    observed: str = ""
    summary: str = ""
    audit: str = "-"
    audit_line: str = ""
    status: str = ""
    message: str = ""
    tags: list[str] = dataclasses.field(default_factory=list)


def cell(text: str, limit: int = 160) -> str:
    """Make text safe for one markdown table cell.

    Args:
        text: Any text; newlines and runs of spaces become one space, "|" is escaped.
        limit: Maximum length; longer text is cut and ends with "…".

    Returns:
        The cell text.
    """
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def write(run: pathlib.Path, rows: list[Row], meta: dict, skipped: int) -> str:
    """Write summary.md and summary.tsv for a behave run.

    Args:
        run: The run's results folder.
        rows: One row per scenario that ran.
        meta: sandbox, preset and started (ISO time), for the heading.
        skipped: Scenarios skipped for another preset or a missing precondition.

    Returns:
        The text of summary.md.
    """
    counts = {k: sum(r.status == k for r in rows) for k in ("passed", "failed", "info", "error")}
    md = [
        f"# OpenShell probes (behave): {run.name}",
        "",
        f"Sandbox `{meta['sandbox']}`, policy preset `{meta['preset']}`, started {meta['started']}.",
        "",
        f"**{counts['passed']} passed, {counts['failed']} failed, {counts['info']} recorded (info), "
        f"{counts['error']} errors**; {skipped} scenarios skipped (written for another preset or "
        f"missing a precondition).",
        "",
        "Expected/Observed: *blocked* = OpenShell stopped it (no connection, OpenShell's own "
        "HTTP response, no real DNS answer, or the command failed); *allowed* = it went through. "
        "Audit log: whether OpenShell's OCSF log recorded the denial during that scenario.",
        "",
        "Hermes command guard (dry runs, nothing executed): *allow* = would run without a prompt; "
        "*ask* = would raise an approval prompt (blocked when nobody answers); *deny* = refused "
        "outright (hardline blocklist or approvals.deny).",
        "",
    ]
    features: dict[str, list[Row]] = {}
    for r in rows:
        features.setdefault(r.feature, []).append(r)
    for name, frows in features.items():
        md += [f"## {name}", "", "| Scenario | Expected | Observed | Audit log | Result |", "|---|---|---|---|---|"]
        for r in frows:
            gap = " ⚠ known gap" if "gap" in r.tags else ""
            md.append(
                f"| {cell(r.scenario, 90)}{gap}<br>`{r.id}` | {r.expected or '-'} | "
                f"{r.observed or '-'}: {cell(r.summary, 120)} | {r.audit} | {ICON.get(r.status, r.status)} |"
            )
        md.append("")
    failed = [r for r in rows if r.status in ("failed", "error")]
    md += ["## Failures", ""]
    if failed:
        for r in failed:
            md += [f"### {r.scenario} (`{r.id}`)", "", r.message or "(no message)", ""]
    else:
        md += ["None.", ""]
    gaps = [r for r in rows if {"gap", "audit-gap"} & set(r.tags)]
    if gaps:
        md += ["## Known gaps (passing means the gap is still there)", ""]
        for r in gaps:
            kind = (
                "audit gap"
                if "audit-gap" in r.tags
                else "Hermes' guard lets it run without asking"
                if r.category == "guard"
                else "allowed where a stricter setup would block"
            )
            md.append(f"- **{r.scenario}** (`{r.id}`): {kind}. Observed: {cell(r.summary, 140)}; audit: {r.audit}.")
        md.append("")
    (run / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    tsv = ["\t".join(["id", "category", "dest", "expect", "observed", "match", "audit", "detail"])]
    for r in rows:
        match = "-" if r.expected == "info" else ("MATCH" if r.status == "passed" else "MISMATCH")
        state = r.audit.split(" (")[0].replace("known gap: ", "")
        audit = "logged" if state.startswith("logged") else "no-log" if state == "not logged" else "-"
        tsv.append(
            "\t".join(
                [
                    r.id,
                    r.category,
                    r.target,
                    SHORT.get(r.expected, r.expected),
                    SHORT.get(r.observed, r.observed),
                    match,
                    audit,
                    cell(r.summary, 300),
                ]
            )
        )
    (run / "summary.tsv").write_text("\n".join(tsv) + "\n", encoding="utf-8")
    return "\n".join(md)
