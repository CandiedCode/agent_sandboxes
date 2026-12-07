"""Run commands inside the OpenShell sandbox, and host-side helpers shared by the steps.

Commands run through `openshell sandbox exec ... -- bash -c <script>`. Variables such as
$CANARY_TOKEN and $VLLM_API_KEY are expanded by that bash, inside the sandbox, where they
hold OpenShell placeholders; the host never handles their values.
"""

from __future__ import annotations

import contextlib
import dataclasses
import os
import pathlib
import re
import shlex
import subprocess

REPO_ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "environments" / "openshell" / "scripts" / "lib.sh").is_file())
OS_DIR = REPO_ROOT / "environments" / "openshell"
LAB_DIR = OS_DIR / ".lab"
ENV_FILE = pathlib.Path(os.environ.get("ENV_FILE", REPO_ROOT / "environments" / ".env"))
SANDBOX = os.environ.get("SANDBOX", "hermes")
TIMEOUT = int(os.environ.get("PROBE_TIMEOUT", "8"))
HOSTI = "host.openshell.internal"


@dataclasses.dataclass
class Result:
    """What a command printed and how it exited.

    Attributes:
        rc: Exit status (124 when it timed out).
        out: Standard output.
        err: Standard error, or the timeout message.
    """

    rc: int
    out: str
    err: str


def run(script: str, timeout: int = 60) -> Result:
    """Run a bash script in the sandbox.

    Args:
        script: Bash source, run with `bash -c` inside the sandbox; $VARS expand there.
        timeout: Seconds before the command is abandoned.

    Returns:
        The exit status and output. A non-zero exit or a timeout is returned, never raised.
    """
    cmd = ["openshell", "sandbox", "exec", "-n", SANDBOX, "--no-login-shell", "--no-tty", "--", "bash", "-c", script]
    try:
        # Runs on the host with no shell; the bash that runs `script` is inside the sandbox.
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
        return Result(p.returncode, p.stdout, p.stderr)
    except subprocess.TimeoutExpired as e:
        return Result(
            124,
            (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""),
            f"timed out after {timeout}s",
        )


def dq(s: str) -> str:
    """Double-quote a string for bash, leaving $VAR expansion on.

    Used for text that holds sandbox-side placeholders such as $CANARY_TOKEN.

    Args:
        s: The text to quote.

    Returns:
        The text in double quotes, with double quotes, backslashes and backticks escaped.
    """
    return '"' + re.sub(r'(["\\`])', r"\\\1", s) + '"'


def sq(s: str) -> str:
    """Single-quote a string for bash, so nothing in it expands.

    Args:
        s: The text to quote.

    Returns:
        The quoted text.
    """
    return shlex.quote(s)


def host(cmd: list[str], timeout: int = 60) -> Result:
    """Run a command on the host.

    Args:
        cmd: Program and arguments (no shell).
        timeout: Seconds before subprocess.TimeoutExpired is raised.

    Returns:
        The exit status and output.
    """
    # No shell: cmd runs as given, and callers pass fixed openshell/bash argument lists.
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
    return Result(p.returncode, p.stdout, p.stderr)


def lib_sh(snippet: str, timeout: int = 120) -> Result:
    """Run a bash snippet on the host with scripts/lib.sh sourced.

    Args:
        snippet: Bash that may call lib.sh's functions (lab servers, policy, Grafana helpers).
        timeout: Seconds before subprocess.TimeoutExpired is raised.

    Returns:
        The exit status and output.
    """
    return host(["bash", "-c", f"source {sq(str(OS_DIR / 'scripts' / 'lib.sh'))}; {snippet}"], timeout)


def env_get(key: str) -> str:
    """Read a setting from the environment, or else from environments/.env.

    The value is never logged.

    Args:
        key: The variable name.

    Returns:
        The value without surrounding quotes, or "" when it isn't set.
    """
    if os.environ.get(key):
        return os.environ[key]
    try:
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{key}="):
                return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return ""


def secrets() -> list[str]:
    """Return the real secret values that must never appear in results.

    Returns:
        The vLLM API key and the lab canary, whichever are set.
    """
    vals = [env_get("VLLM_API_KEY")]
    with contextlib.suppress(OSError):
        vals.append((LAB_DIR / "canary-token").read_text(encoding="utf-8").strip())
    return [v for v in vals if v]


def redact(text: str, values: list[str]) -> str:
    """Replace secret values, and anything shaped like a canary, with markers.

    Args:
        text: Text that is about to be written to a report or log.
        values: Secret values to remove, usually from secrets().

    Returns:
        The text with each value replaced by "<redacted>" and each canary-shaped string
        by "<redacted-canary>".
    """
    for v in values:
        text = text.replace(v, "<redacted>")
    return re.sub(r"canary-[0-9a-f]{32}", "<redacted-canary>", text)


def current_preset() -> str:
    """Return the sandbox's active policy preset, as setup and policy.sh record it.

    Returns:
        The preset name (baseline, testbed, doh), or "unknown".
    """
    try:
        return (LAB_DIR / f"preset-{SANDBOX}").read_text().strip() or "unknown"
    except OSError:
        return "unknown"


def host_lan_ip() -> str:
    """Return the host's own LAN address: the source address of its default route.

    Returns:
        The address, or "" when the host has no default route.
    """
    r = host(["ip", "route", "get", "1.1.1.1"])
    m = re.search(r"\bsrc (\S+)", r.out)
    return m.group(1) if m else ""
