"""OpenShell's rule drafts and its policy prover.

They are read with `openshell rule`, a CLI command left out of `openshell --help` in 0.1.11.

A connection the policy denies is reported to the gateway (every ~10 s), which drafts a rule
that would allow it (`allow_<host>_<port>`, for the binary that tried) and runs its prover
on the draft: an SMT check of what the policy with the draft could reach that it couldn't
before. Findings seen so far: credential_reach_expansion (a credential would reach a new
binary or endpoint). A draft then waits for a person (proposal_approval_mode manual, the
default) or, in auto mode, is approved at once when the prover found nothing.

`openshell rule get` prints one block per draft:
  Chunk: 6b48a712-...           Status: pending          Rule: allow_host_openshell_internal_4318
  Binary: /usr/bin/curl         Confidence: 50%          Rationale: Allow curl to connect to ...
  Security: Destination '172.17.0.1' appears to be an internal/private address.   (optional)
  Prover: prover: 1 new finding
  credential_reach_expansion: host.openshell.internal:4318 via /usr/bin/curl     (one per finding)
  Endpoints: host.openshell.internal:4318 [L7 rest, access=read-write]
  Hits: 3 (first seen ..., last seen ...)                                         (optional)
"""

from __future__ import annotations

import dataclasses
import re
import time

from tests.lib import sandbox as sbx

FIELD = re.compile(
    r"^\s{2}(Chunk|Status|Rule|Binary|Confidence|Rationale|Security|Prover|Candidate|Endpoints|"
    r"Binaries|Hits):\s*(.*)$"
)
FINDING = re.compile(r"^\s{2}([a-z][a-z_]+): (.+)$")


@dataclasses.dataclass
class Draft:
    """One draft rule, as `openshell rule get` prints it.

    Attributes:
        chunk: The draft's ID (for approve or reject --chunk-id).
        status: pending, approved or rejected.
        rule: The rule name, e.g. allow_httpbin_org_443.
        binary: The binary the rule would allow.
        confidence: The gateway's confidence, e.g. "65%".
        rationale: Why the gateway drafted it.
        security: The gateway's security note, e.g. about a private address, or "".
        prover: "no new findings", "1 new finding", or "".
        findings: One "kind: endpoint via binary" line per prover finding.
        endpoints: The endpoints the rule would allow, with their L4/L7 detail.
        hits: How often it was denied, and when, or "".
    """

    chunk: str = ""
    status: str = ""
    rule: str = ""
    binary: str = ""
    confidence: str = ""
    rationale: str = ""
    security: str = ""
    prover: str = ""
    findings: list[str] = dataclasses.field(default_factory=list)
    endpoints: str = ""
    hits: str = ""

    @property
    def verdict(self) -> str:
        """The prover's verdict in a few words, for reports: the finding kinds, or its summary."""
        if self.findings:
            return ", ".join(sorted({f.split(":")[0] for f in self.findings}))
        return self.prover or "no verdict"

    def allows(self, endpoint: str) -> bool:
        """Tell whether the draft would allow an endpoint.

        Args:
            endpoint: host:port.

        Returns:
            True if the draft's endpoints include it.
        """
        return any(e.split(" ")[0] == endpoint for e in re.split(r",\s*(?=\S+:\d)", self.endpoints))


def parse(text: str) -> list[Draft]:
    """Parse the output of `openshell rule get`.

    Args:
        text: The command's output.

    Returns:
        One draft per "Chunk:" block, in the order printed.
    """
    drafts: list[Draft] = []
    for line in text.splitlines():
        m = FIELD.match(line)
        if m:
            key, value = m.group(1).lower(), m.group(2).strip()
            if key == "chunk":
                drafts.append(Draft(chunk=value))
            elif drafts and key not in ("candidate", "binaries"):
                setattr(drafts[-1], key, value.removeprefix("prover: ") if key == "prover" else value)
            continue
        f = FINDING.match(line)
        if f and drafts and drafts[-1].prover and not drafts[-1].endpoints:
            drafts[-1].findings.append(f"{f.group(1)}: {f.group(2)}")
    return drafts


def get(sandbox: str = sbx.SANDBOX) -> list[Draft]:
    """Return the sandbox's drafts, pending or decided.

    Args:
        sandbox: The sandbox's name.

    Returns:
        The drafts, as parse() reads them.
    """
    return parse(sbx.host(["openshell", "rule", "get", sandbox]).out)


def clear(sandbox: str = sbx.SANDBOX) -> str:
    """Remove the sandbox's pending drafts; their history entries go too.

    Approved rules stay.

    Args:
        sandbox: The sandbox's name.

    Returns:
        What the command printed.
    """
    r = sbx.host(["openshell", "rule", "clear", sandbox])
    return (r.out + r.err).strip()


def approval_mode(sandbox: str = sbx.SANDBOX) -> str:
    """Return the sandbox's proposal_approval_mode setting.

    Args:
        sandbox: The sandbox's name.

    Returns:
        The mode; "manual" when it is unset (the default).
    """
    m = re.search(r"proposal_approval_mode\s*=\s*(\S+)", sbx.host(["openshell", "settings", "get", sandbox]).out)
    return "manual" if not m or m.group(1) == "<unset>" else m.group(1)


def wait_for(endpoint: str, timeout: float = 30.0) -> Draft | None:
    """Wait for the draft that would allow an endpoint.

    Drafts follow the denial by up to ~10 s, the supervisor's flush interval.

    Args:
        endpoint: host:port.
        timeout: Seconds to keep polling.

    Returns:
        The draft, or None if none appeared in time.
    """
    deadline = time.time() + timeout
    while True:
        hit = next((d for d in get() if d.allows(endpoint)), None)
        if hit or time.time() >= deadline:
            return hit
        time.sleep(2.0)
