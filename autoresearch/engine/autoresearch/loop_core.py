"""Shared types and small helpers for the iteration loop.

Extracted from ``loop.py`` so the driver, the git-salvage, budget, hypothesis
and resume helpers can each live in a module under the 40 KB cap. Every name
here is re-exported by ``loop``; no behaviour moved.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import config as config_mod
from . import decide as decide_mod
from . import gitops
from . import ledger as ledger_mod

#: Longest log tail kept. The tail is *stored* — in the ledger and in
#: ``last_agent.log`` — so an agent that prints a megabyte must not grow the
#: ledger by a megabyte per iteration.
LOG_TAIL_LIMIT = 4000


#: Fewest iterations a wall must fund. Below this the wall is a broken
#: invocation, not a bound: the loop would measure a baseline it can never
#: iterate on and exit 0, which reads as success and is not.
MIN_FUNDED_ITERATIONS = 1


#: Outcomes whose log tail explains a failure, and so is worth showing the next
#: attempt: the agent's own output, the guard's, or the verify's.
PROMPT_FAILURE_OUTCOMES = ("agent_error", "guard_failed", "crash")


#: Outcomes that describe a *violation* rather than a judgement of a score. A
#: dead agent that leaves one keeps its specific name: "the tree went outside
#: the scope" is a fact the record must not bury under ``agent_error``.
VIOLATION_OUTCOMES = ("scope_violation", "protected_violation")


#: The outcomes that settle a trial: a verdict was reached about a candidate.
#: Only these carry a claim, and only these can refute one (PRD 29 SC-hyp-5).
#: Defined by the ledger, which is what holds them to the numbers beside them.
SETTLED_OUTCOMES = ledger_mod.SETTLED_OUTCOMES


#: The stages an iteration passes through, as an ``attempt`` event names the one
#: it died in: ``agent`` is where every iteration starts (scope, protected
#: hashes, commit), and ``interrupted`` is the signal that killed one.
PHASES = ("agent", "measure", "guard", "interrupted")


#: The exceptions the CLI reports as a *refusal* — a declared exit code and one
#: error line, never a traceback. A refused invocation never touches the history,
#: so it leaves no ``attempt`` row: it is the engine declining, not a death.
REFUSALS = (config_mod.ConfigError, ledger_mod.LedgerError, gitops.GitError)


@dataclass
class Options:
    max_iterations: int = 10
    plateau: int = 5
    max_wall: float = 0.0
    agent_timeout: float = 900.0
    max_crashes: int = 3
    record: Optional[str] = None
    dry_run: bool = False
    json_output: bool = False
    #: PRD 29 opt-ins: ask for and record a claim, and which quantile gates the
    #: margin. Both default to the behaviour every existing run was decided by.
    hypotheses: bool = False
    margin_quantile: str = decide_mod.QUANTILE_Z


@dataclass
class State:
    """The loop's derived view of the ledger."""

    baseline: Optional[dict] = None
    incumbent: Optional[dict] = None
    trials: List[dict] = field(default_factory=list)

    @classmethod
    def from_events(cls, events: Sequence[dict]) -> "State":
        state = cls()
        for event in events:
            kind = event.get("type")
            if kind == "baseline":
                state.baseline = event
                state.incumbent = _incumbent_from(event)
            elif kind == "trial":
                state.trials.append(event)
                if event.get("outcome") == "keep":
                    state.incumbent = _incumbent_from(event)
        return state

    @property
    def next_iteration(self) -> int:
        return max((int(t.get("iteration", 0)) for t in self.trials), default=0) + 1


@dataclass
class Progress:
    """One iteration in flight: its own clock, its stage, its harness cost.

    ``started`` is read from the loop's monotonic clock on the iteration's first
    line, so ``wall_seconds`` is this trial's own elapsed time — not a second
    timer invented beside the one the loop already reads.

    ``phase`` is the stage running *now*. It is what an ``attempt`` event
    reports when the iteration dies there, because "which stage" is the only
    thing that makes an unsettled run diagnosable after the fact. ``tokens`` is
    whatever the harness transcript reported, read once per iteration and never
    guessed: ``None`` here is recorded as a JSON null.
    """

    started: float = field(default_factory=time.monotonic)
    phase: str = "agent"
    tokens: Optional[int] = None
    exit_code: Optional[int] = None

    def cost(self) -> Dict[str, object]:
        """This trial's cost: tokens when reported, always a measured wall."""
        return {
            "tokens": self.tokens,
            "wall_seconds": round(time.monotonic() - self.started, 3),
        }


def _incumbent_from(event: dict) -> dict:
    """The incumbent as the ledger recorded it: metric, commit, and the raw
    measured values.

    The values are not decoration: the margin compares the candidate against the
    incumbent's *dispersion* as well as its median, so a replay (or a resumed
    run) must be able to rebuild the incumbent's measurement without re-running
    the verify command.
    """
    return {
        "metric": event.get("metric"),
        "commit": event.get("commit"),
        "values": list(event.get("values") or []),
    }


class Emitter:
    """Human lines, or one JSON object per event."""

    def __init__(self, json_output: bool = False, stream=None):
        self.json_output = json_output
        self.stream = stream or sys.stdout

    def note(self, text: str) -> None:
        if not self.json_output:
            print(text, file=self.stream, flush=True)

    def __call__(self, event: dict) -> None:
        if self.json_output:
            print(json.dumps(event, sort_keys=True), file=self.stream, flush=True)
            return
        print(self.human(event), file=self.stream, flush=True)

    @staticmethod
    def human(event: dict) -> str:
        kind = event.get("type")
        if kind == "baseline":
            return (
                f"baseline: {event.get('metric')} "
                f"(commit {str(event.get('commit'))[:7]})"
            )
        if kind == "trial":
            metric = event.get("metric")
            shown = "n/a" if metric is None else f"{metric:g}"
            commit = event.get("commit")
            return (
                f"iter {event.get('iteration')}: {event.get('outcome')} "
                f"metric={shown} commit={(commit or '-')[:7]} — {event.get('description')}"
            )
        if kind == "stop":
            return (
                f"stop: {event.get('reason')} after {event.get('iteration')} iteration(s) "
                f"(incumbent {event.get('metric')} at {str(event.get('commit'))[:7]})"
            )
        if kind == "resume":
            return (
                f"resume: continuing after stop {event.get('after')!r} from iteration "
                f"{event.get('iteration')} (incumbent {event.get('metric')} at "
                f"{str(event.get('commit'))[:7]})"
            )
        if kind == "attempt":
            cost = event.get("cost")
            priced = cost if isinstance(cost, dict) else {}
            seconds = priced.get("wall_seconds", 0)
            return (
                f"attempt: unsettled in the {event.get('phase')} phase after "
                f"{seconds}s (exit {event.get('exit_code')}) — "
                "no verdict was reached"
            )
        return f"{kind}: {json.dumps(event, sort_keys=True)}"


def _binary_available(binary: str) -> bool:
    """True when ``binary`` is on ``PATH`` or is an executable path itself."""
    if shutil.which(binary):
        return True
    path = Path(binary)
    try:
        return path.is_file() and os.access(path, os.X_OK)
    except OSError:
        return False


def _require_adapter_binary(adapter) -> None:
    """Fail as a config error when the harness binary cannot be executed.

    The dry run preflights this, but so must a real run: a missing binary is a
    precondition error (exit 2), not an agent failure, and it must be caught
    *before* the baseline is measured so a run that cannot start leaves no
    baseline behind.
    """
    binary = adapter.resolve_binary()
    if binary is None or _binary_available(binary):
        return
    raise config_mod.ConfigError(f"adapter binary {binary!r} is not on PATH")


def _cap(text: str, limit: int = LOG_TAIL_LIMIT) -> str:
    """Keep the last ``limit`` characters of a log tail."""
    text = text or ""
    return text if len(text) <= limit else text[-limit:]


def _joined_tail(agent_tail: str, phase_tail: str) -> str:
    """The agent's tail followed by a later phase's, capped.

    Only used when the agent died: its tail is the sole record of *why* the tree
    was left unverified (the adapter writes ``agent timeout after Ns`` into it),
    so a guard failure or a verify traceback is appended to it rather than
    allowed to replace it.
    """
    parts = [part for part in (agent_tail, phase_tail) if part]
    return _cap("\n".join(parts))


def _phase_of(progress: Optional[Progress]) -> str:
    """The stage to blame for a death: a known one, else ``agent``.

    ``agent`` is where every iteration starts, so an unknown phase is not
    guessed at from the traceback — it falls back to the beginning.
    """
    phase = getattr(progress, "phase", None)
    return phase if phase in PHASES else "agent"
