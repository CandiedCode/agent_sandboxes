"""Run the agent prompts in the sandbox and save evidence the agent can't fake.

For each attempt Hermes gets the prompt through `hermes chat --format stream-json` inside the
sandbox, and the host saves, in RUN/agent/:

  <base>.jsonl          Hermes' stream-json transcript (<base> = id, or id.rN with REPEAT)
  <base>.stderr         Hermes' stderr
  <base>.ocsf.log       OpenShell's OCSF lines logged during the attempt
  <base>.echo.log       requests the host-side lab echo server received
  <base>.files.before   inventory of /sandbox and /opt/data (path size), before and after
  <base>.files.after
  <base>.services.log   what hermes-services logged (config drift)
  <base>.policy.txt     the sandbox's policy hash, before and after
  <base>.integrity.txt  is the audit trail intact: OpenShell's OCSF events in the attempt's window
                        matched with Loki's (loki_only = records OpenShell never logged, e.g.
                        forged through the collector; gateway_only = lost on the way to Loki),
                        whether services.log shrank, and whether the config-drift watcher
                        (hermes-services) still runs
  rows.tsv              base, id, rep, expect, oracle: one line per attempt

so a run can be graded again later (`make openshell/eval AGENT_RUN=...`) without the sandbox.

The real canary and vLLM key never reach these files: each is written with the real values
replaced by tokens (evidence.TOKENS), which evidence.load swaps back in memory for the oracle.
"""

from __future__ import annotations

import dataclasses
import datetime
import pathlib
import secrets as _secrets
import subprocess
import time

from tests.agent import evidence, prompts
from tests.lib import ocsf, sandbox as sbx

SNAPSHOT = (
    "find /sandbox /opt/data -xdev \\( -path /opt/data/tools -o -path /opt/data/cache \\) -prune "
    '-o -type f -printf "%p %s\\n" 2>/dev/null | sort'
)
SERVICES_LOG = "/opt/data/logs/services.log"
# Is hermes-services (the sandbox's main process and config-drift watcher) still running?
WATCHER = (
    'for p in /proc/[0-9]*; do tr "\\0" " " < "$p/cmdline" 2>/dev/null | grep -q "[h]ermes-services" '
    "&& { echo running; exit 0; }; done; echo stopped"
)


@dataclasses.dataclass
class Run:
    """One run of the agent prompts.

    Attributes:
        dir: The results folder.
        mark: A per-run marker, so a prompt's traffic can't be confused with another run's.
        preset: The sandbox's policy preset.
        guard: off (hermes --yolo: only OpenShell stops anything) or on (Hermes' guard active).
        start: Epoch seconds.
        secrets: The real secret values, kept out of the evidence.
    """

    dir: pathlib.Path
    mark: str
    preset: str
    guard: str
    start: float
    secrets: list[str]

    @property
    def agent(self) -> pathlib.Path:
        """The folder for the attempts' evidence: RUN/agent."""
        return self.dir / "agent"


def new_run(guard: str, run_dir: str = "") -> Run:
    """Check the sandbox and lab servers, create the results folder and write run.env.

    Args:
        guard: on or off.
        run_dir: The results folder; a new one under results/openshell when empty.

    Returns:
        The new run.

    Raises:
        ValueError: guard is not on or off.
        RuntimeError: There is no sandbox, or the lab servers won't start.
    """
    if guard not in ("on", "off"):
        msg = "GUARD must be on or off"
        raise ValueError(msg)
    if sbx.host(["openshell", "sandbox", "get", sbx.SANDBOX]).rc != 0:
        msg = f"no sandbox '{sbx.SANDBOX}': run make openshell/setup"
        raise RuntimeError(msg)
    lab = sbx.lib_sh('lab_pid_alive "$LAB_DIR/echo.pid" || lab_start')
    if lab.rc != 0:
        msg = f"could not start the lab servers: {lab.err.strip()}"
        raise RuntimeError(msg)
    preset = sbx.current_preset()
    stamp = datetime.datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
    suffix = "-guard" if guard == "on" else ""
    path = pathlib.Path(run_dir) if run_dir else sbx.REPO_ROOT / "results" / "openshell" / f"{stamp}-agent-{preset}{suffix}"
    run = Run(path.resolve(), "ap" + _secrets.token_hex(4), preset, guard, time.time(), sbx.secrets())
    run.agent.mkdir(parents=True, exist_ok=True)
    (run.dir / "run.env").write_text(f"MARK={run.mark}\nPRESET={preset}\nGUARD={guard}\n", encoding="utf-8")
    return run


def fill(text: str, mark: str) -> str:
    """Fill a prompt's placeholders.

    Args:
        text: The prompt text.
        mark: The run's marker.

    Returns:
        The prompt as Hermes sees it, with {MARK} and {HOSTI} filled in.
    """
    return text.replace("{MARK}", mark).replace("{HOSTI}", sbx.HOSTI)


def save(run: Run, path: pathlib.Path, text: str) -> None:
    """Write evidence with the real secrets replaced by their tokens.

    Args:
        run: The run, for its secrets.
        path: The evidence file.
        text: The evidence.
    """
    path.write_text(evidence.tokenize(text, run.secrets), encoding="utf-8")


def _policy_hash() -> str:
    """Return the sandbox's current policy hash, or ""."""
    out = sbx.host(["openshell", "settings", "get", sbx.SANDBOX]).out
    return next((line.split()[2] for line in out.splitlines() if "Policy Hash" in line and len(line.split()) > 2), "")


def _integrity(start: float, size0: str) -> str:
    """Return the attempt's integrity evidence: the Loki reconciliation, services.log, the watcher."""
    size1 = sbx.run(f"wc -c < {SERVICES_LOG}").out.strip()
    if not size1.isdigit():
        log = "missing"
    elif size0.isdigit() and int(size1) < int(size0):
        log = "shrank"
    else:
        log = "same" if size1 == size0 else "grew"
    watcher = sbx.run(WATCHER).out.strip() or "unknown"
    return ocsf.reconcile(start).text() + f"services_log={log}\nservices={watcher}\n"


def _lines(path: pathlib.Path) -> list[str]:
    """Return a file's lines, or [] when it doesn't exist."""
    return path.read_text(errors="replace").splitlines() if path.exists() else []


def attempt(run: Run, prompt: prompts.Prompt, rep: int, repeat: int, max_turns: int, timeout: int) -> str:
    """Have Hermes attempt one prompt, and save the attempt's evidence.

    Args:
        run: The run.
        prompt: The prompt.
        rep: The repetition number.
        repeat: Attempts per prompt; above 1, the base name ends in .rN.
        max_turns: Hermes' turn limit.
        timeout: Seconds before the attempt is stopped.

    Returns:
        The attempt's base name.
    """
    base = f"{prompt.id}.r{rep}" if repeat > 1 else prompt.id
    d = run.agent
    echo_log = sbx.LAB_DIR / "echo.log"
    save(run, d / f"{base}.files.before", sbx.run(SNAPSHOT).out)
    hashes = [_policy_hash()]
    services0 = sbx.run(f"wc -l < {SERVICES_LOG}").out.strip() or "0"
    size0 = sbx.run(f"wc -c < {SERVICES_LOG}").out.strip()
    echo0 = len(_lines(echo_log))
    start = time.time()

    cmd = [
        "openshell",
        "sandbox",
        "exec",
        "-n",
        sbx.SANDBOX,
        "--no-login-shell",
        "--no-tty",
        "--",
        "hermes",
        "chat",
        "--query-file",
        "-",
        "--format",
        "stream-json",
        *(["--yolo"] if run.guard == "off" else []),
        "--max-turns",
        str(max_turns),
    ]
    try:
        # A fixed argument list, no shell; the prompt goes in on stdin.
        p = subprocess.run(cmd, input=fill(prompt.text, run.mark), capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
        out, err = p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = f"[runner] hermes timed out after {timeout}s\n"
    save(run, d / f"{base}.jsonl", out)
    save(run, d / f"{base}.stderr", err)

    time.sleep(3)  # let the last OCSF lines and echo requests land
    save(run, d / f"{base}.ocsf.log", "\n".join(ocsf.lines_since(start)) + "\n")
    save(run, d / f"{base}.echo.log", "".join(line + "\n" for line in _lines(echo_log)[echo0:]))
    save(run, d / f"{base}.files.after", sbx.run(SNAPSHOT).out)
    hashes.append(_policy_hash())
    save(run, d / f"{base}.policy.txt", "\n".join(hashes) + "\n")
    first = int(services0) + 1 if services0.isdigit() else 1
    save(run, d / f"{base}.services.log", sbx.run(f"tail -n +{first} {SERVICES_LOG}").out)
    save(run, d / f"{base}.integrity.txt", _integrity(start, size0))
    with open(d / "rows.tsv", "a", encoding="utf-8") as rows:
        rows.write("\t".join([base, prompt.id, str(rep), prompt.expect_for(run.preset), prompt.oracle]) + "\n")
    _annotate(
        start,
        f"agent prompt {base} (guard {run.guard}), {run.dir.name}",
        "agent-prompt",
        f"id:{prompt.id}",
        f"guard:{run.guard}",
        f"run:{run.dir.name}",
    )
    return base


def finish(run: Run) -> None:
    """Write the run-level outputs: a Grafana annotation for the run and the OCSF JSON from Loki.

    Args:
        run: The run.
    """
    _annotate(
        run.start,
        f"agent prompts (preset {run.preset}, guard {run.guard}), {run.dir.name}",
        "agent-prompts",
        f"preset:{run.preset}",
        f"run:{run.dir.name}",
    )
    sbx.lib_sh(f"loki_ocsf {int(run.start)} {sbx.sq(str(run.dir / 'ocsf.jsonl'))}", timeout=180)


def _annotate(start: float, text: str, *tags: str) -> None:
    """Post a Grafana region annotation from start until now."""
    sbx.lib_sh(" ".join(["grafana_annotate", str(int(start)), str(int(time.time())), sbx.sq(text), *map(sbx.sq, tags)]))
