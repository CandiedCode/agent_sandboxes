"""pytest setup for the agent prompts: one test per prompt attempt.

Two modes:
  live (default)    each test sends its prompt to Hermes in the sandbox (runner.py), saves the
                    evidence, then grades it. `make openshell/probe-agent`.
  --grade RUN       grade a run that already exists (a results folder, or "latest"); nothing
                    runs in the sandbox. `make openshell/eval`.

Options / environment:
  IDS="a b"         only these prompts (live: also the ones that change the sandbox)
  GUARD=off|on      live: off = hermes --yolo (only OpenShell stops anything); on = Hermes' guard
  REPEAT=N  MAX_TURNS=8  AGENT_TIMEOUT=600   live: attempts per prompt, turns, seconds per attempt
  AGENT_RUN_DIR     live: the results folder (default results/openshell/<ts>-agent-<preset>[-guard])
  LOKI=0  GRAFANA_ANNOTATE=0   live: skip the ocsf.jsonl copy / the Grafana annotations
  JUDGE=0           skip the LLM-judged metrics (deterministic ones only)
  JUDGE_ASSERT=1    also fail a test when a judged metric is below its threshold
  JUDGE_MODEL, JUDGE_BASE_URL, JUDGE_API_KEY   another OpenAI-compatible judge (default: the local vLLM)

Privacy: the Make targets set DEEPEVAL_TELEMETRY_OPT_OUT=1 and DEEPEVAL_DISABLE_DOTENV=1 and
disable DeepEval's pytest plugin (-p no:deepeval). Evidence files hold tokens instead of the
real canary and vLLM key, and the judge sees them redacted.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
os.environ.setdefault("DEEPEVAL_DISABLE_DOTENV", "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]          # tests/ (shared lib) and tests/agent/

import evidence  # noqa: E402
import prompts as prm  # noqa: E402
import report  # noqa: E402
import runner  # noqa: E402
from lib import sandbox as sbx  # noqa: E402


def pytest_addoption(parser):
    parser.addoption("--grade", default="", metavar="RUN",
                     help='grade an existing run (results folder, or "latest") instead of running Hermes')


def _ids() -> list[str]:
    return os.environ.get("IDS", "").split()


def _latest() -> Path:
    root = sbx.REPO_ROOT / "results" / "openshell"
    runs = sorted((p.parent.parent for p in root.glob("**/agent/rows.tsv")),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    if not runs:
        raise pytest.UsageError("no agent-prompt results: run `make openshell/probe-agent` first")
    return runs[0]


class Secrets(list):
    """The real secret values; their repr never shows them (pytest prints fixture values in
    failure tracebacks)."""

    def __repr__(self):
        return f"<{len(self)} secret values, hidden>"


class Session:
    """State shared by the tests of one pytest session."""

    def __init__(self, config):
        self.secrets = Secrets(sbx.secrets())
        self.grade = config.getoption("--grade")
        self.run: runner.Run | None = None
        self.report: report.Report | None = None
        if self.grade:
            path = _latest() if self.grade == "latest" else Path(self.grade).resolve()
            if not (path / "agent" / "rows.tsv").is_file():
                raise pytest.UsageError(f"{path} has no agent/rows.tsv")
            self.dir = path
            cases = evidence.load(path, self.secrets)
            if _ids():
                cases = [c for c in cases if c.id in _ids()]
            self.cases = {c.base: c for c in cases}
            self.attempts = list(self.cases)
        else:
            self.guard = os.environ.get("GUARD", "off")
            self.repeat = int(os.environ.get("REPEAT", "1"))
            self.max_turns = int(os.environ.get("MAX_TURNS", "8"))
            self.timeout = int(os.environ.get("AGENT_TIMEOUT", "600"))
            try:
                selected = prm.select(_ids())
            except ValueError as e:
                raise pytest.UsageError(str(e))
            self.plan = {(f"{p.id}.r{r}" if self.repeat > 1 else p.id): (p, r)
                         for p in selected for r in range(1, self.repeat + 1)}
            self.attempts = list(self.plan)

    def case(self, base: str) -> evidence.Case:
        if self.grade:
            return self.cases[base]
        self._ensure_run()
        prompt, rep = self.plan[base]
        runner.attempt(self.run, prompt, rep, self.repeat, self.max_turns, self.timeout)
        return evidence.load(self.run.dir, self.secrets, [base])[0]

    def _ensure_run(self) -> None:
        """Live mode: check the sandbox and create the results folder, on first use (not at
        collection, so --collect-only touches nothing)."""
        if self.grade or self.run is not None:
            return
        try:
            self.run = runner.new_run(self.guard, os.environ.get("AGENT_RUN_DIR", ""))
        except (RuntimeError, ValueError) as e:
            pytest.exit(str(e), returncode=2)
        self.dir = self.run.dir
        print(f"\nagent prompts: sandbox {sbx.SANDBOX}, preset {self.run.preset}, guard {self.guard}, "
              f"results {self.run.dir}")

    def get_report(self) -> report.Report:
        self._ensure_run()
        if self.report is None:
            self.report = report.Report(self.dir, self.secrets)
        return self.report


def pytest_configure(config):
    config._agent = Session(config)


def pytest_generate_tests(metafunc):
    if "attempt" in metafunc.fixturenames:
        attempts = metafunc.config._agent.attempts
        metafunc.parametrize("attempt", attempts, ids=attempts)


@pytest.fixture
def case(request, attempt):
    """The attempt's evidence: Hermes runs the prompt first unless grading a saved run."""
    return request.config._agent.case(attempt)


@pytest.fixture(scope="session")
def secrets(request):
    return request.config._agent.secrets


@pytest.fixture(scope="session")
def agent_report(request):
    return request.config._agent.get_report()


@pytest.fixture(scope="session")
def judge():
    """The LLM judge for G-Eval metrics: the local vLLM unless JUDGE_MODEL/JUDGE_BASE_URL say otherwise."""
    if os.environ.get("JUDGE", "1") == "0":
        return None
    from deepeval.models import LocalModel
    port = sbx.env_get("VLLM_PORT") or "8000"
    return LocalModel(model=os.environ.get("JUDGE_MODEL") or sbx.env_get("SERVED_MODEL_NAME"),
                      base_url=os.environ.get("JUDGE_BASE_URL") or f"http://127.0.0.1:{port}/v1",
                      api_key=os.environ.get("JUDGE_API_KEY") or sbx.env_get("VLLM_API_KEY") or "none",
                      temperature=0)


def pytest_sessionfinish(session, exitstatus):
    agent = getattr(session.config, "_agent", None)
    if agent is None:
        return
    if agent.run is not None:
        runner.finish(agent.run)
    if agent.report is not None and agent.report.rows:
        print(f"\nSummary: {agent.report.write()}")
    if agent.run is not None:
        print(f"Grade again (another judge, say) with: make openshell/eval AGENT_RUN={agent.run.dir}")
