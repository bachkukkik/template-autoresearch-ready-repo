"""The launchpad's proof run — an adopter's repo, driven by the real CLI.

IDs: AC-LPD-201..204 (PRD 32 SC-lpd-9, integration part; SC-lpd-10).

Nothing here imports the engine or the arena kit. Every call is a subprocess —
``python3 -m autoresearch`` for the loop, ``play.py`` for the contested ruling —
so what is under test is the contract a wrapper script sees: exit codes and the
bytes on disk. The repo under measurement is always a throwaway one in
``tmp_path`` holding only an adopter's three pieces (a metric command, a guard,
one editable file); this worktree is never written to. No network, no model, no
Docker.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "autoresearch" / "engine"
ARENA = ROOT / "autoresearch" / "contract" / "examples" / "arena"
PLAY = ARENA / "play.py"
EX2 = ROOT / "autoresearch" / "contract" / "examples" / "ex2-iris-knn-cs"
STATE = ".autoresearch"

SCORE_PY = '''"""The measurement: one number, in the engine's preferred shape."""
import pathlib

value = int(pathlib.Path("src/value.txt").read_text().strip())
print(f"METRIC value={value}")
'''

GUARD_PY = '''"""The guard: a candidate that breaks behaviour has no business scoring."""
import pathlib
import sys

raw = pathlib.Path("src/value.txt").read_text().strip()
sys.exit(0 if raw.lstrip("-").isdigit() and int(raw) >= 0 else 1)
'''

DECREMENT = '''
import pathlib, sys

path = pathlib.Path(sys.argv[1]) / "src" / "value.txt"
path.write_text(str(int(path.read_text().strip()) - {step}))
print("CHANGE: decrement value by {step}")
'''


# ─── driving the two CLIs ────────────────────────────────────────────────────


def engine(*args, cwd, timeout=180):
    """Run ``python3 -m autoresearch <args>`` as a subprocess."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ENGINE)
    return subprocess.run(
        [sys.executable, "-m", "autoresearch", *map(str, args)],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def arena(*args, cwd, timeout=180):
    """Run the arena kit's ``play.py`` as a subprocess."""
    return subprocess.run(
        [sys.executable, str(PLAY), *map(str, args)],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def git(repo, *args, timeout=120):
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    assert proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr.strip()}"
    return proc


# ─── the adopter's three pieces ──────────────────────────────────────────────


def make_repo(path, value=10):
    """A git repo whose metric is the integer in ``src/value.txt``."""
    path.mkdir(parents=True)
    git(path, "init", "-b", "main")
    git(path, "config", "user.email", "adopter@example.com")
    git(path, "config", "user.name", "Adopter")
    (path / "src").mkdir()
    (path / "src" / "value.txt").write_text(f"{value}\n", encoding="utf-8")
    (path / "score.py").write_text(SCORE_PY, encoding="utf-8")
    (path / "guard.py").write_text(GUARD_PY, encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-m", "init")
    return path


def write_agent(base, step=2):
    """The scripted seat, outside the repo — what ``--agent command`` is for."""
    script = base / "agent.py"
    script.write_text(DECREMENT.format(step=step), encoding="utf-8")
    return f"{sys.executable} {script} {{repo}}"


def init_args(repo, *, repeats=2):
    return [
        "init",
        "--repo", repo,
        "--verify", f"{sys.executable} score.py",
        "--guard", f"{sys.executable} guard.py",
        "--metric-name", "value",
        "--direction", "lower",
        "--scope", "src",
        "--repeats", str(repeats),
    ]


def read_events(repo):
    path = Path(repo) / STATE / "events.jsonl"
    if not path.is_file():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


# ─── one proof run, built the way an adopter builds it ───────────────────────


@pytest.fixture(scope="module")
def proof(tmp_path_factory):
    """One ``init`` and one bounded ``run``, driven exactly as a wrapper would."""
    base = tmp_path_factory.mktemp("proof")
    repo = make_repo(base / "repo", value=10)
    agent_cmd = write_agent(base, step=2)

    done = engine(*init_args(repo), cwd=base)
    assert done.returncode == 0, done.stderr

    done = engine(
        "run",
        "--repo", repo,
        "--agent", "command",
        "--agent-cmd", agent_cmd,
        "--max-iterations", "2",
        "--json",
        cwd=base,
    )
    assert done.returncode == 0, done.stderr
    return {"base": base, "repo": repo, "events": read_events(repo)}


# ─── AC-LPD-201: the contested ruling, across processes ─────────────────────


def test_ac_lpd_201_tribunal_and_chain_replay_from_the_vendored_bytes(tmp_path):
    """AC-LPD-201: the cross-process counterpart of the unit tests. A fresh
    ``tribunal`` replay regenerates the vendored case records byte for byte, and
    ``chain --check`` verifies a *copy* of the example, so the chain is evidence
    about the record and not about the tree it happens to sit in."""
    out = tmp_path / "cases"
    done = arena("tribunal", EX2, "--out", out, cwd=tmp_path)
    assert done.returncode == 0, done.stderr

    vendored = sorted(
        path.name
        for path in (EX2 / "tribunal").glob("case-*.json")
        if not path.name.endswith(".input.json")
    )
    assert vendored, "the example vendors no case records"
    assert sorted(path.name for path in out.glob("*.json")) == vendored
    for name in vendored:
        assert (out / name).read_bytes() == (EX2 / "tribunal" / name).read_bytes(), (
            f"{name} is not byte-identical under a fresh replay"
        )

    copy = tmp_path / "ex2"
    shutil.copytree(EX2, copy)
    done = arena("chain", copy, "--check", cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    assert "records verify" in done.stdout
    # ``--check`` verifies; it does not quietly rewrite the file it read.
    assert (copy / "chain.json").read_bytes() == (EX2 / "chain.json").read_bytes()


# ─── AC-LPD-202: the baseline and an improving keep ─────────────────────────


def test_ac_lpd_202_a_baseline_and_an_improving_keep_are_recorded(proof):
    """AC-LPD-202: a repo holding only the three pieces records a baseline and
    at least one keep that beats it — read from the engine's own ledger, each
    keep carrying the repeat series and the margin its numbers imply."""
    events = proof["events"]
    baselines = [event for event in events if event.get("type") == "baseline"]
    assert len(baselines) == 1, "the run recorded no single baseline"
    baseline = baselines[0]
    assert baseline["metric"] == 10.0
    assert len(baseline["values"]) == 2, "repeats=2 must record two reads"
    git(proof["repo"], "cat-file", "-e", baseline["commit"])

    keeps = [
        event
        for event in events
        if event.get("type") == "trial" and event.get("outcome") == "keep"
    ]
    assert keeps, "the scripted agent improved the metric but nothing was kept"
    first = keeps[0]
    assert first["metric"] < baseline["metric"]
    assert first["guard"] == "pass"
    assert len(first["values"]) == 2
    assert first["margin"] > 0
    assert first["margin_quantile"] == "z"


# ─── AC-LPD-203: the ledger replays clean ───────────────────────────────────


def test_ac_lpd_203_status_replays_the_ledger_clean(proof):
    """AC-LPD-203: ``status`` re-decides every keep and exits 0 on the run a
    scripted agent just produced — the proof's own ledger is valid."""
    done = engine("status", "--repo", proof["repo"], cwd=proof["base"])
    assert done.returncode == 0, done.stdout + done.stderr
    assert "ledger: valid" in done.stdout


# ─── AC-LPD-204: a forged margin fails replay, naming the seq ───────────────


def test_ac_lpd_204_a_forged_margin_fails_replay_naming_the_seq(proof):
    """AC-LPD-204: the same ledger with one keep's ``margin`` forged far below
    the value its own repeat series re-derive is refused (exit 3), and the
    complaint names that keep's seq. The honest ledger is untouched: the forgery
    happens in a copy of the repo."""
    forged = proof["base"] / "forged"
    shutil.copytree(proof["repo"], forged)
    # run.json names the repo it describes, so the copy has to name itself:
    # `status` reads the ledger of the repo run.json points at, not of --repo.
    config = forged / STATE / "run.json"
    data = json.loads(config.read_text(encoding="utf-8"))
    data["repo"] = str(forged)
    config.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    path = forged / STATE / "events.jsonl"

    lines = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    victim = next(
        event
        for event in lines
        if event.get("type") == "trial" and event.get("outcome") == "keep"
    )
    assert victim["margin"] > 1e-6, "the forgery must be below the honest margin"
    victim["margin"] = 1e-6
    path.write_text(
        "".join(json.dumps(event, sort_keys=True) + "\n" for event in lines),
        encoding="utf-8",
    )

    done = engine("status", "--repo", forged, cwd=proof["base"])
    assert done.returncode == 3, done.stdout + done.stderr
    assert f"seq {victim['seq']}" in done.stderr
    assert "re-derive" in done.stderr

    # The original run still replays clean — the forgery was in the copy.
    done = engine("status", "--repo", proof["repo"], cwd=proof["base"])
    assert done.returncode == 0, done.stdout + done.stderr
