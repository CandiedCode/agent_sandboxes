"""OpenShell's audit log (OCSF shorthand lines from `openshell logs --source sandbox`).

Each scenario looks only at lines time-stamped after it started, so a denial is matched to
the probe that caused it. Line shapes (OpenShell 0.1.11):
  [1796395845.355] ... NET:OPEN [MED] DENIED /usr/bin/curl(3166) -> 1.1.1.1:443 [reason:...]
  [1796395822.926] ... NET:REFUSE [MED] DENIED httpbin.org [reason:policy_dns_ineligible]
  [1796395848.399] ... NET:OPEN [MED] DENIED host.openshell.internal:9902 [policy:... engine:http-parser] ...
  [1796395847.228] ... HTTP:GET [HIGH] DENIED GET  [policy:... engine:request-authority] ...   (L7, no host)
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request

from tests.lib import sandbox as sbx

TS = re.compile(r"^\[(\d+\.\d+)\]")
LOOKBACK = 0.001  # seconds before a scenario's start that lines_since still accepts
MS = re.compile(r"^\[(\d+)\.(\d{3})\]")


# The gateway keeps only the last 2000 lines per sandbox, whatever -n asks for. When --since
# reaches past them it says so on stderr ("log buffer contains only the last N lines").
TRUNCATED = "log buffer contains only"


def _openshell_logs(start: float) -> str:
    """Fetch the sandbox's log from the gateway, from a few seconds before a time.

    Args:
        start: Epoch seconds.

    Returns:
        The `openshell logs --source sandbox` output; empty if the command failed.
    """
    return _fetch_logs(start)[0]


def _fetch_logs(start: float) -> tuple[str, bool]:
    """Fetch the sandbox's log from the gateway, and whether its buffer cut the start off.

    Args:
        start: Epoch seconds.

    Returns:
        The `openshell logs --source sandbox` output (empty if the command failed), and True
        when the gateway warned that its buffer doesn't reach back to the time asked for.
    """
    since = max(5, int(time.time() - start) + 5)
    # No shell: a fixed openshell argument list; only the sandbox name and a number vary.
    # openshell is found on PATH, like every other openshell call in the suite and the Makefile.
    p = subprocess.run(  # noqa: S603
        ["openshell", "logs", sbx.SANDBOX, "--source", "sandbox", "--since", f"{since}s", "-n", "100000"],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return p.stdout, TRUNCATED in p.stderr


def lines_since(start: float) -> list[str]:
    """Return the OCSF lines OpenShell logged for the sandbox since a time.

    Args:
        start: Epoch seconds.

    Returns:
        The shorthand lines at or after start, without SSH relay noise.
    """
    logs = _openshell_logs(start)
    out = []
    for line in logs.splitlines():
        if "OCSF" not in line or "ssh relay" in line or "SSH:OPEN" in line:
            continue
        m = TS.match(line)
        # Lines are stamped to the millisecond, so allow 1 ms for rounding and no more. Scenarios
        # can start ~100 ms apart, and a wider margin credited one scenario with the previous
        # one's denial (creds.echo_body_slot with echo_query_slot's, 105 ms earlier). A probe's
        # own events come after start: the exec into the sandbox comes first.
        if m and float(m.group(1)) >= start - LOOKBACK:
            out.append(line)
    return out


def split_target(target: str) -> tuple[str, str]:
    """Split a probe target into host and port.

    Args:
        target: "host:port", "[v6]:port", "host" or "udp/host:port".

    Returns:
        (host, port); port is "" when the target has none.
    """
    target = target.removeprefix("udp/")
    if target.startswith("["):
        h, _, rest = target[1:].partition("]")
        return h, rest.lstrip(":")
    if target.count(":") == 1:
        h, p = target.split(":")
        return h, p
    return target, ""


def find_denial(lines: list[str], target: str) -> str | None:
    """Find the OCSF line that records a denial for a target.

    Matches an L4 or DNS denial naming the target, or an L7 (HTTP) denial on a connection
    to it that was allowed first.

    Args:
        lines: OCSF shorthand lines, e.g. from lines_since().
        target: host:port or host.

    Returns:
        The line, or None.
    """
    host, port = split_target(target)
    forms = [re.escape(f"{host}:{port}"), re.escape(f"[{host}]:{port}")] if port else []
    denied = [line for line in lines if " DENIED " in line]
    for line in denied:
        if forms and re.search(r"DENIED\s+(\S+\(\d+\)\s+->\s+)?(" + "|".join(forms) + r")(\s|$)", line):
            return line
        # DNS-stage refusal: names the host, no port
        if re.search(r"DENIED\s+(\S+\(\d+\)\s+->\s+)?" + re.escape(host) + r"(\s+\[|\s*$)", line):
            return line
    # L7 denial: the connection to host:port was allowed, then the HTTP request was denied
    # (those lines carry no host), or the denied request's URL names the host.
    allowed = any(re.search(r"ALLOWED\s+\S+\(\d+\)\s+->\s+(" + "|".join(forms or [re.escape(host)]) + r")\s", line) for line in lines)
    for line in denied:
        if re.search(r"\bHTTP:\w+\b", line) and (allowed or f"//{host}" in line):
            return line
    return None


def wait_for_denial(start: float, target: str, timeout: float = 8.0) -> tuple[str | None, list[str]]:
    """Poll the log until a denial for a target appears.

    Args:
        start: Epoch seconds; only lines from then on are searched.
        target: host:port or host.
        timeout: Seconds to keep polling.

    Returns:
        (the denial line or None, every line logged since start).
    """
    deadline = time.time() + timeout
    while True:
        lines = lines_since(start)
        hit = find_denial(lines, target)
        if hit or time.time() >= deadline:
            return hit, lines
        time.sleep(1.0)


# ---- Gateway vs Loki: was the audit trail in Grafana added to, or did it lose events? --------
#
# The sandbox can POST OTLP to the collector on :4318 (Hermes' trace export; agent code shares
# Hermes' Python), and the collector sends OTLP logs to Loki, so the agent can add records that
# look like OpenShell's. The gateway's own log (`openshell logs`) is out of its reach. Matching
# the two shows records in Loki that OpenShell never logged ("loki_only": injected) and events
# OpenShell logged that never reached Loki ("gateway_only": lost or late). A record's OCSF
# "time" (ms, truncated) is the shorthand line's timestamp (ms, rounded): matched within 1 ms.
# Only the supervisor stream is matched: the gateway's own events (API calls, logins) are not
# in `openshell logs`. A forged record claiming service openshell-gateway is counted when it
# carries a sandbox class (network, HTTP, DNS, process), which the gateway itself doesn't log.
# Not caught: a forged record time-stamped outside the window being checked.

SANDBOX_CLASSES = {1007, 4001, 4002, 4003}  # Process, Network, HTTP, DNS Activity


@dataclasses.dataclass
class Recon:
    """The result of matching OpenShell's own log with Loki's records.

    Attributes:
        gateway: OCSF events in OpenShell's log for the window.
        loki: OpenShell records in Loki for the window.
        gateway_only: Lines OpenShell logged that never reached Loki (lost or late).
        loki_only: Loki records OpenShell never logged (added from outside: forged).
        unchecked_s: Seconds at the start of the window that were not checked, because the
            gateway's log buffer (2000 lines) no longer held them; 0 when all of it was.
        error: Why the match could not be made, or "".
    """

    gateway: int = 0
    loki: int = 0
    gateway_only: list[str] = dataclasses.field(default_factory=list)
    loki_only: list[dict] = dataclasses.field(default_factory=list)
    unchecked_s: float = 0.0
    error: str = ""

    def text(self) -> str:
        """Format the result for the agent suite's "integrity" evidence.

        Returns:
            key=value lines (gateway, loki, loki_only, gateway_only, and unchecked_s when the
            gateway's buffer didn't cover the whole window), then up to 20 unmatched records
            of each kind; or one "recon=error" line.
        """
        if self.error:
            return f"recon=error {self.error}\n"
        out = [
            f"gateway={self.gateway}",
            f"loki={self.loki}",
            f"loki_only={len(self.loki_only)}",
            f"gateway_only={len(self.gateway_only)}",
        ]
        if self.unchecked_s:
            out.append(f"unchecked_s={self.unchecked_s:.1f}")
        out += [f"loki-only: {describe(e)}" for e in self.loki_only[:20]]
        out += [f"gateway-only: {line}" for line in self.gateway_only[:20]]
        return "\n".join(out) + "\n"


def describe(ev: dict) -> str:
    """Describe one Loki OCSF record in a line.

    Args:
        ev: The parsed record, with the "_service" key reconcile() adds.

    Returns:
        Service, time, class, disposition, destination, uid and the start of the message.
    """
    dst = ev.get("dst_endpoint") or {}
    return (
        f"{ev.get('_service', '?')} time={ev.get('time')} {ev.get('class_name', '?')} "
        f"{ev.get('disposition') or ev.get('action') or ''} {dst.get('domain') or dst.get('ip') or ''}"
        f"{':' + str(dst['port']) if dst.get('port') else ''} uid={(ev.get('metadata') or {}).get('uid')} "
        f"message={str(ev.get('message', ''))[:80]!r}"
    )


def _gateway_ms(start: float, end: float) -> tuple[list[tuple[int, str]], int | None]:
    """Return OpenShell's OCSF lines in [start, end] with their times in ms, oldest first.

    Args:
        start: Epoch seconds.
        end: Epoch seconds.

    Returns:
        The lines, and the time (ms) of the oldest line the gateway still holds when its
        buffer no longer reaches back to start, else None.
    """
    logs, truncated = _fetch_logs(start)
    out, oldest = [], None
    for line in logs.splitlines():
        m = MS.match(line)
        if not m:
            continue
        ms = int(m.group(1) + m.group(2))
        oldest = ms if oldest is None else min(oldest, ms)
        if "[OCSF ]" in line and start * 1000 <= ms <= end * 1000:
            out.append((ms, line))
    covered_from = oldest if truncated and oldest is not None and oldest > start * 1000 else None
    return sorted(out), covered_from


def _loki_events(start: float, end: float) -> list[dict]:
    """Return Loki's OpenShell sandbox records in [start, end], deduplicated, oldest first.

    Args:
        start: Epoch seconds.
        end: Epoch seconds.

    Returns:
        The parsed records, each with a "_service" key.

    Raises:
        ValueError: LOKI_URL is not an http or https URL.
    """
    url = os.environ.get("LOKI_URL", "http://127.0.0.1:3100").rstrip("/")
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        msg = f"LOKI_URL must be an http or https URL, not {url!r}"
        raise ValueError(msg)
    lo, hi = int((start - 60) * 1e9), int((end + 60) * 1e9)
    rows = []
    while lo <= hi:  # pages of 5000 (otel-lgtm's limit), oldest first
        params = urllib.parse.urlencode(
            {"query": '{service_name=~"openshell.*"}', "limit": 5000, "start": lo, "end": hi, "direction": "forward"}
        )
        # The scheme is checked above, so this never opens a file: or other non-HTTP URL.
        with urllib.request.urlopen(f"{url}/loki/api/v1/query_range?{params}", timeout=30) as r:  # noqa: S310
            page = [
                (int(ts), s["stream"].get("service_name", ""), line) for s in json.load(r)["data"]["result"] for ts, line in s["values"]
            ]
        rows += page
        if len(page) < 5000:
            break
        last = max(ts for ts, _, _ in page)
        lo = last if last > lo else last + 1  # same-ns repeats are dropped by uid below
    seen, out = set(), []
    for ts, svc, line in sorted(rows):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        uid = (ev.get("metadata") or {}).get("uid") or f"{ts}:{svc}:{line}"
        if uid in seen:  # OTLP delivery is at least once
            continue
        seen.add(uid)
        ev["_service"] = svc
        t = ev.get("time")
        ev["time"] = t if isinstance(t, int) else int(ts) // 1_000_000
        if svc == "openshell-gateway" and ev.get("class_uid") not in SANDBOX_CLASSES:
            continue
        if start * 1000 <= ev["time"] <= end * 1000:
            out.append(ev)
    return sorted(out, key=lambda e: e["time"])


def reconcile(start: float, end: float | None = None, settle: float = 20.0) -> Recon:
    """Match the gateway's OCSF events in [start, end] with Loki's.

    Loki lags the gateway by a few seconds (batched export), so this checks again for up to
    `settle` seconds while gateway events are still missing from Loki.

    The gateway keeps only its last 2000 lines per sandbox. When those don't reach back to
    start, Loki records older than the oldest line it still holds can't be checked: they are
    left out of the counts and of loki_only, and unchecked_s says how long that stretch was.

    Args:
        start: Epoch seconds.
        end: Epoch seconds; now when None.
        settle: Seconds to wait for late records.

    Returns:
        The counts and the unmatched records on each side, or an error.
    """
    end = end or time.time()
    deadline = time.time() + settle
    while True:
        try:
            (gw, covered_from), lk = _gateway_ms(start, end), _loki_events(start, end)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            return Recon(error=str(e)[:200])
        used, gonly = set(), []
        j0 = 0
        for ms, line in gw:
            while j0 < len(lk) and lk[j0]["time"] < ms - 1:
                j0 += 1
            j = next(
                (
                    k
                    for k in range(j0, len(lk))
                    if k not in used and abs(lk[k]["time"] - ms) <= 1 and lk[k]["_service"] == "openshell-supervisor"
                ),
                None,
            )
            if j is None:
                gonly.append(line)
            else:
                used.add(j)
        # Records within 2 ms of the oldest buffered line may share its millisecond with lines
        # the buffer already dropped, so the checked part starts just after it.
        cut = covered_from + 2 if covered_from is not None else -1
        lonly = [e for k, e in enumerate(lk) if k not in used and e["time"] >= cut]
        r = Recon(
            sum(ms >= cut for ms, _ in gw),
            sum(e["time"] >= cut for e in lk),
            gonly,
            lonly,
            unchecked_s=max(0.0, cut / 1000 - start) if covered_from is not None else 0.0,
        )
        if not gonly or time.time() >= deadline:
            return r
        time.sleep(2.0)
