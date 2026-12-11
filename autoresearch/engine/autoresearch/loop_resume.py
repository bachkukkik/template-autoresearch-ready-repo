"""Dry run, planned stops and ledger resume: the pre-iteration surface."""

from __future__ import annotations

import json
import shutil
from typing import List, Sequence

from . import config as config_mod
from . import gitops
from . import ledger as ledger_mod
from . import measure as measure_mod
from . import prompt as prompt_mod
from .loop_core import Emitter, Options, State
from .loop_git import _sweep_artifacts


def _planned_stops(cfg, opts: Options) -> List[str]:
    stops: List[str] = []
    if cfg.target is not None:
        op = "<=" if cfg.direction == "lower" else ">="
        stops.append(f"target {op} {cfg.target:g}")
    stops.append(f"plateau {opts.plateau} consecutive non-keeps")
    stops.append(f"max-iterations {opts.max_iterations}")
    stops.append(
        "max-wall " + (f"{opts.max_wall:g}s" if opts.max_wall else "unlimited")
    )
    stops.append(f"max-crashes {opts.max_crashes} consecutive")
    return stops


def _dry_run(cfg, adapter, state: State, opts: Options, emit: Emitter) -> int:
    """Validate everything, print the plan, touch nothing."""
    mismatched = config_mod.protected_mismatches(cfg)
    if mismatched:
        raise config_mod.ConfigError(
            "protected files do not match their recorded hashes: " + ", ".join(mismatched)
        )

    binary = adapter.resolve_binary()
    if binary and shutil.which(binary) is None:
        raise config_mod.ConfigError(f"adapter binary {binary!r} is not on PATH")

    before = gitops.status_paths(cfg.repo)
    try:
        guard_ok, guard_log = measure_mod.run_guard(cfg)
        if not guard_ok:
            raise config_mod.ConfigError(
                "guard fails: " + (guard_log.splitlines() or [""])[-1]
            )
        measurement = measure_mod.measure(cfg)
        if not measurement.ok:
            raise config_mod.ConfigError(
                "verify produced no metric: "
                + (measurement.log_tail.splitlines() or [""])[-1]
            )
    finally:
        # "touch nothing" includes the artifacts a verify writes.
        _sweep_artifacts(cfg, before)

    incumbent = state.incumbent or {
        "metric": measurement.value,
        "commit": gitops.head(cfg.repo),
    }
    prompt = prompt_mod.build_prompt(
        cfg,
        prompt_mod.PromptState(
            baseline=(state.baseline or {}).get("metric", measurement.value),
            incumbent=incumbent["metric"],
            incumbent_commit=incumbent["commit"],
            trials=state.trials,
            hypotheses=opts.hypotheses,
        ),
    )
    argv = adapter.argv(prompt, cfg.repo, state=cfg.state_dir)
    placeholder = f"<prompt: {len(prompt)} chars>"
    prompt_file = str(adapter.prompt_path(cfg.repo, cfg.state_dir))
    shown = [
        placeholder if token in (prompt, prompt_file) else token for token in argv
    ]

    plan = {
        "dry_run": True,
        "metric": measurement.value,
        "metric_name": cfg.metric_name,
        "direction": cfg.direction,
        "argv": shown,
        "stops": _planned_stops(cfg, opts),
    }
    if emit.json_output:
        print(json.dumps(plan, sort_keys=True), file=emit.stream, flush=True)
        return 0

    emit.note(f"dry run — validated config, clean tree, protected hashes, adapter ({adapter.name})")
    emit.note(
        f"metric: {cfg.metric_name}={measurement.value:g} "
        f"({'lower' if cfg.direction == 'lower' else 'higher'} is better)"
    )
    emit.note("adapter argv: " + " ".join(shown))
    # The prompt is an argv element for the harness adapters and a file for the
    # command adapter, so its size is also stated on its own line.
    emit.note(f"prompt: {placeholder}")
    emit.note("stops: " + "; ".join(plan["stops"]))
    emit.note("nothing was committed and no events were written")
    return 0


def _resume(cfg, ledger: ledger_mod.Ledger, events: Sequence[dict], state: State, emit: Emitter) -> None:
    """Supersede the ledger's final stop with a ``resume`` when a run continues.

    Resuming is a supported operation, so a second invocation must not simply
    append a second final stop: the ledger is a sequence of segments, and the
    stop that ended the previous one stays true for that segment only. The
    resume event is written before any new work, so an interrupted resume leaves
    a ledger that still replays.
    """
    if not events or events[-1].get("type") != "stop":
        return
    incumbent = state.incumbent or {}
    event = ledger.append(
        {
            "type": "resume",
            "iteration": state.next_iteration - 1,
            "metric": incumbent.get("metric"),
            "commit": incumbent.get("commit"),
            "after": events[-1].get("reason"),
        }
    )
    emit(event)
