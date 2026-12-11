"""The arena's tribunal — one case, one lifecycle, a bond that cuts both ways.

A round's ruling is final unless a team can say why it is wrong: the claim is
filed, restated so both parties agree what is being asked, answered under a
protocol hashed before the first read, decided under a stated review class, and
closed — or appealed once, on a different route. This module is the case
document and the decision rules, not a hearing: nothing here measures, scores,
models or opens a file, and no function reads a clock. ``play.py`` replays a
scripted case through it, passing the labels the input file carries.

Four choices a reader of this file needs, because each one is a refusal:

* The lifecycle is a table of edges, not a set of allowed states. A case in
  ``filed`` reaches ``steelmanned`` and nothing else, so a skipped stage is
  refused by the same branch that refuses a backwards one. A refused step
  raises and the caller's case is never mutated.
* The bond leaves the filer's bank at filing and comes back only on an uphold.
  A rejected or affirmed bond lands in the pot, a credit to nobody: no branch
  here can hand a rival the points its opponent lost.
* The protocol is hashed over ``chain.canonical`` the moment it is registered.
  The hash is what the runner checks, so editing a registered protocol produces
  a different protocol rather than a changed one.
* The review standard is the question's, not the referee's: ``exact`` upholds on
  any differing read, ``noisy`` must move by more than
  ``max(noise_floor, 1.96 x SE)``, and anything inconclusive affirms — a case is
  not upheld by the absence of evidence. Fewer than two reads of a noisy leg is
  inconclusive by definition, so it affirms.

The steelman-refusal loop the mature instance carries (a respondent may refuse a
restatement twice) is deliberately omitted here: the template keeps the edges a
scripted case needs, and a refusal loop that nothing uses would be untested
code. The case dict is the contract either way.
"""

from __future__ import annotations

import copy
import importlib.util
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

TEAMS = ("A", "B")
KINDS = ("ruling", "metric", "rule")
STATES = (
    "filed",
    "steelmanned",
    "registered",
    "ruled",
    "appealed",
    "final",
    "closed",
)
#: The lifecycle as a table of edges: one state's row is every state it reaches.
EDGES = {
    "filed": ("steelmanned",),
    "steelmanned": ("registered",),
    "registered": ("ruled",),
    "ruled": ("appealed", "closed"),
    "appealed": ("final",),
    "final": (),
    "closed": (),
}
RULINGS = ("uphold", "reject", "affirm")
REVIEW_CLASSES = ("exact", "noisy")
DEFAULT_BOND = 5


def _chain():
    """``chain.py`` by path: the arena is scripts, not a package."""
    path = Path(__file__).resolve().parent / "chain.py"
    spec = importlib.util.spec_from_file_location("arena_tribunal_chain", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CHAIN = _chain()


class TribunalError(ValueError):
    """A legal inquiry the rules refuse: a bad edge, bond or protocol."""


def _text(value: Any) -> bool:
    """A field that has to say something: a non-empty string."""
    return isinstance(value, str) and bool(value.strip())


def _number(value: Any) -> bool:
    """A measured figure: an int or float, not a bool, not NaN or infinity."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def _whole(value: Any) -> bool:
    """A whole number at or above one; ``True`` is an int and is not a count."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def case_problems(case: Any) -> list[str]:
    """Every way a document fails to be a case, so one edit fixes them all."""
    if not isinstance(case, Mapping):
        return ["a case is a JSON object"]
    problems: list[str] = []
    missing = [
        field
        for field in ("id", "round", "filer", "respondent", "kind", "claim",
                      "bond", "state", "history")
        if field not in case
    ]
    if missing:
        problems.append(f"case has no {'/'.join(missing)}")
    if not _text(case.get("id")):
        problems.append("case has no id")
    if not _whole(case.get("round")):
        problems.append(f"case round {case.get('round')!r} is not a whole "
                        "number >= 1")
    filer, respondent = case.get("filer"), case.get("respondent")
    if filer not in TEAMS:
        problems.append(f"case filer {filer!r} is not one of {'/'.join(TEAMS)}")
    if respondent not in TEAMS:
        problems.append(
            f"case respondent {respondent!r} is not one of {'/'.join(TEAMS)}")
    elif filer in TEAMS and respondent == filer:
        problems.append(f"case {case.get('id')!r} names its own filer as "
                        "respondent")
    if case.get("kind") not in KINDS:
        problems.append(
            f"case kind {case.get('kind')!r} is not one of {'/'.join(KINDS)}")
    if not _text(case.get("claim")):
        problems.append("case has no claim")
    if not _number(case.get("bond")) or case["bond"] < 0:
        problems.append(f"case bond {case.get('bond')!r} is not a number >= 0")
    if case.get("state") not in STATES:
        problems.append(
            f"case state {case.get('state')!r} is not one of "
            f"{'/'.join(STATES)}")
    history = case.get("history")
    if not isinstance(history, list) or not history:
        problems.append("case has no history")
    elif not isinstance(history[-1], Mapping) or (
        history[-1].get("to") != case.get("state")
    ):
        problems.append("case history does not end at its state")
    return problems


def validate_case(case: Any) -> Mapping[str, Any]:
    """The same case, refused when it is not one — the document is checked."""
    problems = case_problems(case)
    if problems:
        raise TribunalError("; ".join(problems))
    return case


def new_case(
    *,
    id: str,
    round: int,
    filer: str,
    kind: str,
    claim: str,
    respondent: str | None = None,
    bond: float = DEFAULT_BOND,
    at: str | None = None,
) -> dict[str, Any]:
    """One filed case, validated, in the shape every later state keeps.

    The respondent is the other team unless the caller names one, because a
    challenge between seats is the case this kit models. ``at`` is a label the
    caller supplies — a live case passes a clock reading, a scripted one passes
    an ordinal, and neither is read here.
    """
    if respondent is None:
        if filer not in TEAMS:
            raise TribunalError(
                f"filer {filer!r} is not one of {'/'.join(TEAMS)}")
        respondent = "B" if filer == "A" else "A"
    case = {
        "id": id,
        "round": round,
        "filer": filer,
        "respondent": respondent,
        "kind": kind,
        "claim": claim,
        "bond": bond,
        "state": "filed",
        "history": [
            {"from": None, "to": "filed", "actor": filer, "at": at}
        ],
    }
    return copy.deepcopy(dict(validate_case(case)))


def transition(
    case: Mapping[str, Any], to: str, actor: str, at: str | None = None
) -> dict[str, Any]:
    """The case one legal edge further, with the step appended to its history.

    Only ``EDGES`` is consulted: a state the table does not reach from here is
    refused, whether it is a skipped stage, a backwards step or a second
    opinion after a terminal one. The caller's mapping is untouched.
    """
    case = validate_case(case)
    current = case["state"]
    allowed = EDGES[current]
    if to not in allowed:
        raise TribunalError(
            f"a case in {current!r} does not go to {to!r} "
            f"(legal: {', '.join(allowed) or 'none'})"
        )
    stepped = copy.deepcopy(dict(case))
    stepped["state"] = to
    stepped["history"].append(
        {"from": current, "to": to, "actor": actor, "at": at}
    )
    return stepped


def steelman(
    case: Mapping[str, Any], text: str, by: str | None = None,
    at: str | None = None
) -> dict[str, Any]:
    """The respondent's restatement of the claim; the case is steelmanned.

    The restatement is text the respondent can defend, not a summary of the
    claim: both parties have to agree what is being asked before either agrees
    how it will be answered. There is no refusal loop here — a restatement is
    written once, and the filer's own text is the fallback a caller writes.
    """
    case = validate_case(case)
    if case["state"] != "filed":
        raise TribunalError(
            f"a case in {case['state']!r} takes no steelman; one is filed once")
    if not _text(text):
        raise TribunalError(
            "a steelman is the respondent's text, and it is empty")
    author = by or case["respondent"]
    stepped = copy.deepcopy(dict(case))
    stepped["steelman"] = {"text": text, "by": author}
    return transition(stepped, "steelmanned", author, at)


def protocol_sha256(protocol: Mapping[str, Any]) -> str:
    """The protocol's identity: sha256 over its canonical JSON, not layout."""
    return CHAIN.sha256_text(CHAIN.canonical(dict(protocol)))


def register_protocol(
    case: Mapping[str, Any], protocol: Mapping[str, Any],
    at: str | None = None
) -> dict[str, Any]:
    """Freeze the protocol, store its hash, and advance to ``registered``.

    The hash is taken here and nowhere else, which is why a runner can tell a
    protocol nobody edited from one that was. Registration waits on the
    steelman: the question is settled before the way to answer it is.
    """
    case = validate_case(case)
    if case["state"] != "steelmanned":
        raise TribunalError(
            f"a case in {case['state']!r} does not register; registration "
            "follows the steelman"
        )
    if not isinstance(protocol, Mapping) or not protocol:
        raise TribunalError("a protocol is a non-empty JSON object")
    registered = copy.deepcopy(dict(case))
    registered["protocol"] = copy.deepcopy(dict(protocol))
    registered["protocol_sha256"] = protocol_sha256(protocol)
    return transition(registered, "registered", case["filer"], at)


def require_registered(
    case: Mapping[str, Any], protocol: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """The protocol a run may start on, or the refusal that stops the run.

    ``protocol`` is the document the runner intends to use; given, it must hash
    to the digest stored at registration, so a protocol edited in place is
    refused before anything is measured. Absent, the stored protocol is checked
    against its own digest and returned.
    """
    case = validate_case(case)
    stored = case.get("protocol")
    if not isinstance(stored, Mapping):
        raise TribunalError(
            f"case {case.get('id')!r} has no registered protocol")
    if case["state"] in ("filed", "steelmanned"):
        raise TribunalError(f"case {case.get('id')!r} is not registered")
    if case.get("protocol_sha256") != protocol_sha256(stored):
        raise TribunalError(
            f"case {case.get('id')!r}: the stored protocol no longer hashes to "
            "its registration digest"
        )
    if protocol is not None and (
        protocol_sha256(protocol) != case["protocol_sha256"]
    ):
        raise TribunalError(
            f"case {case.get('id')!r}: the protocol changed after "
            "registration; the hash no longer matches"
        )
    return copy.deepcopy(dict(stored))


def decide(
    review_class: str,
    original: Any,
    reads: Sequence[Any],
    noise_floor: float = 0.0,
) -> str:
    """``uphold`` when a re-measurement overturns the ruling, else ``affirm``.

    ``exact`` compares each read to the ruled value and upholds on any
    difference. ``noisy`` is the statistical question: the median has to move by
    more than the wider of the declared floor and 1.96 standard errors, so a
    handful of reads that agree with each other still cannot uphold on a wobble
    inside the noise. A non-numeric or empty read list, and a noisy leg with
    fewer than two reads, are inconclusive and affirm.
    """
    if review_class not in REVIEW_CLASSES:
        raise TribunalError(
            f"review class {review_class!r} is not one of "
            f"{'/'.join(REVIEW_CLASSES)}"
        )
    if not _number(original):
        raise TribunalError(
            f"the ruling {original!r} is not a number to re-measure")
    values = list(reads)
    if not values or not all(_number(value) for value in values):
        return "affirm"
    if review_class == "exact":
        if any(float(value) != float(original) for value in values):
            return "uphold"
        return "affirm"
    if len(values) < 2:
        return "affirm"
    margin = max(
        float(noise_floor),
        1.96 * statistics.stdev(values) / math.sqrt(len(values)),
    )
    if abs(statistics.median(values) - float(original)) > margin:
        return "uphold"
    return "affirm"


def rule(
    case: Mapping[str, Any], outcome: str, at: str | None = None,
    actor: str = "referee"
) -> dict[str, Any]:
    """Record the ruling; the case is ``ruled``, not yet closed.

    The ruling follows registration, so no outcome can be written over a case
    whose protocol and counter-experiment were never fixed.
    """
    case = validate_case(case)
    if case["state"] != "registered":
        raise TribunalError(
            f"a case in {case['state']!r} is not ruled; the ruling follows "
            "registration"
        )
    if outcome not in RULINGS:
        raise TribunalError(
            f"{outcome!r} is not a ruling (one of {'/'.join(RULINGS)})")
    ruled = transition(case, "ruled", actor, at)
    ruled["ruling"] = {"outcome": outcome, "by": actor, "at": at}
    return ruled


def close_case(
    case: Mapping[str, Any], actor: str | None = None, at: str | None = None
) -> dict[str, Any]:
    """The no-appeal ending: a ruled case is closed into ``closed``.

    Closing is an explicit act, and the actor is recorded beside the step,
    because "nobody appealed" is not a record of who ended the case. Only a
    party may close, so a stranger cannot end a docket.
    """
    case = validate_case(case)
    if case["state"] != "ruled":
        raise TribunalError(
            f"a case in {case['state']!r} is not closed; only a ruled one is")
    author = actor or case["filer"]
    if author not in TEAMS or author not in (case["filer"], case["respondent"]):
        raise TribunalError(
            f"{author!r} is not a party to case {case['id']!r}")
    closed = transition(case, "closed", author, at)
    closed["closed"] = {"by": author, "at": at}
    return closed


def appeal(
    case: Mapping[str, Any],
    team: str,
    route: str,
    referee_route: str,
    appeals_used: Mapping[str, int] | None = None,
    at: str | None = None,
) -> tuple[dict[str, Any], dict[str, int]]:
    """One appeal a team a season, on a route that is not the referee's.

    ``appeals_used`` maps a team to the appeals it has already spent and comes
    back updated, so the budget lives with the caller's season, not in a module
    global. A route equal to the referee's is refused: the same reader twice is
    the appeal that decides nothing.
    """
    case = validate_case(case)
    if case["state"] != "ruled":
        raise TribunalError(
            f"a case in {case['state']!r} is not appealable; only a ruled "
            "one is")
    if team not in TEAMS or team not in (case["filer"], case["respondent"]):
        raise TribunalError(
            f"{team!r} is not a party to case {case['id']!r}")
    if not _text(route) or not _text(referee_route):
        raise TribunalError("an appeal names its route and the referee's")
    if route == referee_route:
        raise TribunalError(
            f"appeal route {route!r} is the referee's own route; an appeal to "
            "the same reader decides nothing"
        )
    used = {
        name: int(count) for name, count in dict(appeals_used or {}).items()
    }
    if used.get(team, 0) >= 1:
        raise TribunalError(
            f"{team} has already used its one appeal this season; a second is "
            "refused"
        )
    appealed = transition(case, "appealed", team, at)
    appealed["appeal"] = {"by": team, "route": route, "at": at}
    used[team] = used.get(team, 0) + 1
    return appealed, used


def resolve(
    case: Mapping[str, Any], outcome: str, at: str | None = None
) -> dict[str, Any]:
    """The panel's answer, recorded beside the appeal, is the last word."""
    case = validate_case(case)
    if case["state"] != "appealed":
        raise TribunalError(
            f"a case in {case['state']!r} has no appeal to resolve")
    if outcome not in ("uphold", "affirm"):
        raise TribunalError(
            f"the panel answered {outcome!r}, not uphold/affirm")
    finalized = transition(case, "final", "panel", at)
    finalized["appeal"]["outcome"] = outcome
    return finalized


def stake_bond(
    case: Mapping[str, Any], banks: Mapping[str, float]
) -> dict[str, float]:
    """The bond leaves the filer's bank when the case is filed.

    Refusing an unaffordable bond here is what keeps ``settle_bond``'s refund
    honest: an uphold returns points that were actually at risk.
    """
    case = validate_case(case)
    if case["state"] != "filed":
        raise TribunalError(
            f"a case in {case['state']!r} has already staked its bond")
    staked = {team: float(value) for team, value in dict(banks).items()}
    filer, bond = case["filer"], float(case["bond"])
    if filer not in staked:
        raise TribunalError(f"{filer!r} has no bank to stake a bond from")
    if staked[filer] < bond:
        raise TribunalError(
            f"{filer}'s bank ({staked[filer]}) cannot cover the {bond}-point "
            "bond"
        )
    staked[filer] -= bond
    return staked


def settle_bond(
    case: Mapping[str, Any],
    outcome: str,
    banks: Mapping[str, float],
    pot: float = 0.0,
) -> tuple[dict[str, float], float]:
    """Move the bond the one way the ruling pays: back to the filer, or the pot.

    The two are exhaustive because the bond already left the filer's bank at
    filing: an uphold returns it and anything else forfeits it to the season
    pot. No branch names the respondent, which is what keeps a forfeit from
    paying a rival. The case document is the record of that, so a case already
    carrying ``bond_settled`` has been paid: settling it again is refused
    rather than refunding or forfeiting the same bond twice.
    """
    case = validate_case(case)
    if case.get("bond_settled"):
        raise TribunalError(
            f"case {case.get('id')!r} has already settled its bond")
    if outcome not in RULINGS:
        raise TribunalError(
            f"{outcome!r} is not a ruling (one of {'/'.join(RULINGS)})")
    settled = {team: float(value) for team, value in dict(banks).items()}
    bond = float(case["bond"])
    if outcome == "uphold":
        settled[case["filer"]] = settled.get(case["filer"], 0.0) + bond
        return settled, float(pot)
    return settled, float(pot) + bond


def replay(script: Mapping[str, Any]) -> dict[str, Any]:
    """One scripted case applied step by step; the resulting case document.

    The script is a JSON object: ``case`` (``new_case``'s fields, ``at``
    included), a ``steelman`` block, a ``protocol`` block carrying
    ``review_class``, ``original``, ``reads`` and ``noise_floor``, plus the
    ``at`` label for registration, the ruling and the close. The outcome is
    derived by ``decide`` and never given, so a replay proves the decision rule
    rather than repeating a recorded answer.
    """
    case = new_case(**dict(script["case"]))
    case = steelman(case, **dict(script["steelman"]))
    protocol = dict(script["protocol"])
    case = register_protocol(case, protocol, at=script["register_at"])
    outcome = decide(
        protocol["review_class"],
        protocol["original"],
        protocol["reads"],
        protocol.get("noise_floor", 0.0),
    )
    case = rule(case, outcome, at=script["rule_at"])
    return close_case(case, at=script["close_at"])
