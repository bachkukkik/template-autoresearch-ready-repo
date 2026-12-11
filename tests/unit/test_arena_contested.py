"""PRD 32. IDs: AC-LPD-040..044 — one contested ruling, replayed end to end.

The replay runs into a pytest temp directory (never inside the worktree) and is
compared byte for byte with the vendored case records, so the record has to earn
its numbers: ``play.py`` is re-run as a subprocess with an explicit timeout, and
the chain is re-verified from the vendored file. The one fact this file cannot
prove by replay is that the example's own scoreboard did not move while the
contest was added — that is asserted against git ``HEAD``.
"""

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "autoresearch" / "contract" / "examples"
ARENA = EXAMPLES / "arena"
PLAY = ARENA / "play.py"
EX2 = EXAMPLES / "ex2-iris-knn-cs"
CASES = EX2 / "tribunal"
CHAIN_FILE = EX2 / "chain.json"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tribunal = _load("arena_tribunal_contested", ARENA / "tribunal.py")
chain = _load("arena_chain_contested", ARENA / "chain.py")


def _case(name):
    return json.loads((CASES / name).read_text(encoding="utf-8"))


def _filed(case):
    """The same filing at filing time: the point the bond leaves the bank."""
    return tribunal.new_case(
        id=case["id"], round=case["round"], filer=case["filer"],
        kind=case["kind"], claim=case["claim"],
        respondent=case["respondent"], bond=case["bond"],
        at=case["history"][0]["at"])


@pytest.fixture(scope="module")
def replayed(tmp_path_factory):
    """One tribunal replay for the module, into a temp dir."""
    out = tmp_path_factory.mktemp("cases")
    done = subprocess.run(
        [sys.executable, str(PLAY), "tribunal", str(EX2), "--out", str(out)],
        capture_output=True, text=True, timeout=120, cwd=str(out),
    )
    assert done.returncode == 0, done.stderr
    return out


# --- AC-LPD-040 ---


@pytest.mark.parametrize("name", ("case-001.json", "case-002.json"))
def test_ac_lpd_040_replay_reproduces_the_vendored_case(name, replayed):
    """AC-LPD-040: a fresh replay in a temp dir equals the vendored record."""
    fresh = (replayed / name).read_bytes()
    vendored = (CASES / name).read_bytes()
    assert fresh == vendored, f"{name} is not byte-identical"


# --- AC-LPD-041 ---


def test_ac_lpd_041_outcomes_and_bond_movements():
    """AC-LPD-041: case-001 upholds, case-002 affirms, bonds follow the ruling.

    The outcome is re-derived here from the case's own registered protocol, so
    the vendored ruling is a decision the published rule explains rather than a
    recorded answer.
    """
    upheld = _case("case-001.json")
    affirmed = _case("case-002.json")
    for case, expected in ((upheld, "uphold"), (affirmed, "affirm")):
        protocol = case["protocol"]
        assert tribunal.require_registered(case) == protocol
        assert case["ruling"]["outcome"] == expected
        assert case["ruling"]["outcome"] == tribunal.decide(
            protocol["review_class"], protocol["original"],
            protocol["reads"], protocol["noise_floor"])
        assert case["state"] == "closed"
        assert case["history"][-1]["to"] == "closed"

    banks = tribunal.stake_bond(_filed(upheld), {"A": 10.0, "B": 10.0})
    refunded, pot = tribunal.settle_bond(upheld, "uphold", banks, 0.0)
    assert refunded == {"A": 10.0, "B": 10.0}, "an uphold refunds the filer"
    assert pot == 0.0

    banks = tribunal.stake_bond(_filed(affirmed), {"A": 10.0, "B": 10.0})
    forfeited, pot = tribunal.settle_bond(affirmed, "affirm", banks, 0.0)
    assert forfeited == {"A": 5.0, "B": 10.0}, "a forfeit pays no rival"
    assert pot == 5.0


# --- AC-LPD-042 ---


def test_ac_lpd_042_vendored_chain_verifies():
    """AC-LPD-042: `chain --check` passes on the vendored chain.json."""
    done = subprocess.run(
        [sys.executable, str(PLAY), "chain", str(EX2), "--check"],
        capture_output=True, text=True, timeout=60, cwd=str(ROOT),
    )
    assert done.returncode == 0, done.stderr
    document = json.loads(CHAIN_FILE.read_text(encoding="utf-8"))
    records = document["records"]
    assert chain.verify(records) is None
    assert records[-1]["kind"] == chain.CLOSE
    assert records[-1]["count"] == len(records) - 1
    assert [record["kind"] for record in records].count("case") == 2
    assert records[-1]["rules_sha256"] == chain.rules_sha256(
        _rebuild_preset())
    assert "rebuild" in done.stdout


def _rebuild_preset():
    """The PORTABLE preset as data, the same digest the close must carry."""
    rules = _load("arena_rules_contested", ARENA / "rules.py")
    preset = rules.PORTABLE
    return {
        name: getattr(preset, name)
        for name in preset.__dataclass_fields__
    }


def test_ac_lpd_042_a_resealed_chain_fails_the_rebuild(tmp_path):
    """AC-LPD-042: re-sealing every link cannot hide a doctored payload.

    This is the reviewer's attack: rewrite a round's payoff, recompute every
    link and the close's count and root, and ask ``--check``. The result is
    self-consistent — ``verify`` alone passes it — so only the rebuild from
    ``scoreboard.json`` and the closed cases can refuse it, naming the index.
    """
    document = json.loads(CHAIN_FILE.read_text(encoding="utf-8"))
    records = document["records"]
    records[0]["payoff"] = [999.0, 999.0]
    previous = None
    for record in records:
        record["prev_sha256"] = previous
        previous = chain.record_sha256(record)
    records[-1]["count"] = len(records) - 1
    records[-1]["merkle_root"] = chain.merkle_root(
        [chain.record_sha256(record) for record in records[:-1]])
    assert chain.verify(records) is None, "the attack re-seals cleanly"

    example = tmp_path / "example"
    example.mkdir()
    shutil.copyfile(EX2 / "scoreboard.json", example / "scoreboard.json")
    shutil.copytree(CASES, example / "tribunal")
    (example / "chain.json").write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(PLAY), "chain", str(example), "--check"],
        capture_output=True, text=True, timeout=60, cwd=str(tmp_path),
    )
    assert done.returncode == 1, done.stdout
    assert "index 0" in done.stderr


def test_ac_lpd_042_a_tampered_chain_fails_naming_an_index(tmp_path):
    """AC-LPD-042: a tampered copy fails non-zero and names the broken index."""
    document = json.loads(CHAIN_FILE.read_text(encoding="utf-8"))
    document["records"][1]["payoff"] = [999.0, 999.0]
    example = tmp_path / "example"
    example.mkdir()
    (example / "chain.json").write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(PLAY), "chain", str(example), "--check"],
        capture_output=True, text=True, timeout=60, cwd=str(tmp_path),
    )
    assert done.returncode != 0
    assert "index 2" in done.stderr


# --- AC-LPD-043 ---


@pytest.mark.parametrize("name", ("scoreboard.json", "scoreboard.md"))
def test_ac_lpd_043_vendored_scoreboard_is_unchanged(name):
    """AC-LPD-043: the example's scoreboard bytes equal the ones at git HEAD."""
    relative = f"autoresearch/contract/examples/ex2-iris-knn-cs/{name}"
    done = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"HEAD:{relative}"],
        capture_output=True, timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert hashlib.sha256(done.stdout).hexdigest() == hashlib.sha256(
        (EX2 / name).read_bytes()).hexdigest()


# --- AC-LPD-044 ---


def test_ac_lpd_044_readme_states_the_honest_limit():
    """AC-LPD-044: the arena README says the tribunal is scripted cases only."""
    text = (ARENA / "README.md").read_text(encoding="utf-8")
    assert "scripted cases only" in text
    assert "never decided a live round" in text
    section = text.split("## The challengeable ruling", 1)[1]
    section = section.split("\n## ", 1)[0]
    for word in ("steelmanned", "protocol_sha256", "noise_floor",
                 "pot", "appealed", "Merkle"):
        assert word in section, f"the section lost {word!r}"


def test_ac_lpd_044_readme_names_the_reseal_limit():
    """AC-LPD-044: the README states what the chain alone cannot prove.

    The overclaim to refuse is "an edited record is named". A self-consistent
    re-seal is not named by ``verify``; the README must say so and name the
    rebuild and the external anchor that do catch it.
    """
    text = (ARENA / "README.md").read_text(encoding="utf-8")
    section = text.split("## The challengeable ruling", 1)[1]
    section = section.split("\n## ", 1)[0]
    assert "re-seal" in section
    assert "expected_root" in section
    assert "rebuild" in section
    assert "rules_sha256" in section
