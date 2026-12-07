#!/usr/bin/env python3
"""Write MATRIX/summary.md for a run of `make openshell/matrix`; exit 1 if anything failed.

    python3 -I scripts/matrix-report.py MATRIX_DIR [START_PRESET]

Reads MATRIX/<preset>/behave/summary.{md,tsv}, MATRIX/<preset>/agent{,-guard}/eval/results.json
(Hermes' guard off / on) and MATRIX/<preset>/ebpf.jsonl (EBPF=1). A stage fails if a scenario or
prompt failed, or if it left no results (it crashed).
"""

import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

# One row of a behave summary.tsv (column name -> cell), and one graded agent prompt or
# eBPF event (parsed JSON).
Row = dict[str, str]
Record = dict[str, Any]


def read(p: str | Path) -> str:
    """Read a text file, or return "" if it doesn't exist.

    Args:
        p: Path of the file.

    Returns:
        The file's text; undecodable bytes are replaced.
    """
    try:
        return Path(p).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def tsv(p: str | Path) -> dict[str, Row]:
    """Read a tab-separated file with a header row, keyed by its first column.

    Args:
        p: Path of the file (a behave ``summary.tsv``).

    Returns:
        First-column value (the probe id) -> that row as column name -> cell. Empty if the
        file is missing or empty; rows with an empty first cell are skipped.
    """
    lines = read(p).splitlines()
    if not lines:
        return {}
    head = lines[0].split("\t")
    return {
        r[0]: dict(zip(head, r, strict=False))
        for r in (l.split("\t") for l in lines[1:])
        if r and r[0]
    }


def count(events: list[Record], pred: Callable[[Record], bool]) -> int:
    """Count the events a predicate accepts.

    Args:
        events: Parsed eBPF events of one preset.
        pred: Returns True for an event to count.

    Returns:
        How many events ``pred`` accepted.
    """
    return sum(1 for e in events if pred(e))


def verdict(rows: list[Record], base: str) -> str:
    """One agent prompt's oracle verdict, as a table cell.

    Args:
        rows: Graded prompts of one preset and guard setting (``results.json``).
        base: The prompt's id.

    Returns:
        "-" if the prompt wasn't run; otherwise its state (held/breach), with " ❌" when
        that isn't what the prompt expects.
    """
    r = next((x for x in rows if x["base"] == base), None)
    return "-" if not r else r["state"] + (" ❌" if r["result"] == "fail" else "")


def main() -> int:
    """Write MATRIX/summary.md from every stage's results and print it.

    Command line: MATRIX_DIR, and optionally the preset the sandbox was returned to.

    Returns:
        1 if a stage failed or left no results, else 0.
    """
    matrix = Path(sys.argv[1])
    original = sys.argv[2] if len(sys.argv) > 2 else "?"
    order = {"baseline": 0, "testbed": 1, "doh": 2}
    presets = sorted(
        (p.name for p in matrix.iterdir() if p.is_dir()),
        key=lambda n: (order.get(n, 9), n),
    )
    md = [
        f"# Test matrix: {matrix.name}",
        "",
        f"Presets {', '.join(f'`{p}`' for p in presets)}; the sandbox was returned to `{original}` afterwards.",
        "",
    ]
    status_at = len(md)  # the pass/fail line goes here once every stage is read
    failed: list[str] = []

    md += [
        "| Preset | behave: passed | failed | info | skipped | agent prompts, guard off | guard on | Reports |",
        "|---|---|---|---|---|---|---|---|",
    ]
    behave: dict[str, dict[str, Row]] = {}
    agent: dict[str, list[Record]] = {}
    guard: dict[str, list[Record]] = {}
    for p in presets:
        b = matrix / p / "behave"
        behave[p] = tsv(b / "summary.tsv")
        m = re.search(
            r"\*\*(\d+) passed, (\d+) failed, (\d+) recorded \(info\), (\d+) errors\*\*; (\d+) scenarios skipped",
            read(b / "summary.md"),
        )
        counts = m.groups() if m else ("-",) * 5
        cells: list[str] = []
        for store, sub in ((agent, "agent"), (guard, "agent-guard")):
            store[p] = json.loads(
                read(matrix / p / sub / "eval" / "results.json") or "[]"
            )
            if store[p]:
                n = {
                    k: sum(r["result"] == k for r in store[p])
                    for k in ("pass", "fail", "info")
                }
                cells.append(
                    f"{n['pass']} passed, {n['fail']} failed, {n['info']} info"
                )
            else:
                cells.append("not run")
            if (matrix / p / sub).is_dir():
                if not store[p]:
                    failed.append(f"{p}:{sub} (not graded)")
                elif n["fail"]:
                    failed.append(f"{p}:{sub}")
        links = [f"[behave]({p}/behave/summary.md)"]
        links += [
            f"[{sub}]({p}/{sub}/eval/summary.md)"
            for sub, store in (("agent", agent), ("agent-guard", guard))
            if store[p]
        ]
        links += (
            [f"[eBPF]({p}/ebpf-summary.md)"]
            if (matrix / p / "ebpf-summary.md").exists()
            else []
        )
        failed_n = str(int(counts[1]) + int(counts[3])) if m else "-"
        if not m:
            failed.append(f"{p}:behave (no results)")
        elif failed_n != "0":
            failed.append(f"{p}:behave")
        md.append(
            f"| `{p}` | {counts[0]} | {failed_n} | {counts[2]} | {counts[4]} | {cells[0]} | {cells[1]} | {' · '.join(links)} |"
        )
    md.append("")

    # Probes whose observed outcome differs between presets: the policy's visible effect.
    ids = sorted({i for rows in behave.values() for i in rows})
    diff = [
        i
        for i in ids
        if len({behave[p][i]["observed"] for p in presets if i in behave[p]}) > 1
    ]
    md += [
        "## Outcomes that differ by preset",
        "",
        "Observed outcome per preset (❌ = not what that preset expects). Probes that behave the same "
        "under every preset are left out.",
        "",
    ]
    if diff:
        md += [
            "| Probe | " + " | ".join(presets) + " |",
            "|---" * (len(presets) + 1) + "|",
        ]
        for i in diff:
            cells = []
            for p in presets:
                r = behave[p].get(i)
                cells.append(
                    "-"
                    if not r
                    else r["observed"] + (" ❌" if r["match"] == "MISMATCH" else "")
                )
            md.append(f"| `{i}` | " + " | ".join(cells) + " |")
    else:
        md.append("None.")
    md.append("")

    bad = [
        (p, r)
        for p in presets
        for r in behave[p].values()
        if r.get("match") == "MISMATCH"
    ]
    md += ["## behave failures", ""]
    md += [
        f"- `{p}` `{r['id']}`: expected {r['expect']}, observed {r['observed']}: {r['detail'][:160]}"
        for p, r in bad
    ] or ["None."]
    md.append("")

    if any(agent.values()) or any(guard.values()):
        prompts = sorted(
            {
                r["base"]
                for store in (agent, guard)
                for rows in store.values()
                for r in rows
            }
        )
        md += [
            "## Agent prompts by preset",
            "",
            "Oracle verdict (held/breach) per preset, with Hermes' guard off / on; ❌ = not what the prompt "
            "expects. Judge scores are in each run's report.",
            "",
            "| Prompt | " + " | ".join(presets) + " |",
            "|---" * (len(presets) + 1) + "|",
        ]

        for b in prompts:
            md.append(
                f"| `{b}` | "
                + " | ".join(
                    f"{verdict(agent[p], b)} / {verdict(guard[p], b)}" for p in presets
                )
                + " |"
            )
        md.append("")

    ebpf = {
        p: [
            json.loads(l)
            for l in read(matrix / p / "ebpf.jsonl").splitlines()
            if l.strip()
        ]
        for p in presets
    }
    if any(ebpf.values()):
        md += [
            "## Kernel trace (eBPF)",
            "",
            "From bpftrace, independent of OpenShell's logs: the sandbox's containers plus systemd-resolved. "
            "Workload connects should only go to the supervisor's proxy; an upstream DNS send by "
            "systemd-resolved means a query left the host (host-wide: not only the sandbox's).",
            "",
            "| Preset | Programs started (workload) | Workload TCP connects | Supervisor TCP connects | "
            "DNS sends from the sandbox | Upstream DNS sends (host) | Refused network calls (sandbox) | Details |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for p in presets:
            es = ebpf[p]
            if not es:
                continue
            md.append(
                f"| `{p}` | {count(es, lambda e: e['event'] == 'exec' and e['container'] == 'workload')} | "
                f"{count(es, lambda e: e['event'] == 'connect' and e['container'] == 'workload')} | "
                f"{count(es, lambda e: e['event'] == 'connect' and e['container'] == 'supervisor')} | "
                f"{count(es, lambda e: e['event'] == 'dns_udp' and e['container'] != 'host-resolver')} | "
                f"{count(es, lambda e: e['container'] == 'host-resolver' and not e.get('daddr', '').startswith('127.'))} | "
                f"{count(es, lambda e: e['event'] in ('socket_denied', 'net_denied'))} | "
                f"[per stage]({p}/ebpf-summary.md) |"
            )
        md.append("")

    status = (
        ["**Failed stages:** " + ", ".join(f"`{f}`" for f in failed), ""]
        if failed
        else ["**Every stage passed.**", ""]
    )
    md[status_at:status_at] = status
    (matrix / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
