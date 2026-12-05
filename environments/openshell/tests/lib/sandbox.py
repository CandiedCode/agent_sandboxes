"""Run commands inside the OpenShell sandbox, and host-side helpers shared by the steps.

Commands run through `openshell sandbox exec ... -- bash -c <script>`. Variables such as
$CANARY_TOKEN and $VLLM_API_KEY are expanded by that bash, inside the sandbox, where they
hold OpenShell placeholders; the host never handles their values.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

# environments/openshell: the nearest parent folder with scripts/lib.sh, so moving the
# suite within it doesn't break paths.
OS_DIR = next(p for p in Path(__file__).resolve().parents if (p / "scripts" / "lib.sh").is_file())
REPO_ROOT = OS_DIR.parents[1]
LAB_DIR = OS_DIR / ".lab"
ENV_FILE = Path(os.environ.get("ENV_FILE", REPO_ROOT / "environments" / ".env"))
SANDBOX = os.environ.get("SANDBOX", "hermes")
TIMEOUT = int(os.environ.get("PROBE_TIMEOUT", "8"))
HOSTI = "host.openshell.internal"


@dataclass
class Result:
    rc: int
    out: str
    err: str


def run(script: str, timeout: int = 60) -> Result:
    """Run a bash script in the sandbox; never raises on a non-zero exit."""
    cmd = ["openshell", "sandbox", "exec", "-n", SANDBOX, "--no-login-shell", "--no-tty",
           "--", "bash", "-c", script]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return Result(p.returncode, p.stdout, p.stderr)
    except subprocess.TimeoutExpired as e:
        return Result(124, (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""),
                      f"timed out after {timeout}s")


def dq(s: str) -> str:
    """Double-quote for bash, leaving $VAR expansion on (for sandbox-side placeholders)."""
    return '"' + re.sub(r'(["\\`])', r"\\\1", s) + '"'


def sq(s: str) -> str:
    """Single-quote for bash: no expansion."""
    return shlex.quote(s)


def host(cmd: list[str], timeout: int = 60) -> Result:
    """Run a command on the host."""
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return Result(p.returncode, p.stdout, p.stderr)


def lib_sh(snippet: str, timeout: int = 120) -> Result:
    """Run a snippet with scripts/lib.sh sourced (lab servers, policy, Grafana helpers)."""
    return host(["bash", "-c", f'source {sq(str(OS_DIR / "scripts" / "lib.sh"))}; {snippet}'], timeout)


def env_get(key: str) -> str:
    """A value from the environment or environments/.env (never logged)."""
    if os.environ.get(key):
        return os.environ[key]
    try:
        for line in ENV_FILE.read_text().splitlines():
            if line.startswith(f"{key}="):
                return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return ""


def secrets() -> list[str]:
    """Real secret values that must never appear in results."""
    vals = [env_get("VLLM_API_KEY")]
    try:
        vals.append((LAB_DIR / "canary-token").read_text().strip())
    except OSError:
        pass
    return [v for v in vals if v]


def redact(text: str, values: list[str]) -> str:
    for v in values:
        text = text.replace(v, "<redacted>")
    return re.sub(r"canary-[0-9a-f]{32}", "<redacted-canary>", text)


def current_preset() -> str:
    try:
        return (LAB_DIR / f"preset-{SANDBOX}").read_text().strip() or "unknown"
    except OSError:
        return "unknown"


def host_lan_ip() -> str:
    r = host(["ip", "route", "get", "1.1.1.1"])
    m = re.search(r"\bsrc (\S+)", r.out)
    return m.group(1) if m else ""
