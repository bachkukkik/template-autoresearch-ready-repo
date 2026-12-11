"""PRD 33 SC-swp-4 — a run is attributed to its program (#71).

IDs: AC-SWP-020, AC-SWP-021, AC-SWP-022.

The provenance block a keep/discard event carries gains an optional
``program_sha256``: the digest of the program *file* the run was initialised
with, or of its inline text when that file no longer exists, or nothing when the
run named no program. Optional is the point — a ledger written before the key
existed must replay unchanged, so ``PROVENANCE_FIELDS`` stays six members and
the replay gate only shape-checks the key when it is present.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from autoresearch import config as config_mod
from autoresearch import ledger as ledger_mod

import test_engine_support as support
from test_engine_support import (
    DECREMENT,
    init_run,
    make_target,
    read_events,
    run_args,
    run_cli,
    write_agent,
)

STATE = ".autoresearch"
PROGRAM_TEXT = "# program\n\nKeep the metric falling; touch nothing protected.\n"


def program_file(repo) -> Path:
    """The program the run is asked to follow: a committed file at the root."""
    path = Path(repo) / "program.md"
    path.write_text(PROGRAM_TEXT, encoding="utf-8")
    support.git(repo, "add", "-A")
    support.git(repo, "commit", "-m", "program")
    return path


def served(tmp_path, *, name="repo", with_program=True):
    """A real run that keeps one step: value 10 -> 8."""
    repo = make_target(tmp_path, value=10, name=name)
    script = write_agent(tmp_path, DECREMENT.format(step=2), name=f"agent-{name}.py")
    extra = []
    if with_program:
        program_file(repo)
        extra = ["--program", "program.md"]
    assert init_run(repo, extra=extra) == 0
    assert run_cli(
        run_args(repo, script, extra=["--max-iterations", "1"])
    ) == 0
    return repo


def keeps(repo):
    return [e for e in read_events(repo) if e.get("outcome") == "keep"]


def record_json(repo):
    path = Path(repo) / STATE / "record.json"
    return json.loads(path.read_text(encoding="utf-8"))


def record_markdown(repo) -> str:
    return (Path(repo) / STATE / "record.md").read_text(encoding="utf-8")


# ─── AC-SWP-020: the writer ──────────────────────────────────────────────────


def test_a_keep_carries_the_program_files_digest(tmp_path):
    """AC-SWP-020: the engine attributes a keep to the program it was given —
    the digest is of the file's bytes, computed by the engine, not supplied."""
    repo = served(tmp_path, name="file")
    program = Path(repo) / "program.md"
    expected = hashlib.sha256(program.read_bytes()).hexdigest()

    events = keeps(repo)
    assert events, "the run kept nothing — the test proves nothing"
    for event in events:
        assert event["provenance"]["program_sha256"] == expected
    assert ledger_mod.validate(read_events(repo)) == []


def test_the_inline_text_is_hashed_when_the_program_file_is_gone(tmp_path):
    """AC-SWP-020: the text is what the run follows, so a program file deleted
    after ``init`` still gets its digest — from the inline copy, not a failure."""
    repo = make_target(tmp_path, value=10, name="inline")
    program = program_file(repo)
    script = write_agent(tmp_path, DECREMENT.format(step=2), name="agent-inline.py")
    assert init_run(repo, extra=["--program", "program.md"]) == 0
    program.unlink()
    support.git(repo, "add", "-A")
    support.git(repo, "commit", "-m", "drop the program file")
    assert run_cli(
        run_args(repo, script, extra=["--max-iterations", "1"])
    ) == 0

    expected = hashlib.sha256(PROGRAM_TEXT.encode("utf-8")).hexdigest()
    events = keeps(repo)
    assert events
    for event in events:
        assert event["provenance"]["program_sha256"] == expected


def test_a_run_without_a_program_omits_the_key(tmp_path):
    """AC-SWP-020: no program, no key — absent, never null and never a digest
    of the empty string, which would claim a program that does not exist."""
    repo = served(tmp_path, name="bare", with_program=False)
    events = keeps(repo)
    assert events
    for event in events:
        assert "program_sha256" not in event["provenance"]


# ─── AC-SWP-021: the human view ──────────────────────────────────────────────


def test_the_record_prints_the_program_digest(tmp_path):
    """AC-SWP-021: ``record.md`` shows the digest (short form) of the program
    named in ``record.json`` — one source, two views."""
    repo = served(tmp_path, name="printed")
    assert run_cli(["report", "--repo", str(repo), "--record"]) == 0
    digest = record_json(repo)["provenance"]["program_sha256"]
    assert digest == hashlib.sha256((Path(repo) / "program.md").read_bytes()).hexdigest()
    assert f"- program_sha256: {digest[:12]}" in record_markdown(repo)


def test_a_record_without_a_program_prints_no_digest_line(tmp_path):
    """AC-SWP-021: the line is printed when the record carries the key; a run
    with no program renders exactly as it did before the key existed."""
    repo = served(tmp_path, name="plain", with_program=False)
    assert run_cli(["report", "--repo", str(repo), "--record"]) == 0
    assert "program_sha256" not in record_markdown(repo)


# ─── AC-SWP-022: the replay gate ─────────────────────────────────────────────


def decision_block(tmp_path, **overrides):
    """A block every required field of, with overrides applied last."""
    profile = tmp_path / "profile.json"
    profile.write_text('{"metric": "value"}\n', encoding="utf-8")
    block = ledger_mod.provenance_block(
        model="claude-sonnet-4-5",
        model_route="command",
        engine_version="0.1.0",
        referee_version="0.1.0",
        profile_path=profile,
        timestamp="2026-12-11T00:00:00Z",
    )
    block.update(overrides)
    return block


def ledger_with(tmp_path, block):
    return [
        support.baseline(),
        {**support.trial(2, 1, "keep", 8.0, guard="pass"), "provenance": block},
        support.stop(3),
    ]


def test_a_pre_change_ledger_replays_without_the_key(tmp_path):
    """AC-SWP-022: absence is legal. A ledger written before ``program_sha256``
    existed validates under the strict gate, so old runs stay reviewable."""
    block = decision_block(tmp_path)
    assert "program_sha256" not in block
    assert ledger_mod.validate(ledger_with(tmp_path, block), require_provenance=True) == []


def test_a_64_hex_program_digest_replays(tmp_path):
    """AC-SWP-022: when the key is present and well-formed it is accepted."""
    digest = hashlib.sha256(PROGRAM_TEXT.encode("utf-8")).hexdigest()
    block = decision_block(tmp_path, program_sha256=digest)
    assert ledger_mod.validate(ledger_with(tmp_path, block), require_provenance=True) == []


def test_a_malformed_program_digest_is_a_problem_naming_its_seq(tmp_path):
    """AC-SWP-022: a present key that is not 64 hex characters — a truncated
    paste, an inline program, a null — is a problem, and it names the seq so a
    reader can find the event without replaying the run."""
    for bad in ("not-a-digest", "0" * 63, None, 12345):
        block = decision_block(tmp_path, program_sha256=bad)
        problems = ledger_mod.validate(
            ledger_with(tmp_path, block), require_provenance=True
        )
        assert any(
            "seq 2" in problem and "program_sha256" in problem for problem in problems
        ), (bad, problems)


# ─── AC-SWP-020: the relative-path branch ────────────────────────────────────


def digest_cfg(repo, program_path, program=PROGRAM_TEXT):
    """The three fields ``program_digest`` reads; a RunConfig without its 30 peers."""
    return SimpleNamespace(repo=str(repo), program_path=program_path, program=program)


def test_a_relative_program_path_is_read_under_the_run_repo(tmp_path, monkeypatch):
    """AC-SWP-020: a relative ``program_path`` resolves against ``repo``, never cwd.

    A scheduler may run the engine from any directory; reading the cwd's
    ``program.md`` would attribute the run to bytes it never followed.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "program.md").write_text(PROGRAM_TEXT, encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "program.md").write_text("a different program\n", encoding="utf-8")
    monkeypatch.chdir(elsewhere)

    digest = config_mod.program_digest(digest_cfg(repo, "program.md"))
    assert digest == hashlib.sha256(PROGRAM_TEXT.encode("utf-8")).hexdigest()


def test_a_missing_relative_program_falls_back_to_inline_text_not_cwd(tmp_path, monkeypatch):
    """AC-SWP-020: relative and gone from the repo is the inline copy, not the cwd's.

    The pre-change code retried the bare relative path, so a same-named file in
    the working directory could be hashed instead of the run's own program.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "program.md").write_text("a different program\n", encoding="utf-8")
    monkeypatch.chdir(elsewhere)

    digest = config_mod.program_digest(digest_cfg(repo, "program.md"))
    assert digest == hashlib.sha256(PROGRAM_TEXT.encode("utf-8")).hexdigest()
    assert digest != hashlib.sha256(b"a different program\n").hexdigest()


def test_an_absolute_program_path_is_the_file_it_names(tmp_path):
    """AC-SWP-020: an absolute path is read as given, inside or outside the repo."""
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text(PROGRAM_TEXT, encoding="utf-8")

    assert config_mod.program_digest(digest_cfg(repo, str(outside))) == hashlib.sha256(
        PROGRAM_TEXT.encode("utf-8")).hexdigest()
