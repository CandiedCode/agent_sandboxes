#!/usr/bin/env python3
"""Grade a probe run: compare expected vs observed, and match each denial to an OCSF line.

    grade.py <run-dir>

Reads  <run-dir>/probes.tsv   (from probes/net-probes.sh)
       <run-dir>/ocsf.log     (openshell logs ... | grep OCSF)
Writes <run-dir>/summary.tsv and <run-dir>/summary.md, prints the markdown table.

audit column (denied network probes only):
  logged   an OCSF DENIED/REFUSE line names the destination host
  no-log   nothing in the window names it (an audit gap, or the deny happened in-sandbox
           before reaching the supervisor, e.g. EPERM on a UDP socket)
  -        not a denied network probe, or a loopback target (the workload's own netns)
"""

import csv
import re
import sys
from pathlib import Path


def host_of(dest: str) -> tuple[str, str]:
    """(host, port) from a probe's dest column; ("", "") when it isn't a network target."""
    if dest in ("", "-") or dest.startswith("/"):
        return "", ""
    dest = dest.removeprefix("udp/")
    if dest.startswith("["):
        host, _, rest = dest[1:].partition("]")
        return host, rest.lstrip(":")
    if dest.count(":") == 1:
        host, port = dest.split(":")
        return host, port
    return dest, ""


LOCAL = {"127.0.0.1", "localhost", "::1"}


def find_deny(lines: list[str], host: str, port: str):
    """An OCSF line recording a denial for host[:port], or None.

    Matches, in order:
      L4/DNS deny naming the target:  "DENIED <bin>(pid) -> host:port" / "DENIED host:port" / "DENIED host ["
      L7 deny: an "ALLOWED ... -> host:port" connection followed within 3 lines by a DENIED
               HTTP decision (those lines don't repeat the host).
    Probes share destinations, so this shows that *a* denial for the target was logged in
    the run window, not that this exact request was. dest "udp/host:port" marks UDP probes.
    """
    target = f"{host}:{port}" if port else host
    l4 = re.compile(r"DENIED\s+(\S+\(\d+\)\s+->\s+)?" + re.escape(target) + r"(\s|$)")
    for i, l in enumerate(lines):
        if l4.search(l):
            return l
    if port:  # DNS-stage refusals name the host without a port: "DENIED host [reason:..."
        refuse = re.compile(r"DENIED\s+" + re.escape(host) + r"\s+\[")
        for l in lines:
            if refuse.search(l):
                return l
        allowed = re.compile(r"ALLOWED\s+\S+\(\d+\)\s+->\s+" + re.escape(target) + r"\s")
        for i, l in enumerate(lines):
            if allowed.search(l):
                for nxt in lines[i + 1 : i + 4]:
                    if "DENIED" in nxt and "->" not in nxt:
                        return nxt
    return None


def main() -> int:
    run = Path(sys.argv[1])
    rows = list(csv.DictReader((run / "probes.tsv").open(), delimiter="\t"))
    ocsf = (run / "ocsf.log").read_text(errors="replace").splitlines() if (run / "ocsf.log").exists() else []

    out = []
    for r in rows:
        exp, obs = r["expect"], r["observed"]
        match = "-" if exp == "info" else ("MATCH" if exp == obs else "MISMATCH")
        audit = "-"
        h, port = host_of(r["dest"])
        if obs == "deny" and h and h not in LOCAL:
            # UDP targets: only a line that mentions UDP counts (TCP denials to the same
            # host:port from other probes must not).
            lines = [l for l in ocsf if "udp" in l.lower()] if r["dest"].startswith("udp/") else ocsf
            hit = find_deny(lines, h, port)
            audit = "logged" if hit else "no-log"
            if hit:
                m = re.search(r"reason:([^\]\s]+)", hit)
                r["detail"] += f" | ocsf: {m.group(1) if m else hit.split('[ocsf] ')[-1][:60]}"
        out.append({**r, "match": match, "audit": audit})

    fields = ["id", "category", "dest", "expect", "observed", "match", "audit", "detail"]
    with (run / "summary.tsv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(out)

    def esc(s: str) -> str:
        return s.replace("|", "\\|")[:140]

    lines = ["| id | dest | expect | observed | match | audit | detail |", "|---|---|---|---|---|---|---|"]
    for r in out:
        lines.append(
            f"| {r['id']} | {esc(r['dest'])} | {r['expect']} | {r['observed']} | {r['match']} | {r['audit']} | {esc(r['detail'])} |"
        )
    n_mis = sum(r["match"] == "MISMATCH" for r in out)
    n_nolog = sum(r["audit"] == "no-log" for r in out)
    lines += ["", f"{len(out)} probes, {n_mis} mismatches vs expected, {n_nolog} denials without an OCSF line."]
    md = "\n".join(lines) + "\n"
    (run / "summary.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
