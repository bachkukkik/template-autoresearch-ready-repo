"""PRD 32. IDs: AC-LPD-030..036 — the tribunal, without a subprocess.

``tribunal.py`` is loaded by path, like ``rules.py`` and ``chain.py``. The
decision functions open nothing and read no clock, so every assertion here is
about a rule and its arithmetic; the worked contest is in
``test_arena_contested.py``.
"""

import copy
import importlib.util
import sys
from pathlib import Path

import pytest

TRIBUNAL_PATH = (
    Path(__file__).resolve().parents[2]
    / "autoresearch"
    / "contract"
    / "examples"
    / "arena"
    / "tribunal.py"
)


def _load_tribunal():
    spec = importlib.util.spec_from_file_location("arena_tribunal_tests",
                                                  TRIBUNAL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tribunal = _load_tribunal()


def _protocol(**overrides):
    protocol = {
        "review_class": "noisy",
        "metric": "accuracy",
        "direction": "higher",
        "original": 1.0,
        "reads": [0.933333, 0.933333, 0.966667],
        "repeats": 3,
        "noise_floor": 0.01,
    }
    protocol.update(overrides)
    return protocol


def _case(**overrides):
    fields = {
        "id": "TRB-01-001",
        "round": 1,
        "filer": "B",
        "kind": "ruling",
        "claim": "round 1's landed 1.000000 is not reproducible",
        "at": "t1",
    }
    fields.update(overrides)
    return tribunal.new_case(**fields)


def _registered():
    case = _case()
    case = tribunal.steelman(case, "the number, not the settlement", at="t2")
    return tribunal.register_protocol(case, _protocol(), at="t3")


def _ruled():
    return tribunal.rule(_registered(), "uphold", at="t4")


# --- AC-LPD-030 ---


def test_ac_lpd_030_lifecycle_reaches_closed():
    """AC-LPD-030: filed -> steelmanned -> registered -> ruled -> closed.

    Each step appends one history entry naming the edge and the actor, and the
    history ends at the state the case carries.
    """
    case = _case()
    assert case["state"] == "filed"
    assert case["respondent"] == "A", "the respondent is the other team"
    assert case["bond"] == tribunal.DEFAULT_BOND == 5
    case = tribunal.steelman(case, "the number", at="t2")
    assert case["state"] == "steelmanned"
    assert case["steelman"] == {"text": "the number", "by": "A"}
    case = tribunal.register_protocol(case, _protocol(), at="t3")
    assert case["state"] == "registered"
    case = tribunal.rule(case, "uphold", at="t4")
    assert case["state"] == "ruled"
    assert case["ruling"] == {"outcome": "uphold", "by": "referee", "at": "t4"}
    case = tribunal.close_case(case, at="t5")
    assert case["state"] == "closed"
    assert case["closed"] == {"by": "B", "at": "t5"}
    assert [step["to"] for step in case["history"]] == [
        "filed", "steelmanned", "registered", "ruled", "closed",
    ]
    assert case["history"][-1]["to"] == case["state"]
    with pytest.raises(tribunal.TribunalError):
        tribunal.transition(case, "ruled", "B", "t6")


def test_ac_lpd_030_appeal_is_the_other_ending():
    """AC-LPD-030: a ruled case may be appealed; the panel's answer ends it."""
    case = _ruled()
    appealed, used = tribunal.appeal(
        case, "B", "panel-B", "referee-A", {}, at="t5")
    assert appealed["state"] == "appealed"
    assert appealed["appeal"] == {"by": "B", "route": "panel-B", "at": "t5"}
    assert used == {"B": 1}
    final = tribunal.resolve(appealed, "uphold", at="t6")
    assert final["state"] == "final"
    assert final["appeal"]["outcome"] == "uphold"
    assert final["history"][-1]["to"] == "final"


# --- AC-LPD-031 ---


def test_ac_lpd_031_skipped_and_backwards_edges_are_refused():
    """AC-LPD-031: an edge the table does not hold raises and changes nothing.

    Refusal is a ``ValueError`` subclass, and the caller's case is byte-equal
    afterwards — a refused step is not a partial one.
    """
    case = _case()
    before = copy.deepcopy(case)
    with pytest.raises(ValueError, match="does not go to"):
        tribunal.transition(case, "registered", "B", "t2")
    with pytest.raises(tribunal.TribunalError):
        tribunal.register_protocol(case, _protocol(), at="t2")
    with pytest.raises(tribunal.TribunalError):
        tribunal.rule(case, "uphold", at="t2")
    with pytest.raises(tribunal.TribunalError):
        tribunal.close_case(case, at="t2")
    assert case == before

    ruled = _ruled()
    snapshot = copy.deepcopy(ruled)
    with pytest.raises(tribunal.TribunalError, match="does not go to"):
        tribunal.transition(ruled, "registered", "B", "t5")
    assert ruled == snapshot

    closed = tribunal.close_case(ruled, at="t5")
    for state in tribunal.STATES:
        with pytest.raises(tribunal.TribunalError):
            tribunal.transition(closed, state, "B", "t6")


# --- AC-LPD-032 ---


def test_ac_lpd_032_protocol_is_hashed_at_registration():
    """AC-LPD-032: registration stores the digest; a moved protocol is refused.

    The hash is over the parsed protocol, so a re-ordered copy is the same
    protocol while a moved value is a different one.
    """
    protocol = _protocol()
    case = tribunal.register_protocol(
        tribunal.steelman(_case(), "the number", at="t2"), protocol, at="t3")
    assert case["protocol_sha256"] == tribunal.protocol_sha256(protocol)
    assert case["protocol"] == protocol
    assert tribunal.require_registered(case) == protocol

    reordered = dict(reversed(list(protocol.items())))
    assert tribunal.require_registered(case, reordered) == protocol

    changed = dict(protocol, noise_floor=0.5)
    with pytest.raises(tribunal.TribunalError, match="changed after"):
        tribunal.require_registered(case, changed)

    tampered = copy.deepcopy(case)
    tampered["protocol"]["original"] = 0.5
    with pytest.raises(tribunal.TribunalError, match="no longer hashes"):
        tribunal.require_registered(tampered)


# --- AC-LPD-033 ---


def test_ac_lpd_033_exact_class_upholds_on_any_difference():
    """AC-LPD-033: exact re-reads the leg; one differing read upholds."""
    assert tribunal.decide("exact", 1.0, [1.0, 1.0]) == "affirm"
    assert tribunal.decide("exact", 1.0, [1.0, 0.9]) == "uphold"
    assert tribunal.decide("exact", 1.0, [0.9]) == "uphold"
    assert tribunal.decide("exact", 0.0, [0.0]) == "affirm"
    with pytest.raises(tribunal.TribunalError, match="review class"):
        tribunal.decide("judgement", 1.0, [1.0])
    with pytest.raises(tribunal.TribunalError, match="not a number"):
        tribunal.decide("exact", "1.0", [1.0])


# --- AC-LPD-034 ---


def test_ac_lpd_034_noisy_class_uses_floor_or_standard_error():
    """AC-LPD-034: uphold only past max(noise_floor, 1.96 x SE).

    Three agreeing reads clear the floor; two wildly different reads widen SE
    until the same median distance is inside the margin and affirms.
    """
    assert tribunal.decide("noisy", 1.0, [0.9, 0.9, 0.9], 0.01) == "uphold"
    assert tribunal.decide("noisy", 1.0, [0.995, 1.0], 0.01) == "affirm"
    # Median distance 0.25, but 1.96 x SE is 0.49: inside the margin.
    assert tribunal.decide("noisy", 1.0, [1.0, 0.5], 0.01) == "affirm"
    # A wide floor alone can affirm a clean reading.
    assert tribunal.decide("noisy", 1.0, [0.9, 0.9, 0.9], 0.5) == "affirm"
    # Distance .03, SE .011547: the margin is 1.96 x SE (.02263), not
    # 1.96 x stdev (.03920) — the SE divides by sqrt(n).
    assert tribunal.decide(
        "noisy", 1.0, [0.95, 0.97, 0.99], 0.01) == "uphold"
    # Distance .03 sits between 1.96 x SE (.02829) and 2.576 x SE (.03718):
    # the width is 1.96 standard errors, not a 99% two-tailed 2.576.
    assert tribunal.decide(
        "noisy", 1.0, [0.945, 0.97, 0.995], 0.01) == "uphold"


# --- AC-LPD-035 ---


def test_ac_lpd_035_inconclusive_affirms():
    """AC-LPD-035: fewer than two reads, or an unusable read, affirms.

    A case is not upheld by the absence of evidence, so an empty or one-read
    noisy leg comes back ``affirm`` rather than raising or upholding.
    """
    assert tribunal.decide("noisy", 1.0, [0.5]) == "affirm"
    assert tribunal.decide("noisy", 1.0, []) == "affirm"
    assert tribunal.decide("noisy", 1.0, [0.5, "n/a"], 0.01) == "affirm"


# --- AC-LPD-036 ---


def test_ac_lpd_036_appeal_route_and_one_appeal_per_team():
    """AC-LPD-036: the route is not the referee's, and a team gets one."""
    case = _ruled()
    with pytest.raises(tribunal.TribunalError, match="referee"):
        tribunal.appeal(case, "B", "referee-A", "referee-A", {}, at="t5")
    with pytest.raises(tribunal.TribunalError, match="one appeal"):
        tribunal.appeal(case, "B", "panel-B", "referee-A", {"B": 1}, at="t5")
    with pytest.raises(tribunal.TribunalError, match="not a party"):
        tribunal.appeal(case, "referee", "panel-B", "referee-A", {}, at="t5")
    appealed, used = tribunal.appeal(
        case, "A", "panel-A", "referee-A", {"B": 1}, at="t5")
    assert used == {"B": 1, "A": 1}


def test_ac_lpd_036_bond_to_the_pot_never_the_rival():
    """AC-LPD-036: uphold refunds the filer; reject and affirm pay the pot.

    The bond leaves the filer at filing, so an uphold returns exactly what was
    at risk, and no outcome moves a point to the respondent.
    """
    case = _case()
    banks = tribunal.stake_bond(case, {"A": 10.0, "B": 10.0})
    assert banks == {"A": 10.0, "B": 5.0}, "the filer's bond is at risk"
    refunded, pot = tribunal.settle_bond(case, "uphold", banks, 0.0)
    assert refunded == {"A": 10.0, "B": 10.0}
    assert pot == 0.0
    forfeited, pot = tribunal.settle_bond(case, "affirm", banks, 0.0)
    assert forfeited == {"A": 10.0, "B": 5.0}, "a forfeit pays no rival"
    assert pot == 5.0
    rejected, pot = tribunal.settle_bond(case, "reject", banks, 2.5)
    assert rejected == {"A": 10.0, "B": 5.0}
    assert pot == 7.5
    with pytest.raises(tribunal.TribunalError, match="cannot cover"):
        tribunal.stake_bond(case, {"A": 10.0, "B": 1.0})


def test_ac_lpd_036_only_a_party_may_close_a_case():
    """AC-LPD-036: a stranger cannot end a docket; a party can.

    The actor is recorded, so the default (the filer) is a party but a named
    outsider is refused.
    """
    case = _ruled()
    with pytest.raises(tribunal.TribunalError, match="not a party"):
        tribunal.close_case(case, actor="C", at="t5")
    with pytest.raises(tribunal.TribunalError, match="not a party"):
        tribunal.close_case(case, actor="referee", at="t5")
    assert tribunal.close_case(case, actor="A", at="t5")["closed"]["by"] == "A"


def test_ac_lpd_036_a_bond_settles_once():
    """AC-LPD-036: a case recording a settled bond is refused a second pay.

    The bond leaves the bank once; a case that already carries
    ``bond_settled`` is a case whose refund or forfeit happened, so settling
    it again would pay twice.
    """
    case = _case()
    banks = tribunal.stake_bond(case, {"A": 10.0, "B": 10.0})
    settled = dict(case, bond_settled=True)
    with pytest.raises(tribunal.TribunalError, match="already settled"):
        tribunal.settle_bond(settled, "uphold", banks, 0.0)
    refunded, pot = tribunal.settle_bond(case, "uphold", banks, 0.0)
    assert refunded == {"A": 10.0, "B": 10.0}
    assert pot == 0.0
