"""Budget and wall arithmetic: the reservation an iteration can still owe."""

from __future__ import annotations

import math
import time
from typing import Sequence

from . import config as config_mod
from .loop_core import MIN_FUNDED_ITERATIONS, Options


def _streak(trials: Sequence[dict], predicate) -> int:
    count = 0
    for trial in reversed(list(trials)):
        if predicate(trial):
            count += 1
        else:
            break
    return count


def _repeats_phrase(repeats: int) -> str:
    """``3 repeats`` / ``1 repeat`` — a count and its noun agree.

    ``--repeats 1`` is legal (a single arm), and the preflight and the wall note
    both quote the reservation to a human: "1 repeats × verify" reads as a bug
    in the arithmetic rather than a choice the operator made.
    """
    count = int(repeats)
    return f"{count} repeat" if count == 1 else f"{count} repeats"


def _iteration_reservation(cfg, opts: Options) -> float:
    """Seconds one iteration can still owe once the wall check has passed.

    The agent's own timeout, then the guard, then the verify — which runs
    ``repeats`` times, so the worst case is ``agent_timeout + guard_timeout +
    repeats × verify_timeout`` (3300 s at the shipped defaults: 900 + 600 +
    3 × 600). A fixed tail under-reserved any repeat-multiplied verify, so the
    number is derived from the run's own config rather than guessed.
    """
    return (
        float(opts.agent_timeout)
        + float(cfg.guard_timeout)
        + int(cfg.repeats) * float(cfg.verify_timeout)
    )


def _require_wall_funds_an_iteration(cfg, opts: Options) -> None:
    """Refuse a wall that cannot pay for :data:`MIN_FUNDED_ITERATIONS` iteration.

    ``_wall_exhausted`` taken to ``elapsed = 0``: a wall at or below the
    reservation would measure a baseline, find iteration 1 unaffordable and
    exit 0 — a documented invocation that silently does nothing. That is a
    precondition error (exit 2) naming the smallest usable wall, raised before
    the baseline so no baseline-only ledger is left behind.
    """
    reservation = _iteration_reservation(cfg, opts)
    if not opts.max_wall or opts.max_wall > reservation * MIN_FUNDED_ITERATIONS:
        return
    minimum = math.ceil(reservation * MIN_FUNDED_ITERATIONS) + 1
    raise config_mod.ConfigError(
        f"--max-wall {opts.max_wall:g}s cannot fund even "
        f"{MIN_FUNDED_ITERATIONS} iteration: one reserves {reservation:g}s "
        f"(agent timeout {opts.agent_timeout:g}s + guard {cfg.guard_timeout:g}s "
        f"+ {_repeats_phrase(cfg.repeats)} × verify {cfg.verify_timeout:g}s) — the "
        f"smallest usable wall is {minimum}s; pass --max-wall 0 for unlimited"
    )


def _wall_exhausted(cfg, opts: Options, started: float) -> bool:
    """True when the wall cannot fund another whole iteration.

    Two clauses, one rule. The first is the wall itself; the second is the
    budget the iteration would *need*, :func:`_iteration_reservation`, so the
    loop stops with a measured, decided iteration behind it instead of being
    killed by whoever set ``timeout`` on the engine. Unset (``0``) means
    unlimited, and is left exactly as it was.

    The check runs between iterations, never inside one: a wall stop therefore
    always follows a settled trial and owes no ``attempt`` row. An iteration
    that overruns the wall is still measured and judged — stopping it halfway
    would throw away work the reservation only estimated.
    """
    if not opts.max_wall:
        return False
    elapsed = time.monotonic() - started
    return (
        elapsed >= opts.max_wall
        or elapsed + _iteration_reservation(cfg, opts) >= opts.max_wall
    )
