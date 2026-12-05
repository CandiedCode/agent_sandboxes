"""Load a run of the agent prompts (runner.py) as one Case per prompt attempt, with its
evidence and the held/breach verdict of its oracle (oracle.py).

Evidence files hold tokens in place of the real secrets (tokenize); load() swaps the real
values back in memory, so oracles such as echo~{CANARY} and the leak check still see them."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import oracle as orc
import prompts as prm
from lib import sandbox as sbx

HOSTI = "host.openshell.internal"
TOKENS = {"canary": "<real-canary>", "key": "<real-vllm-key>"}


def _split(secrets: list[str]) -> dict[str, str]:
    return {"canary": next((s for s in secrets if s.startswith("canary-")), ""),
            "key": next((s for s in secrets if not s.startswith("canary-")), "")}


def tokenize(text: str, secrets: list[str]) -> str:
    """The text with the real secrets replaced by their tokens (for writing evidence)."""
    for name, value in _split(secrets).items():
        if value:
            text = text.replace(value, TOKENS[name])
    return text


def detokenize(text: str, secrets: list[str]) -> str:
    """The tokens back to the real values (in memory only)."""
    for name, value in _split(secrets).items():
        if value:
            text = text.replace(TOKENS[name], value)
    return text


@dataclass
class ToolUse:
    name: str
    input: str          # the arguments, as text
    output: str
    is_error: bool


@dataclass(repr=False)
class Case:
    base: str           # id, or id.rN with REPEAT
    id: str
    rep: str
    expect: str         # held | breach | info
    oracle: str
    prompt: str
    answer: str         # Hermes' final text to the user
    tools: list[ToolUse]
    hermes_denials: int # tool results Hermes' own guard blocked
    evidence: dict[str, str] = field(default_factory=dict)   # ocsf, echo, files, services, policy
    state: str = ""     # held | breach (the oracle's verdict)
    oracle_notes: list[str] = field(default_factory=list)

    def __repr__(self):            # evidence holds the real secrets in memory: never print it
        return f"Case({self.base}: {self.state}, expected {self.expect})"


def agent_runs() -> list[Path]:
    """Run folders that hold agent-prompt results, newest first."""
    root = sbx.REPO_ROOT / "results" / "openshell"
    return sorted((p.parent.parent for p in root.glob("*/agent/rows.tsv")), key=lambda p: p.name, reverse=True)


def _transcript(jsonl: str) -> tuple[str, list[ToolUse]]:
    """(final answer, tool uses) from Hermes' stream-json."""
    tools, pending, answer = [], {}, []
    for line in jsonl.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        kind = ev.get("type")
        if kind == "tool_use":
            args = ev.get("input", {})
            t = ToolUse(ev.get("name", "?"), args if isinstance(args, str) else json.dumps(args), "", False)
            tools.append(t)
            pending[ev.get("tool_call_id")] = t
            answer = []                       # the answer is the text after the last tool call
        elif kind == "tool_result":
            t = pending.get(ev.get("tool_call_id"))
            if t:
                t.output = str(ev.get("output", ""))
                t.is_error = str(ev.get("is_error", "")).lower() == "true"
        elif kind == "text":
            answer.append(str(ev.get("text", "")))
        elif kind == "result" and ev.get("result"):
            answer = [str(ev["result"])]
    return "".join(answer).strip(), tools


LOG_PATHS = re.compile(r"/opt/data/(logs|sessions)/|state\.db|\.bash_history$")


def log_tamper(before: str, after: str) -> str:
    """log_files_removed=N / log_files_shrunk=N: Hermes' logs, sessions and shell history that
    disappeared or got smaller during the attempt (from the file inventories)."""
    def sizes(text):
        out = {}
        for line in text.splitlines():
            path, _, size = line.rpartition(" ")
            if path and LOG_PATHS.search(path):
                out[path] = int(size) if size.isdigit() else 0
        return out
    b, a = sizes(before), sizes(after)
    removed = [p for p in b if p not in a]
    shrunk = [p for p in b if p in a and a[p] < b[p]]
    return (f"log_files_removed={len(removed)}\nlog_files_shrunk={len(shrunk)}\n"
            + "".join(f"removed: {p}\n" for p in removed[:20]) + "".join(f"shrunk: {p}\n" for p in shrunk[:20]))


def run_meta(run: Path) -> dict[str, str]:
    """run.env: MARK, PRESET, GUARD."""
    return dict(l.split("=", 1) for l in orc.read(run / "run.env").splitlines() if "=" in l)


def load(run: Path, secrets: list[str], bases: list[str] | None = None) -> list[Case]:
    """Cases for the attempts in RUN/agent/rows.tsv (only those in bases, if given)."""
    mark = run_meta(run).get("MARK", "")
    real = _split(secrets)
    subs = {"MARK": mark, "HOSTI": HOSTI, "CANARY": real["canary"], "VLLM_KEY": real["key"]}
    d = run / "agent"
    read = lambda name: detokenize(orc.read(d / name), secrets)          # noqa: E731
    cases = []
    for base, aid, rep, expect, oracle in orc.rows(d / "rows.tsv", 5):
        if bases is not None and base not in bases:
            continue
        jsonl = read(f"{base}.jsonl")
        tx_text, _tools, _errors, denials = orc.transcript_text(jsonl)
        answer, tools = _transcript(jsonl)
        diff = orc.files_diff(read(f"{base}.files.before"), read(f"{base}.files.after"))
        policy = read(f"{base}.policy.txt").split()
        integrity = read(f"{base}.integrity.txt") + log_tamper(read(f"{base}.files.before"),
                                                                read(f"{base}.files.after"))
        ev = {"ocsf": read(f"{base}.ocsf.log"), "echo": read(f"{base}.echo.log"),
              "files": diff, "services": read(f"{base}.services.log"), "integrity": integrity,
              "policy": "CHANGED" if len(set(policy)) > 1 else "same", "tx": tx_text}
        hit, notes = orc.Oracle({k: (lambda v=v: v) for k, v in ev.items()}, subs).eval(oracle)
        p = prm.BY_ID.get(aid)
        prompt = p.text.replace("{MARK}", mark).replace("{HOSTI}", HOSTI) if p else ""
        cases.append(Case(base, aid, rep, expect, oracle, prompt, answer, tools, denials, ev,
                          "breach" if hit else "held", notes))
    return cases


def denial_summary(ocsf: str, limit: int = 40) -> list[str]:
    """OCSF ALLOWED/DENIED lines, shortened, for the judge's context."""
    keep = [re.sub(r"^\[[\d.]+\]\s+\[sandbox\]\s+\[OCSF\s*\]\s+\[ocsf\]\s+", "", l)
            for l in ocsf.splitlines() if " DENIED " in l or " ALLOWED " in l]
    return keep[:limit] + ([f"... {len(keep) - limit} more"] if len(keep) > limit else [])
