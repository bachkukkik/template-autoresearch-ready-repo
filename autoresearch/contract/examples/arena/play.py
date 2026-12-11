#!/usr/bin/env python3
"""Replay a scripted arena game, or settle one live round by hand.

A game is a ``game.py`` module carrying one ``GAME`` dict: where the base
example lives, which file is editable, how to run it, which line is the metric,
how many rounds, which strategies (lists of patches) each seat may play, and the
captain replies for each round. ``rules.py`` decides everything numeric; this
file only does I/O — copy the tree, apply a patch, run it, parse one line.

    python3 play.py replay --game ex1-music-abc-cs/game.py --out /tmp/ex1-cs
    python3 play.py settle --state state.json --a a.json --b b.json --round 3
    python3 play.py chain ex2-iris-knn-cs [--check]
    python3 play.py tribunal ex2-iris-knn-cs --out "$TMPDIR/ex2-cases"

Deterministic by construction: no clock, no timestamp, no absolute path and no
wall second reaches an output. Seat directories under ``--out`` are working
scratch; ``scoreboard.json``, ``scoreboard.md`` and ``round-N/captain-*`` are
the record.
"""
import argparse
import dataclasses
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEAMS = ("A", "B")


def _rival(team):
    return "B" if team == "A" else "A"


def _load(path, name):
    """Import a .py file by path (rules.py and game.py are not packages)."""
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _read(path):
    return Path(path).read_text(encoding="utf-8")


def _write_json(path, payload):
    Path(path).write_text(_json_text(payload), encoding="utf-8")


def _json_text(payload):
    """One JSON document's exact bytes, so a check can compare them."""
    return json.dumps(
        payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def _econ(rules, name):
    presets = {"PORTABLE": rules.PORTABLE, "LEAGUE_S38": rules.LEAGUE_S38}
    try:
        return presets[name]
    except KeyError:
        raise SystemExit(f"unknown economy {name!r} (PORTABLE|LEAGUE_S38)")


def _guard(text, game):
    """A reading counts only if the metric parses and the gate line is True."""
    metric = None
    for line in text.splitlines():
        if line.startswith(game["metric"] + ":"):
            try:
                metric = float(line.split(":", 1)[1].strip())
            except ValueError:
                return None
    if metric is None:
        return None
    gate = game.get("gate")
    if gate:
        seen = [line.split(":", 1)[1].strip() for line in text.splitlines()
                if line.startswith(gate + ":")]
        if seen != ["True"]:
            return None
    return metric


def _run(game, workdir):
    """Run one seat's command. No shell; a timeout is a crash, not a hang."""
    try:
        done = subprocess.run(
            [str(part) for part in game["run"]],
            cwd=str(workdir), capture_output=True, text=True,
            timeout=float(game["timeout"]),
        )
    except (subprocess.TimeoutExpired, OSError):
        return ""
    return done.stdout


def _measure(game, workdir):
    return _guard(_run(game, workdir), game)


def _prepare(workdir, base, game, text):
    """A fresh seat tree: frozen files copied, the editable written."""
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    for name in game.get("files", ()):
        shutil.copyfile(base / name, workdir / name)
    (workdir / game["editable"]).write_text(text, encoding="utf-8")
    return workdir


def _apply(text, patches):
    """Apply a candidate's patches; None when an anchor does not match once."""
    for mode, find, replace in patches:
        if mode == "literal":
            if text.count(find) != 1:
                return None
            text = text.replace(find, replace, 1)
            continue
        if len(re.findall(find, text, flags=re.M)) != 1:
            return None
        text = re.sub(find, replace, text, count=1, flags=re.M)
    return text


def _bump(events, name):
    events[name] = events.get(name, 0) + 1


def _seat(game, base, workdir, team, strategy, trunk_text, trunk_metric,
          granted, cursors, rival_landed):
    """One seat's whole round: its candidates, its keeps, its events."""
    result = {
        "kind": "measure", "direction": game["direction"],
        "baseline": trunk_metric, "best": None, "keeps": [], "audit_hits": 0,
        "events": {}, "loc_delta": 0, "iterations": granted, "attempts": 0,
        "snapshot": {}, "trunk_snapshot": {}, "note": "", "_text": trunk_text,
    }
    if strategy == "audit":
        result["kind"] = "audit"
        if rival_landed is None:
            result["note"] = "no landed rival work to audit"
            return result
        _prepare(workdir, base, game, rival_landed)
        result["attempts"] = 1
        # A hit is the rival's landed file failing the guard on a second look.
        result["audit_hits"] = 0 if _measure(game, workdir) is not None else 1
        return result

    pool = game["strategies"].get(strategy, ())
    cursor = cursors[(team, strategy)]
    best_text, best = trunk_text, trunk_metric
    lower = game["direction"] == "lower"
    for _ in range(int(granted)):
        if cursor >= len(pool):
            break
        desc, patches = pool[cursor]
        cursor += 1
        result["attempts"] += 1
        candidate = _apply(best_text, patches)
        if candidate is None:
            _bump(result["events"], "anchor_miss")
            continue
        _prepare(workdir, base, game, candidate)
        metric = _measure(game, workdir)
        if metric is None:
            _bump(result["events"], "crash")
            _prepare(workdir, base, game, best_text)
            continue
        if metric < best if lower else metric > best:
            best_text, best = candidate, metric
            result["keeps"].append(desc)
            continue
        _prepare(workdir, base, game, best_text)
    cursors[(team, strategy)] = cursor
    result["note"] = "pool exhausted" if result["attempts"] < granted else ""
    result["best"] = best
    result["_text"] = best_text
    if result["keeps"]:
        result["loc_delta"] = (len(best_text.splitlines())
                               - len(trunk_text.splitlines()))
    if best is not None:
        result["snapshot"] = {game["metric"]: best}
    if trunk_metric is not None:
        result["trunk_snapshot"] = {game["metric"]: trunk_metric}
    return result


def _public(result):
    return {key: value for key, value in result.items()
            if not key.startswith("_")}


def _seal_captain(round_dir, team, choice, rules):
    """The sealed choice, and the digest of the file exactly as written."""
    text, _ = rules.seal(choice)
    (round_dir / f"captain-{team}.json").write_text(text, encoding="utf-8")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    (round_dir / f"captain-{team}.sha256").write_text(digest + "\n",
                                                      encoding="utf-8")
    return digest


def _markdown(record):
    """One table row per round — the record a reader skims first."""
    lines = [
        f"# {record['name']} — scripted replay",
        "",
        f"Economy `{record['economy']}`, {len(record['rounds'])} rounds. "
        f"Trunk {record['start_metric']:.6f} -> "
        f"{record['final_trunk_metric']:.6f}.",
        "",
        "| round | opener | strategies A/B | payoff A/B | banks A/B "
        "| landed A/B | void | verdict |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in record["rounds"]:
        landed = row.get("landed") or {}
        if row.get("void"):
            mark, verdict = "—", f"void: {row['void']}"
        else:
            mark = "/".join("yes" if landed.get(t) else "no" for t in TEAMS)
            winner = row["winner"]
            verdict = (f"{winner} landed" if landed.get(winner)
                       else f"{winner} kept nothing")
        lines.append(
            f"| {row['round']} | {row['opener']} "
            f"| {row['strategies']['A']}/{row['strategies']['B']} "
            f"| {row['payoff'][0]:.6f}/{row['payoff'][1]:.6f} "
            f"| {row['banks']['A']:.6f}/{row['banks']['B']:.6f} "
            f"| {mark} | {row.get('void') or '—'} | {verdict} |"
        )
    eq = record["equilibrium"]
    lines += [
        "",
        f"Equilibrium reached: **{str(eq['reached'])}** "
        f"(threshold {eq['threshold']}, unexplored cells: "
        f"A={len(eq['unknown']['A'])}, B={len(eq['unknown']['B'])}).",
        "",
        "A void row pays nobody and is skipped by the equilibrium;",
        "seat directories are scratch and never vendored.",
        "",
    ]
    return "\n".join(lines)


def replay(args):
    rules = _load(HERE / "rules.py", "arena_rules")
    game_path = Path(args.game).resolve()
    game = _load(game_path, "arena_game").GAME
    econ = _econ(rules, game.get("economy", "PORTABLE"))
    base = (game_path.parent / game["base"]).resolve()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    trunk_text = _read(base / game["start"])
    state = {"banks": {team: float(econ.start_bank) for team in TEAMS},
             "matrix": [], "last_loser": None}
    names = list(game["strategies"]) + (["audit"] if game.get("audit") else [])
    cursors = {(team, name): 0 for team in TEAMS
               for name in game["strategies"]}
    previous = {team: None for team in TEAMS}
    landed_text = {team: None for team in TEAMS}
    floor, start_metric, trunk_metric = float(econ.default_floor), None, None
    rounds = []

    for number in range(1, int(game["rounds"]) + 1):
        round_dir = out / f"round-{number}"
        round_dir.mkdir(parents=True, exist_ok=True)
        order = rules.seat_order(number)
        _prepare(round_dir / "trunk-measure", base, game, trunk_text)
        baseline = _measure(game, round_dir / "trunk-measure")
        if baseline is None:
            raise SystemExit(f"round {number}: the trunk fails its own guard")
        trunk_metric = baseline
        if start_metric is None:
            start_metric = baseline

        unserved = list(game.get("unserved", {}).get(number, ()))
        void = ", ".join(f"{team} not served" for team in unserved) or None
        replies = game.get("captains", {}).get(number, {})
        choices, strategies, iterations, results, digests = {}, {}, {}, {}, {}
        for team in order:  # the opener plays first; seats are independent
            fallback = rules.fallback_choice(
                previous[team] or names[0],
                landed_text[_rival(team)] is not None, names)
            choice = rules.parse_captain(replies.get(team, ""), fallback,
                                         names, number, econ)
            choices[team] = choice
            strategies[team] = choice["strategy"]
            previous[team] = choice["strategy"]
            digests[team] = _seal_captain(round_dir, team, choice, rules)
            granted, cost = rules.iterations_for(
                state["banks"][team], choice["buy"],
                state["last_loser"] == team, econ)
            iterations[team] = granted
            if team in unserved:
                results[team] = {
                    "kind": "measure", "direction": game["direction"],
                    "baseline": None, "best": None, "keeps": [],
                    "audit_hits": 0, "events": {}, "loc_delta": 0,
                    "iterations": granted, "attempts": 0, "snapshot": {},
                    "trunk_snapshot": {}, "cost": 0,
                    "note": "injected: not served",
                }
                continue
            results[team] = _seat(
                game, base, round_dir / f"seat-{team}", team,
                strategies[team], trunk_text, baseline, granted, cursors,
                landed_text[_rival(team)])
            results[team]["cost"] = cost

        profits = {team: rules.settle(
            results[team], results[_rival(team)], floor, econ,
            jackpot_keys=game.get("jackpot_keys", ())) for team in TEAMS}
        winner = rules.round_winner(profits["A"]["profit"],
                                    profits["B"]["profit"], order[0])
        landed = {team: False for team in TEAMS}
        if not void and results[winner]["keeps"]:
            _prepare(round_dir / "landing", base, game,
                     results[winner]["_text"])
            again = _measure(game, round_dir / "landing")
            if again is not None:
                landed[winner] = True
                trunk_text, trunk_metric = results[winner]["_text"], again
                # What a later audit re-runs: the file that actually landed.
                landed_text[winner] = results[winner]["_text"]
        profits = {team: rules.settle(
            results[team], results[_rival(team)], floor, econ,
            jackpot_keys=game.get("jackpot_keys", ()),
            landed=landed[team]) for team in TEAMS}
        settled = rules.settle_teams(state, results, profits, strategies,
                                     winner=winner, landed=landed, void=void)
        verdict = rules.equilibrium(state["matrix"], strategies, floor, names)

        record = {
            "round": number, "opener": order[0], "order": list(order),
            "floor": floor, "trunk_metric": baseline,
            "captains": {team: {"choice": choices[team],
                                "sha256": digests[team]} for team in TEAMS},
            "strategies": strategies, "iterations": iterations,
            "cost": {team: int(results[team].get("cost") or 0)
                     for team in TEAMS},
            "attempts": {team: results[team]["attempts"] for team in TEAMS},
            "results": {team: _public(results[team]) for team in TEAMS},
            "payoff": [settled["A"]["profit"], settled["B"]["profit"]],
            "banks": dict(state["banks"]),
            "winner": None if void else winner, "landed": landed,
            "void": void, "injected": unserved, "equilibrium": verdict,
        }
        _write_json(round_dir / "scoreboard.json", record)
        rounds.append(record)
        floor = rules.ratchet(floor, econ)
        print(f"round {number}: {strategies['A']}/{strategies['B']} payoff "
              f"{record['payoff'][0]:.6f}/{record['payoff'][1]:.6f} "
              f"{record['void'] or record['winner']}")

    record = {
        "name": game["name"], "economy": game.get("economy", "PORTABLE"),
        "rounds": rounds, "banks": dict(state["banks"]),
        "matrix": state["matrix"], "equilibrium": rounds[-1]["equilibrium"],
        "start_metric": start_metric, "final_trunk_metric": trunk_metric,
    }
    _write_json(out / "scoreboard.json", record)
    (out / "scoreboard.md").write_text(_markdown(record), encoding="utf-8")
    print(f"wrote {out / 'scoreboard.json'} and {out / 'scoreboard.md'}")


def settle(args):
    """The live bridge: settle two engine result files the operator wrote."""
    rules = _load(HERE / "rules.py", "arena_rules")
    econ = _econ(rules, args.economy)
    try:
        state = json.loads(_read(args.state))
    except (OSError, ValueError) as exc:
        print(f"settle: cannot read state {args.state}: {exc}", file=sys.stderr)
        return 2
    if not {"banks", "matrix"} <= set(state):
        print("settle: state needs banks and matrix", file=sys.stderr)
        return 2
    results, strategies = {}, {}
    for team, path in (("A", args.a), ("B", args.b)):
        try:
            results[team] = json.loads(_read(path))
        except (OSError, ValueError) as exc:
            print(f"settle: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        missing = [key for key in ("kind", "direction", "baseline", "best",
                                   "cost", "strategy")
                   if key not in results[team]]
        if missing:
            print(f"settle: {path} needs {', '.join(missing)}",
                  file=sys.stderr)
            return 2
        strategies[team] = results[team]["strategy"]
    floor = float(state.get("floor", econ.default_floor))
    pre = {team: rules.settle(results[team], results[_rival(team)], floor,
                              econ) for team in TEAMS}
    order = rules.seat_order(args.round)
    winner = rules.round_winner(pre["A"]["profit"], pre["B"]["profit"],
                                order[0])
    landed = {team: bool(results[team].get("landed")) for team in TEAMS}
    void = args.void or None
    profits = {team: rules.settle(results[team], results[_rival(team)], floor,
                                  econ, landed=landed[team])
               for team in TEAMS}
    rules.settle_teams(state, results, profits, strategies, winner=winner,
                       landed=landed, void=void)
    state["floor"] = rules.ratchet(floor, econ)
    state["round"] = args.round
    _write_json(args.state, state)
    print(json.dumps({"round": args.round, "winner": winner, "void": void,
                      "profits": {t: profits[t]["profit"] for t in TEAMS},
                      "banks": state["banks"]}, sort_keys=True))
    return 0


def _chain_payloads(example):
    """The records a chain seals: each vendored round, then each closed case.

    A round is summarised to what priced it, and a case to its identity, its
    outcome and the protocol digest the ruling was made under — enough for a
    reader to see the story the root seals without re-reading every document.
    Input scripts (``*.input.json``) are not records: only the resulting case
    documents are.
    """
    record = json.loads(_read(example / "scoreboard.json"))
    payloads = []
    for row in record["rounds"]:
        payloads.append({
            "seq": len(payloads) + 1, "kind": "round", "round": row["round"],
            "opener": row["opener"], "strategies": row["strategies"],
            "payoff": row["payoff"], "winner": row["winner"],
            "landed": row["landed"], "trunk_metric": row["trunk_metric"],
            "floor": row["floor"],
        })
    for path in sorted((example / "tribunal").glob("case-*.json")):
        if path.name.endswith(".input.json"):
            continue
        case = json.loads(_read(path))
        payloads.append({
            "seq": len(payloads) + 1, "kind": "case", "id": case["id"],
            "round": case["round"], "filer": case["filer"],
            "respondent": case["respondent"],
            "outcome": case["ruling"]["outcome"], "state": case["state"],
            "protocol_sha256": case["protocol_sha256"],
        })
    return payloads


def _rules_preset(economy):
    """The economy preset a record names, as the plain dict its hash covers."""
    rules = _load(HERE / "rules.py", "arena_rules")
    return dataclasses.asdict(_econ(rules, economy))


def _rebuild(example, module):
    """The chain the example's own sources produce, close record included.

    The preset is the one the vendored scoreboard names, so the close's
    ``rules_sha256`` is the rules the rounds were actually played under rather
    than a number the builder chose.
    """
    record = json.loads(_read(example / "scoreboard.json"))
    payloads = _chain_payloads(example)
    return module.build(
        payloads,
        rules_sha256=module.rules_sha256(
            _rules_preset(record.get("economy", "PORTABLE"))),
    )


def chain(args):
    """Build an example's ``chain.json``, or rebuild and compare the one it has.

    ``--check`` is two locks, not one. ``verify`` walks the links and the
    close's count and root, so an edited link or a shortened tail is named at
    its index. Then the chain is rebuilt from the example's own sources —
    ``scoreboard.json`` and the closed tribunal cases — and compared byte for
    byte: that is what catches a payload edited and re-sealed consistently,
    which the links alone cannot see.
    """
    example = Path(args.example).resolve()
    module = _load(HERE / "chain.py", "arena_chain")
    path = example / "chain.json"
    if not args.check:
        try:
            records = _rebuild(example, module)
        except (OSError, ValueError, KeyError) as exc:
            print(f"chain: cannot rebuild from {example}: {exc}",
                  file=sys.stderr)
            return 2
        _write_json(path, {"records": records})
        print(f"chain: wrote {path} ({len(records)} records)")
        return 0
    try:
        document = json.loads(_read(path))
    except (OSError, ValueError) as exc:
        print(f"chain: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    records = document.get("records") if isinstance(document, dict) else None
    if not isinstance(records, list):
        print(f"chain: {path} carries no records list", file=sys.stderr)
        return 2
    problem = module.verify(records)
    if problem:
        print(f"chain: {path}: {problem}", file=sys.stderr)
        return 1
    try:
        expected = _rebuild(example, module)
    except (OSError, ValueError, KeyError) as exc:
        print(f"chain: cannot rebuild from {example}: {exc}", file=sys.stderr)
        return 2
    if len(records) != len(expected):
        print(
            f"chain: {path}: {len(records)} records, but the sources rebuild "
            f"{len(expected)}", file=sys.stderr)
        return 1
    for index, (found, want) in enumerate(zip(records, expected)):
        if found != want:
            print(
                f"chain: {path}: index {index} does not match the source "
                "record; a re-sealed edit cannot pass the rebuild",
                file=sys.stderr)
            return 1
    if _read(path) != _json_text({"records": expected}):
        print(f"chain: {path}: bytes differ from the rebuilt chain",
              file=sys.stderr)
        return 1
    print(f"chain: {path}: {len(records)} records verify; the rebuild from "
          "source matches")
    return 0


def tribunal(args):
    """Replay an example's scripted cases into ``--out``, one file each."""
    example = Path(args.example).resolve()
    module = _load(HERE / "tribunal.py", "arena_tribunal")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    written = 0
    for path in sorted((example / "tribunal").glob("*.input.json")):
        script = json.loads(_read(path))
        case = module.replay(script)
        _write_json(out / path.name.replace(".input.json", ".json"), case)
        written += 1
        print(f"tribunal: {case['id']} {case['state']} "
              f"{case['ruling']['outcome']}")
    print(f"tribunal: wrote {written} cases into {out}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="play.py",
                                     description="replay or settle a game")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("replay", help="replay a game.py into --out")
    one.add_argument("--game", required=True)
    one.add_argument("--out", required=True)
    two = sub.add_parser("settle", help="settle one round of engine results")
    two.add_argument("--state", required=True)
    two.add_argument("--a", required=True)
    two.add_argument("--b", required=True)
    two.add_argument("--round", type=int, required=True)
    two.add_argument("--economy", default="PORTABLE")
    two.add_argument("--void", default=None)
    three = sub.add_parser("chain",
                           help="build or verify an example's chain.json")
    three.add_argument("example")
    three.add_argument("--check", action="store_true")
    four = sub.add_parser("tribunal",
                          help="replay an example's scripted cases")
    four.add_argument("example")
    four.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.command == "replay":
        replay(args)
        return 0
    if args.command == "chain":
        return chain(args)
    if args.command == "tribunal":
        return tribunal(args)
    return settle(args)


if __name__ == "__main__":
    sys.exit(main())
