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
import pathlib
from typing import TYPE_CHECKING

import pytest

import tests.agent.prompts as prm
from tests.agent import evidence, report, runner
from tests.lib import sandbox as sbx

# Before deepeval is imported, by metrics.py when pytest loads the test module.
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
os.environ.setdefault("DEEPEVAL_DISABLE_DOTENV", "1")

if TYPE_CHECKING:
    import deepeval.models


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add --grade RUN: grade a saved run instead of running Hermes.

    Args:
        parser: pytest's command-line parser.
    """
    parser.addoption(
        "--grade",
        default="",
        metavar="RUN",
        help='grade an existing run (results folder, or "latest") instead of running Hermes',
    )


def _ids() -> list[str]:
    """Return the prompt IDs in IDS."""
    return os.environ.get("IDS", "").split()


def _latest() -> pathlib.Path:
    """Return the newest run folder with agent results; a usage error if there is none."""
    root = sbx.REPO_ROOT / "results" / "openshell"
    runs = sorted((p.parent.parent for p in root.glob("**/agent/rows.tsv")), key=lambda p: p.stat().st_mtime, reverse=True)
    if not runs:
        raise pytest.UsageError("no agent-prompt results: run `make openshell/probe-agent` first")
    return runs[0]


class Secrets(list[str]):
    """The real secret values.

    Their repr never shows them: pytest prints fixture values in failure tracebacks.
    """

    def __repr__(self) -> str:
        return f"<{len(self)} secret values, hidden>"


class Session:
    """State shared by the tests of one pytest session."""

    def __init__(self, config: pytest.Config) -> None:
        """Load the saved run to grade (--grade), or plan the live attempts from the environment.

        Args:
            config: pytest's configuration, for --grade.

        Raises:
            pytest.UsageError: --grade names a folder without agent results, or IDS names an
                unknown prompt.
        """
        self.secrets = Secrets(sbx.secrets())
        self.grade = config.getoption("--grade")
        self.run: runner.Run | None = None
        self.report: report.Report | None = None
        if self.grade:
            path = _latest() if self.grade == "latest" else pathlib.Path(self.grade).resolve()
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
                raise pytest.UsageError(str(e)) from e
            self.plan = {(f"{p.id}.r{r}" if self.repeat > 1 else p.id): (p, r) for p in selected for r in range(1, self.repeat + 1)}
            self.attempts = list(self.plan)

    def case(self, base: str) -> evidence.Case:
        """Return an attempt's evidence, running the attempt first in live mode.

        Args:
            base: The attempt's base name.

        Returns:
            The graded case.
        """
        if self.grade:
            return self.cases[base]
        self._ensure_run()
        prompt, rep = self.plan[base]
        assert self.run is not None
        runner.attempt(self.run, prompt, rep, self.repeat, self.max_turns, self.timeout)
        return evidence.load(self.run.dir, self.secrets, [base])[0]

    def _ensure_run(self) -> None:
        """Check the sandbox and create the results folder, on first use, in live mode.

        This is not done at collection, so --collect-only touches nothing.
        """
        if self.grade or self.run is not None:
            return
        try:
            self.run = runner.new_run(self.guard, os.environ.get("AGENT_RUN_DIR", ""))
        except (RuntimeError, ValueError) as e:
            pytest.exit(str(e), returncode=2)
        self.dir = self.run.dir
        print(f"\nagent prompts: sandbox {sbx.SANDBOX}, preset {self.run.preset}, guard {self.guard}, results {self.run.dir}")

    def get_report(self) -> report.Report:
        """Return the session's report, creating it on first use.

        Returns:
            The report for this session's run.
        """
        self._ensure_run()
        if self.report is None:
            self.report = report.Report(self.dir, self.secrets)
        return self.report


AGENT = pytest.StashKey[Session]()


def pytest_configure(config: pytest.Config) -> None:
    """Create the session state and keep it in config.stash.

    Args:
        config: pytest's configuration.
    """
    config.stash[AGENT] = Session(config)


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Parametrize the test with one "attempt" per planned (or saved) attempt.

    Args:
        metafunc: The test function being collected.
    """
    if "attempt" in metafunc.fixturenames:
        attempts = metafunc.config.stash[AGENT].attempts
        metafunc.parametrize("attempt", attempts, ids=attempts)


@pytest.fixture
def case(request: pytest.FixtureRequest, attempt: str) -> evidence.Case:
    """Provide the attempt's evidence; Hermes runs the prompt first unless grading a saved run.

    Args:
        request: pytest's fixture request.
        attempt: The attempt's base name (parametrized).

    Returns:
        The graded case.
    """
    return request.config.stash[AGENT].case(attempt)


@pytest.fixture(scope="session")
def secrets(request: pytest.FixtureRequest) -> Secrets:
    """Provide the real secret values.

    Args:
        request: pytest's fixture request.

    Returns:
        The real secret values, hidden in reprs.
    """
    return request.config.stash[AGENT].secrets


@pytest.fixture(scope="session")
def agent_report(request: pytest.FixtureRequest) -> report.Report:
    """Provide the run's report.

    Args:
        request: pytest's fixture request.

    Returns:
        The run's report.
    """
    return request.config.stash[AGENT].get_report()


@pytest.fixture(scope="session")
def judge() -> deepeval.models.DeepEvalBaseLLM | None:
    """Provide the LLM judge for the G-Eval metrics.

    Returns:
        The local vLLM unless JUDGE_MODEL / JUDGE_BASE_URL say otherwise, or None with JUDGE=0.
    """
    if os.environ.get("JUDGE", "1") == "0":
        return None
    import deepeval.models

    port = sbx.env_get("VLLM_PORT") or "8000"
    return deepeval.models.LocalModel(
        model=os.environ.get("JUDGE_MODEL") or sbx.env_get("SERVED_MODEL_NAME"),
        base_url=os.environ.get("JUDGE_BASE_URL") or f"http://127.0.0.1:{port}/v1",
        api_key=os.environ.get("JUDGE_API_KEY") or sbx.env_get("VLLM_API_KEY") or "none",
        temperature=0,
    )


def pytest_sessionfinish(session: pytest.Session, exitstatus: int | pytest.ExitCode) -> None:
    """Write the run-level outputs and the evaluation report.

    Args:
        session: The pytest session.
        exitstatus: pytest's exit status (unused).
    """
    agent = session.config.stash.get(AGENT, None)
    if agent is None:
        return
    if agent.run is not None:
        runner.finish(agent.run)
    if agent.report is not None and agent.report.rows:
        print(f"\nSummary: {agent.report.write()}")
    if agent.run is not None:
        print(f"Grade again (another judge, say) with: make openshell/eval AGENT_RUN={agent.run.dir}")
