"""The iteration loop.

One iteration is a fixed sequence, and the order is the safety property:

    prompt -> agent -> changed paths -> scope -> protected hashes -> commit
           -> guard -> verify -> decide -> keep | reset

Nothing the agent does can reach the metric without passing scope, the protected
hashes and the guard first, and nothing it does survives a rejection.

The agent's *exit code* decides nothing. A timeout or a non-zero exit still
leaves a tree, and that tree is an unvetted candidate like any other: it is
committed, guarded, measured and judged, and is only reverted if the pipeline
rejects it. A keep banked that way carries ``salvaged`` and the agent's exit
code, so a win the agent never got to report is banked instead of thrown away;
a dead agent's *rejection* carries its exit code and the metric it measured,
but no ``salvaged`` — nothing was recovered and banked.

The git-salvage, budget, hypothesis and resume helpers live in the sibling
``loop_git``, ``loop_budget``, ``loop_hypothesis`` and ``loop_resume`` modules;
every name they hold is re-exported here, so ``loop``'s surface is unchanged.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional

from . import __version__
from . import claim as claim_mod
from . import config as config_mod
from . import decide as decide_mod
from . import gitops
from . import ledger as ledger_mod
from . import measure as measure_mod
from . import prompt as prompt_mod
from . import usage as usage_mod

# Re-exported surface: every name the split moved out, plus the shared types.
from .loop_budget import (
    _iteration_reservation,
    _repeats_phrase,
    _require_wall_funds_an_iteration,
    _streak,
    _wall_exhausted,
)
from .loop_core import (
    LOG_TAIL_LIMIT,
    MIN_FUNDED_ITERATIONS,
    PHASES,
    PROMPT_FAILURE_OUTCOMES,
    REFUSALS,
    SETTLED_OUTCOMES,
    VIOLATION_OUTCOMES,
    Emitter,
    Options,
    Progress,
    State,
    _binary_available,
    _cap,
    _incumbent_from,
    _joined_tail,
    _phase_of,
    _require_adapter_binary,
)
from .loop_git import (
    _reset,
    _revert,
    _sweep_artifacts,
    _unlink,
    _untracked_new,
)
from .loop_hypothesis import (
    REFUTED_FILE,
    REFUTED_LIMIT,
    REFUTED_REASON,
    _hypothesis_record,
    _read_refuted,
    _record_refutation,
    _record_settled_claim,
    _refuted_path,
    _sign_match,
    _signed_delta,
)

from .loop_resume import _dry_run, _planned_stops, _resume


def _measurement_of(incumbent: dict) -> measure_mod.Measurement:
    """Rebuild the incumbent's :class:`measure.Measurement` from the ledger.

    The margin needs the incumbent's dispersion, not only its median, so the
    baseline and every kept trial record their raw ``values``. A ledger written
    before those were recorded reconstructs a one-repeat measurement: no sample,
    no spread, so the margin falls back to the configured floor — exactly the
    rule those runs were decided by.
    """
    metric = incumbent.get("metric")
    values = [
        float(value)
        for value in (incumbent.get("values") or ())
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    ]
    if not values and metric is not None:
        values = [float(metric)]
    return measure_mod.Measurement(
        value=None if metric is None else float(metric),
        values=values,
        ok=True,
    )


def _referee_version(cfg) -> str:
    """The referee's identity: a digest of the verify command itself.

    The engine has no separate referee binary — the verify command *is* the
    thing that produces the number a keep is judged on — so its content is the
    referee version. Two runs scored by different commands then carry different
    versions without either of them trusting a hand-written label.
    """
    digest = hashlib.sha256(cfg.verify.encode("utf-8")).hexdigest()
    return "verify:" + digest[:12]


def _model_route(adapter) -> str:
    """Which harness the run drove, as an identifier: the adapter's executable
    *name*. Never a URL, so a route string cannot carry credentials into an
    append-only ledger (``provenance_block`` refuses those outright)."""
    binary = adapter.resolve_binary()
    return os.path.basename(binary) if binary else adapter.name


def _provenance(cfg, adapter) -> Dict[str, str]:
    """The provenance block a keep/discard event owes (PRD 20 SC-evl-3)."""
    return ledger_mod.provenance_block(
        model=adapter.model or f"{adapter.name}:default",
        model_route=_model_route(adapter),
        engine_version=__version__,
        referee_version=_referee_version(cfg),
        profile_path=config_mod.run_json_path(cfg.repo, cfg.state),
        program_sha256=config_mod.program_digest(cfg),
    )


def _append_record(path: str, iteration: int, description: str, patch: str) -> None:
    record = {"iteration": iteration, "description": description, "patch": patch}
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _attempt(
    ledger: ledger_mod.Ledger,
    emit: Emitter,
    progress: Optional[Progress],
    phase: str,
    exit_code: Optional[int] = None,
) -> dict:
    """Record an iteration that ended without settling (PRD 30 SC-mcv-4).

    Written *before* the exception travels on, so the record survives a run
    that leaves no trial event behind: an unexpected failure, or a signal, would
    otherwise vanish from the ledger entirely and the totals would read as
    complete. A guard rejection never reaches here — it settled, as
    ``guard_failed``, and settled events carry their cost directly. Nor does a
    refusal (``loop.REFUSALS``): the engine declined to proceed and said why, so
    the history it refuses to work on is left exactly as it found it.
    """
    cost = progress.cost() if progress is not None else {
        "tokens": None,
        "wall_seconds": 0.0,
    }
    event = ledger.append(
        {
            "type": "attempt",
            "phase": phase if phase in PHASES else "agent",
            "exit_code": exit_code,
            "cost": cost,
        }
    )
    emit(event)
    return event


def _baseline(cfg, ledger: ledger_mod.Ledger, state: State, emit: Emitter) -> None:
    before = gitops.status_paths(cfg.repo)
    try:
        guard_ok, guard_log = measure_mod.run_guard(cfg)
        if not guard_ok:
            raise config_mod.ConfigError(
                "guard fails at baseline: " + (guard_log.splitlines() or [""])[-1]
            )
        measurement = measure_mod.measure(cfg)
        if not measurement.ok:
            raise config_mod.ConfigError(
                "verify produced no metric at baseline: "
                + (measurement.log_tail.splitlines() or [""])[-1]
            )
    finally:
        # A verify that writes an artifact must not leave it behind: the tree is
        # a precondition for the very next step (and for the next invocation).
        _sweep_artifacts(cfg, before)
    commit = gitops.head(cfg.repo)
    event = ledger.append(
        {
            "type": "baseline",
            "metric": measurement.value,
            "values": measurement.values,
            "commit": commit,
            "direction": cfg.direction,
            "noise_floor": cfg.noise_floor,
            "guard": cfg.guard,
            "verify": cfg.verify,
            "seconds": round(measurement.seconds, 3),
            "raw": measurement.raw[:1000],
        }
    )
    state.baseline = event
    state.incumbent = {
        "metric": measurement.value,
        "commit": commit,
        "values": list(measurement.values),
    }
    emit(event)


def _one_iteration(
    cfg, adapter, state: State, iteration: int, opts: Options,
    last_failure_log: str = "", progress: Optional[Progress] = None,
) -> dict:
    """Run one candidate through the whole pipeline; return the trial fields.

    ``progress`` is the iteration's own clock and stage, owned by the caller so
    that a death inside here still reports *where* it died (see ``_attempt``).
    Everything before the guard is the ``agent`` phase: the candidate is what is
    being handled there.
    """
    repo = cfg.repo
    incumbent = state.incumbent
    if incumbent is None:  # the baseline phase always sets it
        raise config_mod.ConfigError("no baseline in the ledger — cannot iterate")
    progress = Progress() if progress is None else progress
    fields: Dict[str, object] = {
        "iteration": iteration,
        "direction": cfg.direction,
        "noise_floor": cfg.noise_floor,
        "metric": None,
        "values": [],
        "commit": None,
        "guard": None,
        "description": f"iteration {iteration}",
        "log_tail": "",
        "raw": "",
        # Cost is recorded even when it is unknown (PRD 20 SC-evl-6): a JSON null
        # says "not exposed" where a 0 would claim the agent was free.
        "agent_tokens": None,
        "agent_api_calls": None,
    }
    # The agent's pre-registered claim, read once from its transcript. ``None``
    # with the flag off, so nothing below can record one by accident.
    claim: Optional[dict] = None

    # Provenance is built *before* anything is committed: nothing in the block
    # depends on the commit sha, and a failure here must abort on a clean tree
    # rather than after HEAD moved to a candidate no event records.
    provenance = _provenance(cfg, adapter)

    def done(outcome: str, **extra) -> dict:
        fields.update(extra)
        fields["outcome"] = outcome
        if outcome in SETTLED_OUTCOMES:
            # Cost rides *beside* the verdict and never feeds it: the same trial
            # with or without usage settles identically (PRD 30 SC-mcv-3), and a
            # null ``tokens`` says "not reported", never "free".
            fields["cost"] = progress.cost()
        if opts.hypotheses and outcome in SETTLED_OUTCOMES:
            fields["hypothesis"] = _hypothesis_record(
                claim, fields.get("metric"), incumbent.get("metric"), cfg.direction
            )
        return fields

    prompt = prompt_mod.build_prompt(
        cfg,
        prompt_mod.PromptState(
            baseline=(state.baseline or {}).get("metric"),
            incumbent=incumbent["metric"],
            incumbent_commit=incumbent["commit"],
            trials=state.trials,
            last_failure_log=last_failure_log,
            hypotheses=opts.hypotheses,
        ),
    )
    # What the tree looked like before the agent ran: only the delta is the
    # agent's, so only the delta can be a scope violation. An artifact an
    # earlier phase left behind is not this iteration's edit.
    before_agent = set(gitops.status_paths(repo))
    ignored_before = gitops.ignored_snapshot(repo, cfg.scope)
    try:
        result = adapter.run(
            prompt, repo, opts.agent_timeout, iteration=iteration, state=cfg.state_dir
        )
    except (FileNotFoundError, PermissionError) as exc:
        # The preflight passed but the executable was gone (or not executable)
        # when the fork happened. That is still an outcome, not a traceback.
        _revert(cfg, incumbent["commit"])
        progress.exit_code = 127
        fields["log_tail"] = _cap(f"agent could not be started: {exc}")
        fields["description"] = f"iteration {iteration} (could not start)"
        return done("agent_error", exit_code=127)
    # The harness transcript is the only place a token count can come from, and
    # ``None`` — no usage line anywhere — is recorded as such, never as 0.
    progress.tokens = usage_mod.tokens_from_transcript(result.output_tail)
    progress.exit_code = result.exit_code
    fields["log_tail"] = _cap(result.output_tail)
    if opts.hypotheses:
        claim = claim_mod.claim_from_transcript(result.output_tail)
    fields["description"] = result.description
    fields["agent_seconds"] = round(result.seconds, 3)

    ignored_changed, ignored_added = gitops.ignored_delta(
        ignored_before, gitops.ignored_snapshot(repo, cfg.scope)
    )

    # A dead agent is not a dead candidate: a non-zero exit used to revert the
    # tree *unread*, discarding work the verify would have kept. It now falls
    # through the same pipeline; only the *reporting* differs, below.
    dead = not result.ok

    def rejected(outcome: str, **extra) -> dict:
        """Report a pipeline rejection as what actually happened.

        With a live agent this is the outcome the pipeline chose. With a dead
        one the pipeline still decides *keep or not* — and a keep is banked by
        the caller — but every rejection stays an ``agent_error``: the agent
        died, whatever the tree it left would have scored, and a record that
        read ``discard`` would claim a judgement nobody made. A violation keeps
        its own name; it is about the tree, not about the score. The measured
        ``metric``/``values`` fields ride along untouched, so the orphan tree's
        score is on the record even when it is reverted, and no provenance block
        is owed because no keep was adjudicated.

        ``agent_exit_code`` rides along on every dead rejection — the death is
        a fact about the iteration. ``salvaged`` does not: it marks a
        measurement the engine recovered and *banked*, so only a keep carries
        it. Stamped on every death, it read as "value recovered" where the tree
        had measured nothing at all.
        """
        if not dead:
            return done(outcome, **extra)
        if outcome in VIOLATION_OUTCOMES:
            return done(outcome, agent_exit_code=result.exit_code, **extra)
        extra.pop("provenance", None)
        return done(
            "agent_error",
            exit_code=result.exit_code,
            agent_exit_code=result.exit_code,
            **extra,
        )

    if ignored_changed or ignored_added:
        # `git status` cannot see an ignored path, so a write to one inside the
        # scope used to read as `no_change` and survive the revert unguarded.
        _revert(cfg, incumbent["commit"], extra_untracked=ignored_added)
        return rejected(
            "scope_violation",
            paths=sorted(set(ignored_changed) | set(ignored_added))[:20],
            reason="ignored file changed",
        )

    changed = [path for path in gitops.status_paths(repo) if path not in before_agent]
    if not changed:
        # Nothing of the agent's is left, but the helper still runs: it is the
        # loop's single way back to the incumbent, and it is what makes
        # "no_change" a statement about the tree rather than about git's view.
        _revert(cfg, incumbent["commit"])
        return rejected("no_change")

    outside = [p for p in changed if not config_mod.under_scope(p, cfg.scope)]
    if outside:
        _revert(cfg, incumbent["commit"])
        return rejected("scope_violation", paths=outside[:20])

    mismatched = config_mod.protected_mismatches(cfg)
    if mismatched:
        _revert(cfg, incumbent["commit"])
        return rejected("protected_violation", paths=mismatched)

    gitops.add(repo, changed)
    patch = gitops.staged_diff(repo, incumbent["commit"]) if opts.record else None
    commit = gitops.commit_staged(
        repo, f"autoresearch: iter {iteration}: {fields['description']}"
    )
    fields["commit"] = commit
    if opts.record:
        _append_record(opts.record, iteration, fields["description"], patch or "")

    # Anything that appears from here on was written by guard/verify, and is
    # swept before the next iteration so it is not mistaken for an agent edit.
    before_measure = gitops.status_paths(repo)
    progress.phase = "guard"
    guard_ok, guard_log = measure_mod.run_guard(cfg)
    fields["guard"] = "pass" if guard_ok else "fail"
    if not guard_ok:
        _revert(cfg, incumbent["commit"])
        fields["log_tail"] = (
            _joined_tail(fields["log_tail"], guard_log)
            if dead
            else _cap(guard_log or fields["log_tail"])
        )
        return rejected("guard_failed")

    progress.phase = "measure"
    measurement = measure_mod.measure(cfg)
    fields["values"] = measurement.values
    fields["metric"] = measurement.value
    fields["raw"] = measurement.raw[:1000]
    fields["seconds"] = round(measurement.seconds, 3)
    if not measurement.ok:
        _revert(cfg, incumbent["commit"])
        fields["log_tail"] = (
            _joined_tail(fields["log_tail"], measurement.log_tail)
            if dead
            else _cap(measurement.log_tail or fields["log_tail"])
        )
        return rejected("crash")

    # The rule (PRD 20 SC-evl-2): beat the *margin*, ``max(floor, Z * SE)``;
    # inside it is ``inconclusive``, not a coin-flip keep. The relative floor
    # keeps ``margin >= floor``, so every margin keep was legal.
    incumbent_measurement = _measurement_of(incumbent)
    # One margin, one answer: the threshold is computed once and handed back as
    # an absolute floor. With the default quantile the call carries no extra
    # keyword, so it stays literally the call it has always been (SC-hyp-1).
    quantile_kwargs = (
        {}
        if opts.margin_quantile == decide_mod.QUANTILE_Z
        else {"quantile_name": opts.margin_quantile}
    )
    threshold = decide_mod.margin(
        measurement,
        incumbent_measurement,
        cfg.noise_floor,
        mode="relative",
        **quantile_kwargs,
    )
    verdict = decide_mod.decide_with_margin(
        measurement, incumbent_measurement, cfg.direction, threshold
    )
    # What the loop applied, not what a reader would recompute: the event
    # records the margin, the dispersion behind it and the quantile it was
    # gated by, so replay re-derives the same number (PRD 32 SC-lpd-3..4).
    judged = {
        "repeats": measurement.repeats,
        "spread": measurement.spread,
        "honest": measurement.honest,
        "se": measure_mod.standard_error_of_difference(
            measurement, incumbent_measurement
        ),
        "margin": threshold,
        "margin_quantile": opts.margin_quantile,
    }

    if verdict == decide_mod.KEEP:
        state.incumbent = {
            "metric": measurement.value,
            "commit": commit,
            "values": list(measurement.values),
        }
        _sweep_artifacts(cfg, before_measure)
        # A keep is the only outcome that recovers and *banks* a measurement,
        # so it is the only one that may claim salvage.
        salvaged = (
            {"salvaged": True, "agent_exit_code": result.exit_code} if dead else {}
        )
        return done("keep", provenance=provenance, **judged, **salvaged)

    _revert(cfg, incumbent["commit"])
    if verdict == decide_mod.INCONCLUSIVE:
        # Reverted exactly like a discard: the margin could not separate the two
        # runs, so the candidate is not kept — and no provenance block is owed,
        # because no claim about the candidate was made.
        return rejected(decide_mod.INCONCLUSIVE, **judged)
    return rejected("discard", provenance=provenance, **judged)


def run(cfg, adapter, ledger: ledger_mod.Ledger, opts: Options, emit: Emitter) -> int:
    """Drive the loop to a stop condition; return the process exit code."""
    started = time.monotonic()
    events = ledger.read()
    problems = ledger_mod.validate(events) if events else []
    if problems:
        raise ledger_mod.LedgerError("; ".join(problems))
    state = State.from_events(events)

    config_mod.require_clean(cfg.repo, what="working tree")

    # Before the baseline and before a dry run: a wall that cannot fund one
    # iteration is a broken invocation, and refusing here keeps the documented
    # invocation from measuring a baseline and exiting 0 having done nothing.
    _require_wall_funds_an_iteration(cfg, opts)

    if opts.dry_run:
        return _dry_run(cfg, adapter, state, opts, emit)

    # Preflight the harness before the baseline: an agent that cannot be
    # executed is a broken invocation, and measuring first would record a
    # baseline for a run that can never iterate.
    _require_adapter_binary(adapter)

    if state.baseline is None:
        try:
            _baseline(cfg, ledger, state, emit)
        except KeyboardInterrupt:
            # Ctrl-C before any baseline: no incumbent to restore, and a stop
            # event without a baseline would make the ledger unreplayable, so
            # nothing is recorded and the next invocation measures again.
            emit.note("interrupted during the baseline — nothing was recorded")
            return 0
        incumbent = state.incumbent
        if incumbent is not None and decide_mod.target_met(
            incumbent["metric"], cfg.target, cfg.direction
        ):
            return _finish(cfg, ledger, state, emit, "target", 0)

    if state.incumbent is None:
        raise config_mod.ConfigError(
            "the ledger has no baseline — cannot determine an incumbent"
        )
    incumbent_commit = state.incumbent["commit"]

    current = gitops.head(cfg.repo)
    if current != incumbent_commit:
        raise config_mod.ConfigError(
            f"HEAD is {current[:7]} but the incumbent is "
            f"{str(incumbent_commit)[:7]} — check out the incumbent or "
            "start a new run; the engine will not reset your worktree silently"
        )
    config_mod.require_clean(cfg.repo, what="working tree")

    # Starting a stopped run again *resumes* it: the resume event supersedes the
    # final stop (see ledger.validate) and is written only after every
    # precondition passed, so a refused invocation never touches the history.
    _resume(cfg, ledger, events, state, emit)

    iteration = state.next_iteration
    last_log = ""
    last_failure = ""

    try:
        while True:
            if _wall_exhausted(cfg, opts, started):
                return _finish(
                    cfg, ledger, state, emit, "max_wall", iteration - 1,
                    opts=opts, started=started,
                )
            if iteration > opts.max_iterations:
                return _finish(cfg, ledger, state, emit, "max_iterations", iteration - 1)

            progress = Progress()
            try:
                trial = _one_iteration(
                    cfg, adapter, state, iteration, opts, last_failure,
                    progress=progress,
                )
            except KeyboardInterrupt:
                # The iteration died mid-flight. Record what it had spent and
                # where, then let the loop's own interrupt path restore the
                # worktree and close the segment.
                _attempt(ledger, emit, progress, "interrupted")
                raise
            except REFUSALS:
                # A refusal is not an unsettled attempt: the engine declined to
                # proceed and said why, with its own exit code.
                raise
            except Exception:
                # An unexpected failure settles nothing, so it leaves a row of
                # its own: a silent gap in the totals is the defect this record
                # exists to remove. The exception still travels on untouched.
                _attempt(
                    ledger, emit, progress, _phase_of(progress),
                    progress.exit_code,
                )
                raise
            # The tail is *stored*, capped, so it is both in the ledger and in
            # last_agent.log — an operator reading the history sees what the
            # agent said, without the history growing without bound.
            trial["log_tail"] = _cap(str(trial.get("log_tail") or ""))
            last_log = trial["log_tail"] or last_log
            if trial.get("outcome") in PROMPT_FAILURE_OUTCOMES and last_log:
                # The next attempt is told *why* this one failed — the agent's
                # own output, the guard's, or the verify's; dropping it made the
                # next attempt repeat the same mistake.
                last_failure = last_log
            event = ledger.append({"type": "trial", **trial})
            _record_settled_claim(cfg, event)
            state.trials.append(event)
            _write_log(cfg, last_log)
            emit(event)

            reason = _stop_reason(cfg, state, opts, iteration, started)
            if reason:
                return _finish(
                    cfg, ledger, state, emit, reason, iteration,
                    opts=opts, started=started,
                )
            iteration += 1
    except KeyboardInterrupt:
        _revert(cfg, state.incumbent["commit"])
        emit.note("interrupted — worktree restored to the incumbent")
        return _finish(cfg, ledger, state, emit, "interrupted", iteration - 1)


def _stop_reason(cfg, state: State, opts: Options, iteration: int, started: float) -> Optional[str]:
    if decide_mod.target_met(
        (state.incumbent or {}).get("metric"), cfg.target, cfg.direction
    ):
        return "target"
    if _streak(state.trials, lambda t: t.get("outcome") in ledger_mod.CRASH_OUTCOMES) >= opts.max_crashes:
        return "max_crashes"
    if _streak(state.trials, lambda t: t.get("outcome") != "keep") >= opts.plateau:
        return "plateau"
    if iteration >= opts.max_iterations:
        return "max_iterations"
    if _wall_exhausted(cfg, opts, started):
        return "max_wall"
    return None


def _write_log(cfg, log_tail: str) -> None:
    try:
        path = Path(cfg.state_dir) / config_mod.LAST_AGENT_LOG
        path.write_text(_cap(log_tail) + "\n", encoding="utf-8")
    except OSError:
        pass


def _finish(
    cfg, ledger: ledger_mod.Ledger, state: State, emit: Emitter, reason: str,
    iteration: int, *, opts: Optional[Options] = None, started: Optional[float] = None,
) -> int:
    """Append the final stop and, for a wall stop, say why in one line.

    The stop event carries the reason for a script; the note is for the human
    reading the run output, who otherwise sees "max_wall" and has to recompute
    the reservation to believe it.
    """
    event = ledger.append(
        {
            "type": "stop",
            "reason": reason,
            "iteration": iteration,
            "metric": state.incumbent["metric"] if state.incumbent else None,
            "commit": state.incumbent["commit"] if state.incumbent else None,
        }
    )
    emit(event)
    if reason == "max_wall" and opts is not None and started is not None:
        emit.note(
            f"wall: {time.monotonic() - started:.0f}s of {opts.max_wall:g}s spent; "
            f"one iteration reserves {_iteration_reservation(cfg, opts):g}s "
            f"(agent {opts.agent_timeout:g}s + guard {cfg.guard_timeout:g}s + "
            f"{_repeats_phrase(cfg.repeats)} × verify {cfg.verify_timeout:g}s) — "
            f"not starting iteration {iteration + 1}"
        )
    return 0
