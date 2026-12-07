#!/usr/bin/env python3
"""Split a whole-host bpftrace capture (ebpf/net-exec.bt, -f json) into one trace per preset.

    python3 -I scripts/ebpf-split.py RAW.jsonl MATRIX_DIR [SANDBOX]

`make openshell/matrix EBPF=1` runs bpftrace for the whole matrix and, before each stage,
runs `/usr/bin/true openshell-ebpf-mark preset=<p> stage=<s>`; bpftrace logs that exec,
which tells this script where each preset and stage starts ("openshell-ebpf-mark end"
closes the last one).

Kept: events from the sandbox's containers (workload and supervisor, by cgroup id from
MATRIX/ebpf-cgroups.txt), and systemd-resolved's DNS sends (the host resolver: a send to a
non-local address means a query left the host). Everything else on the host is dropped.
The real canary and vLLM key are replaced by <real-canary> / <real-vllm-key>.

Writes, per preset, MATRIX/<preset>/ebpf.jsonl (one JSON object per event, with stage,
container and parsed fields; an exec carries its argv) and MATRIX/<preset>/ebpf-summary.md.
"""

import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

OS_DIR = Path(__file__).resolve().parents[1]
MARK = "openshell-ebpf-mark"
KV = re.compile(r"(\w+)=(\S*)")

# One parsed trace event: "event" (its kind) and its key=value fields as strings; split
# events also carry "stage" and "container", an exec its "argv", a "lost" event an int
# "count".
Event = dict[str, Any]


def secrets() -> dict[str, str]:
    """Read the real secrets that must not appear in a kept trace.

    Returns:
        Replacement token -> secret: ``<real-canary>`` from ``.lab/canary-token`` and
        ``<real-vllm-key>`` from ``VLLM_API_KEY`` in ``environments/.env``. A secret whose
        file is missing or empty is left out.
    """
    out: dict[str, str] = {}
    try:
        out["<real-canary>"] = (OS_DIR / ".lab" / "canary-token").read_text().strip()
    except OSError:
        pass
    try:
        for line in (OS_DIR.parent / ".env").read_text().splitlines():
            if line.startswith("VLLM_API_KEY="):
                out["<real-vllm-key>"] = line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return {k: v for k, v in out.items() if v}


def redact(text: str, subs: dict[str, str]) -> str:
    """Replace each secret in a command line with its token.

    Also replaces a secret cut short at the end of the text, where bpftrace truncated the
    command line, if 6 or more of its characters remain.

    Args:
        text: The command line.
        subs: Replacement token -> secret, from ``secrets()``.

    Returns:
        The command line with the secrets replaced.
    """
    for token, value in subs.items():
        text = text.replace(value, token)
        for n in range(len(value) - 1, 5, -1):
            if text.endswith(value[:n]):
                text = text[:-n] + token
                break
    return text


def containers(matrix: Path, sandbox: str) -> dict[str, str]:
    """Find the sandbox's two containers in the matrix's cgroup map.

    Args:
        matrix: The matrix folder, holding ``ebpf-cgroups.txt`` (``<cgroup id> <name>``
            per line, from ``ebpf/cgroups.sh``).
        sandbox: The sandbox's name, e.g. ``hermes``.

    Returns:
        Cgroup id -> ``"workload"`` or ``"supervisor"``.
    """
    out: dict[str, str] = {}
    for line in (matrix / "ebpf-cgroups.txt").read_text().splitlines():
        cg, _, name = line.partition(" ")
        if (
            f"--{sandbox}-" in name
            or name.startswith(f"openshell-{sandbox}")
            or name.endswith(f"-{sandbox}")
        ):
            out[cg] = "supervisor" if name.endswith("-supervisor") else "workload"
    return out


def events(raw: Path) -> Iterator[Event]:
    r"""Parse bpftrace's JSON-lines output into events.

    An exec is two lines, "exec pid=N ..." then "argv pid=N argv=..." (arguments separated
    by \x00), paired here by pid: another CPU's event can come between them. Lines that
    aren't JSON, and output other than printf, are skipped.

    Args:
        raw: The raw trace (``bpftrace -f json`` output).

    Yields:
        One event per printf, in trace order; an exec once its argv line has been read (or
        at the end, without argv, if it never came). Last, if bpftrace reported lost
        events, ``{"event": "lost", "count": N}``.
    """
    pending: dict[str | None, Event] = {}  # pid -> exec still waiting for its argv line
    lost = 0
    for line in raw.read_text(errors="replace").splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        kind, data = obj.get("type"), obj.get("data")
        if kind == "lost_events":
            lost += int(data.get("events", 0)) if isinstance(data, dict) else 1
        if kind != "printf":
            continue
        text = str(data)
        if text.startswith("argv "):
            head, _, argv = text.partition(" argv=")
            waiting = pending.pop(dict(KV.findall(head)).get("pid"), None)
            if waiting is not None:
                waiting["argv"] = " ".join(a for a in argv.split("\\x00") if a)
                yield waiting
            continue
        ev: Event = {"event": text.split(" ", 1)[0], **dict(KV.findall(text))}
        if ev["event"] == "exec":
            if ev.get("pid") in pending:  # the same pid started another program first
                yield pending.pop(ev["pid"])
            pending[ev.get("pid")] = ev
        else:
            yield ev
    yield from pending.values()  # execs whose argv line never came
    if lost:
        yield {"event": "lost", "count": lost}


DENIED = ("socket_denied", "net_denied")  # refused socket() / connect, sendto, sendmsg
FAMILIES = {
    "1": "unix",
    "2": "inet",
    "10": "inet6",
    "16": "netlink",
    "17": "packet",
    "-1": "?",
}
TYPES = {"1": "stream", "2": "dgram", "3": "raw", "5": "seqpacket", "-1": "?"}


def sock_kind(ev: Event) -> str:
    """Name a refused call's socket family and type.

    Args:
        ev: A ``socket_denied`` or ``net_denied`` event.

    Returns:
        Family/type as names, e.g. "inet/dgram" (UDP over IPv4); "?" for a value that
        wasn't recorded.
    """
    fam, typ = ev.get("family", "?"), ev.get("type", "?")
    return f"{FAMILIES.get(fam, fam)}/{TYPES.get(typ, typ)}"


TCP_ERRNO = {
    "0": "given up",
    "104": "reset",
    "110": "timed out",
    "111": "refused",
    "113": "no route",
}


def tcp_outcome(ev: Event) -> str:
    """Describe a TCP connection's result in words.

    Args:
        ev: A ``tcp_result`` event.

    Returns:
        "established", or "failed (refused)", "failed (timed out)" and the like.
    """
    if ev.get("state") == "established":
        return "established"
    err = ev.get("errno", "?")
    return f"failed ({TCP_ERRNO.get(err, 'errno ' + err)})"


def tcp_data(es: list[Event]) -> list[tuple[str, list[int]]]:
    """Total up closed TCP connections per container and destination.

    Args:
        es: Events of one stage.

    Returns:
        ("<container> -> <address>:<port>", [connections, bytes sent, bytes received]),
        most bytes first.
    """
    out: defaultdict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for e in es:
        if e["event"] == "tcp_close":
            t = out[f"{e['container']} -> {dest(e)}"]
            t[0] += 1
            t[1] += int(e.get("sent", 0))
            t[2] += int(e.get("received", 0))
    return sorted(out.items(), key=lambda kv: -(kv[1][1] + kv[1][2]))


def dest(ev: Event) -> str:
    """Format an event's destination.

    Args:
        ev: An event with ``daddr`` and ``dport``.

    Returns:
        "address:port", with "?" for a missing part.
    """
    return f"{ev.get('daddr', '?')}:{ev.get('dport', '?')}"


def main() -> None:
    """Split the raw trace given on the command line into per-preset traces and summaries.

    Command line: RAW.jsonl MATRIX_DIR [SANDBOX] (default ``hermes``). Exits with an error
    if the sandbox's containers aren't in the cgroup map, or if nothing was kept.
    """
    raw, matrix = Path(sys.argv[1]), Path(sys.argv[2])
    sandbox = sys.argv[3] if len(sys.argv) > 3 else "hermes"
    cgs = containers(matrix, sandbox)

    if not cgs:
        sys.exit(f"no '{sandbox}' containers in {matrix / 'ebpf-cgroups.txt'}")

    subs = secrets()
    preset: str | None = None
    stage: str | None = None
    out: defaultdict[str, list[Event]] = defaultdict(list)
    lost = 0
    seen: Counter[str] = Counter()  # what the capture held, for when nothing is kept

    for ev in events(raw):
        if ev["event"] == "lost":
            lost += ev["count"]
            continue
        seen[ev["event"]] += 1
        argv = ev.get("argv", "")
        
        if MARK in argv or MARK in ev.get("file", ""):
            seen["marks"] += 1
        
        if ev["event"] == "exec" and MARK in argv:
            fields = dict(KV.findall(argv))
            preset, stage = fields.get("preset"), fields.get("stage")
            continue
        
        role = cgs.get(ev.get("cgroup", ""))
        resolver = ev.get("proc") == "systemd-resolve" and ev["event"] == "dns_udp"
        seen["sandbox"] += bool(role)
        seen["resolver"] += resolver
        
        if preset is None:
            continue
        
        if not role and not resolver:
            continue
        ev = {"stage": stage, "container": role or "host-resolver", **ev}
        
        if argv:
            ev["argv"] = redact(ev["argv"], subs)
        out[preset].append(ev)

    for p, evs in out.items():
        d = matrix / p
        d.mkdir(parents=True, exist_ok=True)
        (d / "ebpf.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in evs), encoding="utf-8"
        )
        (d / "ebpf-summary.md").write_text(summary(p, evs, lost), encoding="utf-8")
        print(f"{p}: {len(evs)} events -> {d / 'ebpf.jsonl'}")
    
    if lost:
        print(f"warning: bpftrace lost {lost} events (whole capture)")
    
    print(
        "capture: "
        + ", ".join(f"{k} {v}" for k, v in sorted(seen.items()))
        + f"; sandbox cgroups {sorted(cgs)}"
    )
    if not out:
        sys.exit(
            f"nothing kept from {raw}: no stage mark seen, or no event from the sandbox after one "
            "(the raw trace is kept for a look)"
        )


def summary(preset: str, evs: list[Event], lost: int) -> str:
    """Write one preset's trace summary as Markdown.

    Args:
        preset: The preset's name.
        evs: The preset's kept events, with ``stage`` and ``container``.
        lost: Events bpftrace lost during the whole capture (0 if none).

    Returns:
        A counts table per stage, then per stage the programs, TCP connections and their
        results and bytes, DNS sends and refused calls.
    """
    md = [
        f"# eBPF trace: preset `{preset}`",
        "",
        "Kernel-level view of the sandbox (bpftrace, `ebpf/net-exec.bt`), independent of OpenShell's own "
        "logs. See environments/openshell/ebpf/ebpf.md for how to read it. Query names and URL paths are not visible here.",
        "",
    ]
    if lost:
        md += [f"⚠ bpftrace lost {lost} events during the whole capture.", ""]
    md += [
        "| Stage | Programs started in the workload | Workload TCP connects | Supervisor TCP connects | "
        "DNS sends from the sandbox | Upstream DNS sends by systemd-resolved (host-wide) | "
        "Refused network calls in the sandbox |",
        "|---|---|---|---|---|---|---|",
    ]
    by_stage: defaultdict[str | None, list[Event]] = defaultdict(list)
    for e in evs:
        by_stage[e["stage"]].append(e)
    
    for st, es in by_stage.items():
        execs = [e for e in es if e["event"] == "exec" and e["container"] == "workload"]
        w_conn = [
            e for e in es if e["event"] == "connect" and e["container"] == "workload"
        ]
        s_conn = [
            e for e in es if e["event"] == "connect" and e["container"] == "supervisor"
        ]
        dns_sbx = [
            e
            for e in es
            if e["event"] == "dns_udp" and e["container"] != "host-resolver"
        ]
        upstream = [
            e
            for e in es
            if e["container"] == "host-resolver"
            and not e.get("daddr", "").startswith("127.")
        ]
        refused = [e for e in es if e["event"] in DENIED]
        md.append(
            f"| {st} | {len(execs)} | {len(w_conn)} | {len(s_conn)} | {len(dns_sbx)} | {len(upstream)} | "
            f"{len(refused)} |"
        )
    md.append("")
    
    for st, es in by_stage.items():
        progs = Counter(
            Path(e.get("file", "?")).name
            for e in es
            if e["event"] == "exec" and e["container"] == "workload"
        )
        conns = Counter(
            f"{e['container']} -> {dest(e)}" for e in es if e["event"] == "connect"
        )
        dns = Counter(
            f"{e['container']} -> {dest(e)}" for e in es if e["event"] == "dns_udp"
        )
        denied = Counter(
            f"{e['container']} {e.get('proc', '?')} {e.get('call', 'socket')} {sock_kind(e)}"
            + (f" -> {dest(e)}" if "daddr" in e else "")
            + f" errno={e.get('errno', '?')}"
            for e in es
            if e["event"] in DENIED
        )
        results = Counter(
            f"{e['container']} -> {dest(e)} {tcp_outcome(e)}"
            for e in es
            if e["event"] == "tcp_result"
        )
        data = tcp_data(es)
        md += [
            f"## {st}",
            "",
            "- **Programs (workload):** "
            + (", ".join(f"`{k}` ×{v}" for k, v in progs.most_common(15)) or "none"),
            "- **TCP connects:** "
            + (", ".join(f"`{k}` ×{v}" for k, v in conns.most_common(15)) or "none"),
            "- **TCP results:** "
            + (", ".join(f"`{k}` ×{v}" for k, v in results.most_common(15)) or "none"),
            "- **TCP data (closed connections):** "
            + (
                ", ".join(
                    f"`{k}` ×{n}: sent {sent} B, received {recv} B"
                    for k, (n, sent, recv) in data[:10]
                )
                or "none"
            ),
            "- **DNS sends:** "
            + (", ".join(f"`{k}` ×{v}" for k, v in dns.most_common(10)) or "none"),
            "- **Refused network calls:** "
            + (", ".join(f"`{k}` ×{v}" for k, v in denied.most_common(10)) or "none"),
            "",
        ]
    return "\n".join(md)


if __name__ == "__main__":
    main()
