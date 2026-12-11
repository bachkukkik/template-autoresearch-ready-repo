"""Replay re-derives what a settled trial claims, instead of trusting it.

IDs: AC-LPD-010..016 (PRD 32 SC-lpd-3..5). The rule under test: a ledger is
evidence only if the numbers in it can be *recomputed* from the numbers beside
them. A keep that recorded a margin must record the one its own repeat series
imply, under the quantile it names; a settled trial that recorded a cost must
record one that could have been measured.

The margin is expected from :func:`decide.margin` — the same function the live
loop gates on — so these tests hold replay and the decision to one formula.
"""
import json
import statistics
import sys
from pathlib import Path

import pytest

# autoresearch/engine/ is not installed; the tests put it on sys.path themselves so
# `python3 -m pytest` works from the repo root with no install step.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "autoresearch" / "engine"))

from test_engine_support import (  # noqa: E402
    init_run,
    make_target,
    read_events,
    run_args,
    run_cli,
    write_agent,
)

from autoresearch import decide as decide_mod  # noqa: E402
from autoresearch import ledger as ledger_mod  # noqa: E402
from autoresearch import measure as measure_mod  # noqa: E402

FLOOR = 0.01

#: The incumbent's series: median 10.2, so its 1% relative floor is 0.102.
INCUMBENT = (10.0, 10.4)

#: A candidate well clear of every margin around 10.2 (delta 2.0).
KEPT = (8.0, 8.4, 8.2)

#: A candidate that clears the floor (0.102) but not the measured margin.
NEAR = (9.6, 9.8, 10.0)

#: A second candidate, better than :data:`KEPT`, so a second keep has to be
#: re-decided against the first keep's own series and not the baseline's.
SECOND = (7.0, 7.2, 7.4)


# ─── event builders ──────────────────────────────────────────────────────────


def baseline(values=INCUMBENT, direction="lower"):
    """A baseline event that recorded its raw repeat series."""
    values = list(values)
    return {
        "type": "baseline",
        "seq": 1,
        "metric": statistics.median(values),
        "values": values,
        "commit": "b" * 40,
        "direction": direction,
        "noise_floor": FLOOR,
    }


def keep(seq, iteration, values=KEPT, margin=None, quantile=None, direction="lower"):
    """A keep event over ``values``, with an optional margin and quantile."""
    values = list(values)
    event = {
        "type": "trial",
        "seq": seq,
        "iteration": iteration,
        "outcome": "keep",
        "guard": "pass",
        "metric": statistics.median(values),
        "values": values,
        "direction": direction,
        "noise_floor": FLOOR,
        "description": "a change",
        "commit": "c" * 40,
    }
    if margin is not None:
        event["margin"] = margin
    if quantile is not None:
        event["margin_quantile"] = quantile
    return event


def settled(seq, cost, outcome="discard", metric=10.5):
    """A settled trial carrying ``cost`` (``None`` leaves the key absent)."""
    event = {
        "type": "trial",
        "seq": seq,
        "iteration": seq - 1,
        "outcome": outcome,
        "guard": "pass",
        "metric": metric,
        "direction": "lower",
        "noise_floor": FLOOR,
        "description": "a change",
        "commit": "c" * 40,
    }
    if cost is not None:
        event["cost"] = cost
    return event


def stop(seq):
    return {"type": "stop", "seq": seq, "reason": "target", "iteration": 1}


def margin_of(candidate_values, incumbent_values=INCUMBENT, quantile="z"):
    """The margin the decision rule derives from two recorded series."""
    return decide_mod.margin(
        measure_mod.Measurement(
            statistics.median(candidate_values), list(candidate_values)
        ),
        measure_mod.Measurement(
            statistics.median(incumbent_values), list(incumbent_values)
        ),
        FLOOR,
        mode="relative",
        quantile_name=quantile,
    )


# ─── a forged margin (SC-lpd-3, AC-LPD-010..013) ─────────────────────────────

#: ``(direction, sign)``: a "higher is better" run is the same numbers mirrored,
#: so every margin below is the same magnitude and the comparison is the same
#: subtraction. The rule must not be silently lower-only.
DIRECTIONS = [("lower", 1), ("higher", -1)]


@pytest.mark.parametrize("direction, sign", DIRECTIONS)
def test_a_margin_below_its_values_imply_is_a_violation(direction, sign):
    """AC-LPD-010: whoever writes an event writes its margin too, so a ledger
    could keep a candidate by claiming a margin it never earned. Replay
    *recomputes* the margin from the event's recorded values and the
    incumbent's, and reports the seq when the claim is the smaller number."""
    kept = [sign * value for value in KEPT]
    incumbent = [sign * value for value in INCUMBENT]
    honest = margin_of(kept, incumbent)
    assert honest > 0.4, "the forgery must be materially smaller, not rounding"

    events = [
        baseline(incumbent, direction),
        keep(2, 1, kept, margin=0.01, direction=direction),
        stop(3),
    ]

    assert ledger_mod.validate(events) == [
        f"seq 2: keep records margin 0.01 but its values re-derive {honest:g}"
    ]


@pytest.mark.parametrize("direction, sign", DIRECTIONS)
def test_an_honest_margin_replays_clean(direction, sign):
    """AC-LPD-011: the margin the loop actually writes is the one the rule
    derives, so a rule-following keep replays with no problems at all — and a
    margin round-tripped through a decimal formatter is still that margin."""
    kept = [sign * value for value in KEPT]
    incumbent = [sign * value for value in INCUMBENT]
    honest = margin_of(kept, incumbent)

    for recorded in (honest, round(honest, 12)):
        events = [
            baseline(incumbent, direction),
            keep(2, 1, kept, margin=recorded, direction=direction),
            stop(3),
        ]
        assert ledger_mod.validate(events) == [], recorded
    # A margin the values do *not* support is still refused.
    assert ledger_mod.validate(
        [
            baseline(incumbent, direction),
            keep(2, 1, kept, margin=honest * 0.5, direction=direction),
            stop(3),
        ]
    )


def test_a_second_keep_is_re_decided_against_the_first_keeps_series():
    """AC-LPD-010/011: each keep advances the incumbent, so the *second* keep's
    margin must re-derive from the first keep's series, not the baseline's
    spread. An honest second keep is clean; the same keep claiming half its
    margin is flagged at seq 3, not seq 2."""
    first_margin = margin_of(KEPT)
    second_margin = margin_of(SECOND, KEPT)
    assert second_margin != margin_of(SECOND, INCUMBENT)

    honest = [
        baseline(),
        keep(2, 1, margin=first_margin),
        keep(3, 2, SECOND, margin=second_margin),
        stop(4),
    ]
    assert ledger_mod.validate(honest) == []

    forged = [
        baseline(),
        keep(2, 1, margin=first_margin),
        keep(3, 2, SECOND, margin=second_margin * 0.5),
        stop(4),
    ]
    assert ledger_mod.validate(forged) == [
        f"seq 3: keep records margin {second_margin * 0.5:g} but its values "
        f"re-derive {second_margin:g}"
    ]


def test_a_legacy_ledger_replays_by_the_floor_rule_unchanged():
    """AC-LPD-012: a ledger written before values and margins were recorded has
    neither, so there is nothing to re-derive and the legacy floor rule decides
    the keep exactly as it always did — including for a keep that records no
    series at all."""
    legacy_baseline = {
        "type": "baseline",
        "seq": 1,
        "metric": 10.0,
        "commit": "b" * 40,
        "direction": "lower",
        "noise_floor": FLOOR,
    }
    legacy_keep = {
        "type": "trial",
        "seq": 2,
        "iteration": 1,
        "outcome": "keep",
        "guard": "pass",
        "metric": 9.6,
        "direction": "lower",
        "noise_floor": FLOOR,
        "description": "a change",
        "commit": "c" * 40,
    }
    assert ledger_mod.validate([legacy_baseline, legacy_keep, stop(3)]) == []

    # A baseline that recorded its series beside a keep that recorded none is
    # not recomputable either: the keep's own dispersion is what is missing.
    mixed = [baseline(), legacy_keep | {"seq": 2}, stop(3)]
    assert ledger_mod.validate(mixed) == []


def test_a_keep_inside_the_margin_its_values_derive_is_a_violation():
    """AC-LPD-013: the delta must clear the margin the values imply, not only
    the number the event wrote down. Here the improvement (0.4) beats the 1%
    floor and the recorded 0.01 but sits inside the 0.567 the two series derive,
    so the run could never have been concluded as a keep."""
    honest = margin_of(NEAR)
    assert 0.102 < 0.4 < honest, honest

    events = [baseline(), keep(2, 1, NEAR, margin=0.01), stop(3)]
    problems = ledger_mod.validate(events)

    # Both failures, exactly: the margin it recorded is below the one its values
    # imply, and its improvement is below that same margin.
    delta = statistics.median(INCUMBENT) - statistics.median(NEAR)
    assert problems == [
        f"seq 2: keep records margin 0.01 but its values re-derive {honest:g}",
        f"seq 2: keep's improvement {delta:g} does not exceed the margin its "
        f"values re-derive {honest:g}",
    ]


# ─── a keep whose numbers were never measurable (SC-lpd-3, AC-LPD-013) ───────


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf"), 10**400]
)
def test_non_finite_values_are_a_violation_not_a_crash(bad):
    """AC-LPD-013: a number replay cannot represent is a broken claim, not a
    traceback. NaN and an infinity would reach ``statistics.stdev`` and raise,
    and a 400-digit int overflows the conversion — so each is named at the seq
    that recorded it, exactly once, and replay continues."""
    events = [baseline(), keep(2, 1, [bad, 8.4, 8.2], margin=0.01), stop(3)]

    assert ledger_mod.validate(events) == [
        "seq 2: 'values' entry at index 0 is not a finite number"
    ]


def test_an_incumbent_whose_values_are_not_finite_is_a_violation():
    """AC-LPD-013: the incumbent's series is re-read for the next margin, so it
    owes the same shape as the candidate's. A baseline carrying an infinity is
    named at its own seq, and a keep that is otherwise honest does not inherit
    a re-derivation from a series replay cannot read."""
    honest = margin_of(KEPT)
    events = [
        baseline((10.0, 10.4, float("inf"))),
        keep(2, 1, margin=honest),
        stop(3),
    ]

    assert ledger_mod.validate(events) == [
        "seq 1: 'values' entry at index 2 is not a finite number"
    ]


def test_a_keep_whose_metric_is_not_its_values_median_is_a_violation():
    """AC-LPD-013: the recorded ``metric`` is the number the keep was granted
    on, so it must be the median of the series beside it — the same reduction
    :func:`loop._measurement_of` makes. A smaller metric that still clears the
    floor and the recorded margin would otherwise ride a real series through."""
    honest = margin_of(KEPT)
    forged = keep(2, 1, margin=honest) | {"metric": 7.9}

    assert ledger_mod.validate([baseline(), forged, stop(3)]) == [
        "seq 2: keep records metric 7.9 but its values re-derive 8.2"
    ]


def test_load_reports_a_ledger_with_a_bare_nan_literal(tmp_path):
    """AC-LPD-013: ``json.loads`` accepts the bare ``NaN`` literal, so a file
    the loop could never have written still parses — and :func:`ledger.load`
    must return the problem rather than raise on it. The keep records a margin,
    so before the values were checked this file crashed replay inside
    ``statistics``."""
    path = tmp_path / "events.jsonl"
    path.write_text(
        '{"type": "baseline", "seq": 1, "metric": 10.2, '
        '"values": [10.0, 10.4], "commit": "' + "b" * 40 + '", '
        '"direction": "lower", "noise_floor": 0.01}\n'
        '{"type": "trial", "seq": 2, "iteration": 1, "outcome": "keep", '
        '"guard": "pass", "metric": 8.4, "values": [NaN, 8.4, 8.2], '
        '"direction": "lower", "noise_floor": 0.01, "margin": 0.01, '
        '"description": "a change", "commit": "' + "c" * 40 + '"}\n'
        '{"type": "stop", "seq": 3, "reason": "target", "iteration": 1}\n',
        encoding="utf-8",
    )

    events, problems = ledger_mod.load(path)

    assert [event["seq"] for event in events] == [1, 2, 3]
    assert problems == [
        "seq 2: 'values' entry at index 0 is not a finite number"
    ]


def test_status_reports_an_invalid_ledger_instead_of_crashing(tmp_path, capsys):
    """AC-LPD-013: ``status`` maps an invalid ledger to exit 3, not a traceback
    — including when the invalidity is a NaN that only replay can see."""
    repo = make_target(tmp_path, name="nan-ledger")
    assert init_run(repo) == 0

    # A run whose baseline recorded a series one repeat of which is NaN. The
    # file is written by hand because ``json.dumps`` emits the bare ``NaN``
    # literal the loop could never produce but ``json.loads`` accepts.
    events = [
        {"type": "init", "seq": 1},
        baseline() | {"seq": 2, "values": [float("nan")] + list(INCUMBENT)},
    ]
    (repo / ".autoresearch" / "events.jsonl").write_text(
        "\n".join(json.dumps(event) for event in events) + "\n",
        encoding="utf-8",
    )

    assert run_cli(["status", "--repo", str(repo)]) == 3
    assert "ledger: INVALID" in capsys.readouterr().err


# ─── the quantile a keep names (SC-lpd-4, AC-LPD-014..015) ───────────────────


def test_a_t_quantile_ledger_re_derives_with_t():
    """AC-LPD-014: replay uses the event's own ``margin_quantile``. At two
    repeats ``t(0.975, df=1) = 12.706`` is an order of magnitude above ``z``, so
    a ``z`` margin recorded under ``t`` is a violation and the honest ``t``
    margin is clean — the two are the same numbers only if the quantile is
    ignored."""
    baseline_values, kept_values = (10.0, 10.1), (1.0, 1.1)
    z_margin = margin_of(kept_values, baseline_values, "z")
    t_margin = margin_of(kept_values, baseline_values, "t")
    assert t_margin > 4 * z_margin

    honest = [
        baseline(baseline_values),
        keep(2, 1, kept_values, margin=t_margin, quantile="t"),
        stop(3),
    ]
    assert ledger_mod.validate(honest) == []

    forged = [
        baseline(baseline_values),
        keep(2, 1, kept_values, margin=z_margin, quantile="t"),
        stop(3),
    ]
    problems = ledger_mod.validate(forged)
    assert any(
        p.startswith("seq 2:") and "re-derive" in p for p in problems
    ), problems


def test_the_loop_records_the_quantile_it_gated_on(tmp_path):
    """AC-LPD-014: the engine writes ``margin_quantile`` on the settled event it
    writes a margin on, so the ledger carries the quantile replay needs rather
    than a reader having to assume the default, and the run it wrote replays
    clean."""
    repo = make_target(
        tmp_path, name="quantile", score_body=JITTER_SCORE, guard_body=GUARD_FLOAT
    )
    script = write_agent(tmp_path, FLOAT_AGENT, name="quantile-agent.py")
    assert init_run(repo, repeats=3) == 0
    assert run_cli(
        run_args(
            repo, script, extra=["--max-iterations", "1", "--margin-quantile", "t"]
        )
    ) == 0

    events = read_events(repo)
    trial = [event for event in events if event.get("type") == "trial"][0]

    assert trial["margin_quantile"] == "t"
    # The recorded margin is the t one, from the same SE the event records.
    assert trial["margin"] == pytest.approx(4.303 * trial["se"])
    assert ledger_mod.validate(events) == []


def test_an_absent_quantile_is_z_and_an_unknown_one_is_a_violation():
    """AC-LPD-015: every run before PRD 29 gated on ``z``, so an absent (or
    explicit null) ``margin_quantile`` means ``z`` and replays unchanged. A
    value the rule does not define names no margin this engine could have
    computed, so it is reported rather than read as the default."""
    honest = margin_of(KEPT)

    for event in (
        keep(2, 1, margin=honest),
        keep(2, 1, margin=honest) | {"margin_quantile": None},
    ):
        assert ledger_mod.validate([baseline(), event, stop(3)]) == []

    problems = ledger_mod.validate(
        [baseline(), keep(2, 1, margin=honest, quantile="q"), stop(3)]
    )
    assert any("unknown 'margin_quantile' 'q'" in p for p in problems), problems


# ─── a recorded cost (SC-lpd-5, AC-LPD-016) ──────────────────────────────────


@pytest.mark.parametrize("field", ["tokens", "wall_seconds"])
@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf"), -1, -0.5, "900", True]
)
def test_a_cost_field_that_could_not_have_been_measured_is_a_violation(field, bad):
    """AC-LPD-016: a cost is a measurement. A string, a boolean, a negative
    amount or a non-finite number is not one — and NaN in particular would
    silently poison every rate computed from it — so replay names the seq, the
    iteration and the field instead of summing it."""
    cost = {"tokens": 900, "wall_seconds": 1.5, field: bad}
    problems = ledger_mod.validate([baseline(), settled(2, cost), stop(3)])

    assert any(
        p.startswith("seq 2:") and field in p for p in problems
    ), (field, bad, problems)


def test_an_absent_or_unmeasured_cost_is_not_a_violation():
    """AC-LPD-016: absent is not zero. An event written before cost existed, a
    harness that reported nothing (null), a zero that was really measured, and
    a cost on a trial that never settled all replay clean — only a *present*
    value owes a shape."""
    clean = (
        None,  # no 'cost' key at all
        {},  # a cost dict with nothing in it
        {"tokens": None, "wall_seconds": 12.5},
        {"tokens": None, "wall_seconds": None},
        {"tokens": 0, "wall_seconds": 0.0},
        {"wall_seconds": 1.0},  # tokens not reported at all
    )
    for cost in clean:
        assert ledger_mod.validate([baseline(), settled(2, cost), stop(3)]) == [], cost

    # ``crash`` is not a settled outcome: it owes no verdict and no cost shape.
    crash = settled(2, {"tokens": "not a number"}, outcome="crash", metric=None)
    assert ledger_mod.validate([baseline(), crash, stop(3)]) == []


# ─── the measurement the loop runs for the quantile test ─────────────────────

#: A measurement that jitters between repeats, so the SE is a real number and a
#: quantile can be told apart from another one. The counter is an untracked
#: artifact the loop's own sweep removes after each measurement.
JITTER_SCORE = '''"""The measurement: the value plus a per-run jitter."""
import pathlib

value = float(pathlib.Path("src/value.txt").read_text().strip())
counter = pathlib.Path("jitter.count")
count = int(counter.read_text().strip()) if counter.exists() else 0
counter.write_text(str(count + 1))
print(f"METRIC value={value + 0.2 * (count % 3)}")
'''

GUARD_FLOAT = '''"""The guard: a candidate that breaks behaviour cannot score."""
import pathlib
import sys

raw = float(pathlib.Path("src/value.txt").read_text().strip())
sys.exit(0 if raw >= 0 else 1)
'''

FLOAT_AGENT = '''"""The seat: a float-shrinking script, outside the repo."""
import pathlib, sys

path = pathlib.Path(sys.argv[1]) / "src" / "value.txt"
path.write_text(str(round(float(path.read_text().strip()) - 2, 6)))
print("CHANGE: shave the value by 2")
'''
