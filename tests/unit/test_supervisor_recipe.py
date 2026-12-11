"""PRD 21 — the unattended-loop recipe. IDs: AC-URC-001..024.

Part 1 of 2 (`test_supervisor_recipe_launch.py` carries the ladder, prompt and
launcher). The fake scheduler, the `harness` fixture and the nine launcher
helpers live in `_supervisor_support.py`, imported by both halves.

Hermetic: every case builds its own scheduler store, profile root and repo under
``tmp_path``. The scheduler is a fake CLI whose argv is logged and whose jobs store
is JSON, so a test asserts both the end state and the commands that produced it —
including the commands that must *not* be issued (no pause, no resume, no copy on a
dry run). The engine is either a stub script (prompt tests) or the real engine on a
throwaway git repo (the marker test).

The red-proofs are deliberate: AC-URC-005 snapshots the tree, AC-URC-017 asserts the
naive literal guard *fails* on the real argv shape, AC-URC-018 parses the AST for
``shell=True`` and a missing timeout with a negative control, and AC-URC-024 runs the
installer against a binding that is not the shipped one.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from _supervisor_support import (
    CONFIG_NAME,
    RECIPE,
    argv_log,
    binding,
    control,
    harness,
    install,
    jobs_of,
    launch,
    run_control,
    run_install,
    schema,
    seed,
    snapshot,
    write_installed_config,
)


# ─── recipe schema ───────────────────────────────────────────────────────────


def test_shipped_recipe_validates_and_documents_its_keys():
    """AC-URC-001: the recipe on disk passes the schema, and the schema names every key."""
    recipe, problems = schema.load(RECIPE / "recipe.json")
    assert problems == []
    assert schema.validate(recipe, RECIPE) == []
    assert set(recipe) <= set(schema.SCHEMA), set(recipe) - set(schema.SCHEMA)
    for key in schema.REQUIRED:
        assert key in recipe, key


def test_schema_refuses_a_recipe_that_would_install_nothing(tmp_path):
    """AC-URC-001b: each defect is reported, and a missing source file is one of them."""
    ok = {"name": "r", "schedule": "every 60m", "script": "run.py", "files": {"a.py": "run.py"}}
    (tmp_path / "a.py").write_text("print('x')\n")
    assert schema.validate(ok, tmp_path) == []

    without = lambda key: {k: v for k, v in ok.items() if k != key}
    cases = [
        ("name", without("name")),
        ("schedule", {**ok, "schedule": ""}),
        ("files", {**ok, "files": []}),
        ("files", {**ok, "files": {}}),
        ("script", {**ok, "script": "other.py"}),
        ("config_renames", {**ok, "config_renames": ["workspace", "repo"]}),
        ("no_agent", {**ok, "no_agent": "yes"}),
    ]
    for needle, broken in cases:
        problems = schema.validate(broken, tmp_path)
        assert any(needle in problem for problem in problems), (needle, problems)

    missing = schema.validate({**ok, "files": {"gone.py": "run.py"}}, tmp_path)
    assert any("gone.py" in problem for problem in missing)
    nested = schema.validate({**ok, "files": {"a.py": "sub/run.py"}}, tmp_path)
    assert any("bare filename" in problem for problem in nested)
    assert schema.load(tmp_path / "absent.json")[1]


# ─── install: copies, config, idempotence ────────────────────────────────────


def test_install_copies_byte_equal_files(harness):
    """AC-URC-002: the installed copy is the recipe's bytes, not a re-render."""
    assert run_install(harness) == 0
    recipe, _ = schema.load(RECIPE / "recipe.json")
    for source, installed in recipe["files"].items():
        after = harness.home / "scripts" / installed
        assert after.is_file(), installed
        assert (RECIPE / source).read_bytes() == after.read_bytes(), source


def test_config_merge_order_keeps_operator_edits_and_set_wins(harness):
    """AC-URC-003: example <- installed <- --set, and an unknown key survives."""
    write_installed_config(harness, {"idle_minutes": 3, "operator_key": "keep"})
    assert run_install(harness, "--set", "idle_minutes=7") == 0
    config = json.loads((harness.home / "scripts" / CONFIG_NAME).read_text())
    assert config["idle_minutes"] == 7
    assert config["operator_key"] == "keep"
    assert config["timezone"] == "UTC"


def test_config_renames_fold_before_the_merge(harness):
    """AC-URC-004: a retired key moves; the new key wins; the old name never lingers."""
    write_installed_config(harness, {"workspace": "/old"})
    assert run_install(harness) == 0
    config = json.loads((harness.home / "scripts" / CONFIG_NAME).read_text())
    assert config["repo"] == "/old"
    assert "workspace" not in config

    write_installed_config(harness, {"workspace": "/old", "repo": "/new"})
    assert run_install(harness) == 0
    config = json.loads((harness.home / "scripts" / CONFIG_NAME).read_text())
    assert config["repo"] == "/new"
    assert "workspace" not in config

    # The rename must reach the file even when nothing else changed: the comparison base
    # is the config on disk, not the dict the rename just mutated.
    example = json.loads((RECIPE / "config.example.json").read_text())
    without_repo = {key: value for key, value in example.items() if key != "repo"}
    write_installed_config(harness, {**without_repo, "workspace": "/moved"})
    assert run_install(harness) == 0
    on_disk = json.loads((harness.home / "scripts" / CONFIG_NAME).read_text())
    assert on_disk["repo"] == "/moved" and "workspace" not in on_disk

    moved = install.apply_renames({"a": 1}, {"a": "b"})
    assert moved == ["a -> b"]
    assert install.apply_renames({"a": 1, "b": 2}, {"a": "b"}) == ["a -> b"]


def test_dry_run_writes_nothing_and_issues_only_reads(harness, capsys):
    """AC-URC-005: the tree is identical after a dry run, and only the listing ran."""
    before = snapshot(harness.root)
    assert run_install(harness, "--dry-run") == 0
    assert snapshot(harness.root) == before
    assert not (harness.home / "scripts").exists()
    assert argv_log(harness) == ["-p overnight cron list --all"]
    out = capsys.readouterr().out
    assert "would copy" in out and "would run" in out and "[dry-run, nothing written]" in out
    # The recipe's own note is printed with the plan — the operator reads the schedule's
    # reason before installing it, not after.
    note = json.loads((RECIPE / "recipe.json").read_text())["note"]
    assert f"note: {note}" in out


def _copied_recipe(tmp_path, example_text=None):
    """A writable copy of the shipped recipe, for cases that must corrupt one file."""
    target = tmp_path / "recipe"
    target.mkdir(parents=True)
    for name in ("recipe.json", "config.example.json", "launch.py", "prompt.tmpl.txt",
                 "charter.md"):
        (target / name).write_text((RECIPE / name).read_text(), encoding="utf-8")
    if example_text is not None:
        (target / "config.example.json").write_text(example_text, encoding="utf-8")
    return target


def test_malformed_configs_are_refused_cleanly(harness, tmp_path, capsys):
    """AC-URC-003b: a config that is not an object is exit 2, never a traceback."""
    before = snapshot(harness.root)

    arrays = _copied_recipe(tmp_path / "arrays", example_text="[1, 2, 3]\n")
    assert install.main([str(arrays), "--profile", "overnight", "--root", str(harness.root),
                         "--bin", str(harness.binary)], binding=binding) == 2
    err = capsys.readouterr().err
    assert "config example" in err and "not a JSON object" in err

    broken = _copied_recipe(tmp_path / "broken", example_text="{not json")
    assert install.main([str(broken), "--profile", "overnight", "--root", str(harness.root),
                         "--bin", str(harness.binary)], binding=binding) == 2
    assert "cannot read the recipe's config example" in capsys.readouterr().err
    assert snapshot(harness.root) == before

    write_installed_config(harness, [1, 2, 3])
    before = snapshot(harness.root)
    assert install.main([str(RECIPE), "--profile", "overnight", "--root", str(harness.root),
                         "--bin", str(harness.binary)], binding=binding) == 2
    err = capsys.readouterr().err
    assert "installed config" in err and "not a JSON object" in err
    assert snapshot(harness.root) == before
    assert not harness.store.exists(), "a refused install must not create a job"


# ─── root resolution and its gate ────────────────────────────────────────────


def test_root_resolution_order_never_reads_home(monkeypatch):
    """AC-URC-006: --root -> HERMES_ROOT -> HERMES_HOME -> cwd, with the source named."""
    env = {"HERMES_ROOT": "/root-env", "HERMES_HOME": "/home-root/profiles/p", "HOME": "/decoy"}
    assert install.resolve_root(binding, "/arg", env, "/cwd") == (Path("/arg"), "--root")
    assert install.resolve_root(binding, None, env, "/cwd") == (Path("/root-env"), "HERMES_ROOT")
    assert install.resolve_root(binding, None, {"HERMES_HOME": "/home-root/profiles/p"},
                                "/cwd") == (Path("/home-root"), "HERMES_HOME")
    assert install.resolve_root(binding, None, {"HERMES_HOME": "/plain/home"},
                                "/cwd") == (Path("/plain/home"), "HERMES_HOME")
    assert install.resolve_root(binding, None, {"HOME": "/decoy/.hermes"},
                                "/cwd") == (Path("/cwd"), "cwd")
    monkeypatch.setenv("HOME", "/decoy")
    assert install._expand("~/x") != Path("/decoy/x")


def test_root_gate_refuses_a_directory_that_is_not_a_profile(harness, capsys):
    """AC-URC-007: no profile marker -> exit 2, nothing copied, nothing called."""
    elsewhere = harness.tmp / "elsewhere"
    elsewhere.mkdir()
    before = snapshot(harness.tmp)
    code = install.main([str(RECIPE), "--profile", "overnight", "--root", str(elsewhere),
                         "--bin", str(harness.binary)], binding=binding)
    assert code == 2
    assert snapshot(harness.tmp) == before
    assert argv_log(harness) == []
    assert "not a profile" in capsys.readouterr().err


# ─── install: create-vs-edit, duplicates, verification, no resume ────────────


def test_second_install_edits_the_same_job(harness):
    """AC-URC-008: one job after two installs, and the second command is an edit of its id."""
    assert run_install(harness) == 0
    first = jobs_of(harness)
    assert len(first) == 1
    assert run_install(harness) == 0
    second = jobs_of(harness)
    assert len(second) == 1
    log = argv_log(harness)
    assert any("cron create --name autoresearch-overnight" in line for line in log)
    assert any(f"cron edit {first[0]['id']}" in line for line in log)


def test_duplicate_job_is_refused_with_both_ids(harness, capsys):
    """AC-URC-009: two jobs of the recipe's name -> exit 2 naming both, nothing written."""
    harness.store.write_text(json.dumps({"jobs": [
        {"id": "aaa111", "state": "active", "name": "autoresearch-overnight",
         "schedule": "every 60m", "script": "x.py", "next_run": "-"},
        {"id": "bbb222", "state": "paused", "name": "autoresearch-overnight",
         "schedule": "every 60m", "script": "x.py", "next_run": "-"},
    ]}), encoding="utf-8")
    before = snapshot(harness.root)
    assert run_install(harness) == 2
    err = capsys.readouterr().err
    assert "aaa111" in err and "bbb222" in err
    assert snapshot(harness.root) == before


def test_state_hint_with_no_listed_job_refuses_to_create(harness, capsys):
    """AC-URC-009b: a hint the listing cannot see is a refusal, not a create.

    The state file says this profile already owns a job of the recipe's name; the listing
    (which decides) shows none. Creating there mints the duplicate job downstream paid
    for, so the install stops at exit 2 and names the stored id.
    """
    (harness.home / "cron").mkdir(parents=True)
    (harness.home / "cron" / "jobs.json").write_text(json.dumps({"jobs": [
        {"id": "st0red", "state": "active", "name": "autoresearch-overnight",
         "schedule": "every 60m", "script": "x.py", "next_run": "-"}]}), encoding="utf-8")
    before = snapshot(harness.root)

    assert run_install(harness) == 2
    err = capsys.readouterr().err
    assert "st0red" in err and "control.py status" in err
    assert "refusing to create" in err
    assert not harness.store.exists(), "a refused install must not create a job"
    assert snapshot(harness.root) == before


def test_unreadable_listing_is_never_an_empty_match_list(harness, tmp_path, capsys):
    """AC-URC-010: a listing that fails -> exit 2, and create is not guessed."""
    broken = tmp_path / "broken-scheduler"
    broken.write_text(f"#!{sys.executable}\nimport sys\nprint('no scheduler', file=sys.stderr)\n"
                      f"sys.exit(3)\n", encoding="utf-8")
    broken.chmod(0o755)
    before = snapshot(harness.root)
    code = install.main([str(RECIPE), "--profile", "overnight", "--root", str(harness.root),
                         "--bin", str(broken)], binding=binding)
    assert code == 2
    assert snapshot(harness.root) == before
    assert "refusing to guess create vs edit" in capsys.readouterr().err


def test_install_never_resumes_a_paused_job(harness):
    """AC-URC-011: install leaves the state alone, and never issues pause or resume."""
    seed(harness, state="paused")
    assert run_install(harness) == 0
    assert jobs_of(harness)[0]["state"] == "paused"
    assert not [line for line in argv_log(harness) if "cron pause" in line or "cron resume" in line]


def test_post_install_verify_fails_when_the_listing_shows_two(harness, monkeypatch, capsys):
    """AC-URC-012: a create that minted a second job is a failed install (exit 1)."""
    monkeypatch.setenv("FAKE_DUPLICATE", "1")
    assert run_install(harness) == 1
    assert "expected exactly one job" in capsys.readouterr().err


# ─── control: status, pause, resume re-read after mutating ───────────────────


def test_control_status_pause_resume(harness, capsys):
    """AC-URC-013: status is read-only; pause/resume re-read and only then exit 0."""
    seed(harness)
    assert run_control(harness, "status") == 0
    out = capsys.readouterr().out
    assert "abc123" in out and "state:" in out and "next run:" in out
    assert not [line for line in argv_log(harness) if "cron pause" in line]

    assert run_control(harness, "pause") == 0
    assert jobs_of(harness)[0]["state"] == "paused"
    assert run_control(harness, "resume") == 0
    assert jobs_of(harness)[0]["state"] == "active"


def test_control_fails_closed_on_no_job_duplicates_and_a_noop_mutation(harness, monkeypatch,
                                                                       capsys):
    """AC-URC-013b: 0 or 2 matches exit 2; a mutation that did not move exits 1."""
    assert run_control(harness, "status") == 2
    assert "install it first" in capsys.readouterr().err

    harness.store.write_text(json.dumps({"jobs": [
        {"id": "a1", "state": "active", "name": "autoresearch-overnight",
         "schedule": "s", "script": "x", "next_run": "-"},
        {"id": "b2", "state": "active", "name": "autoresearch-overnight",
         "schedule": "s", "script": "x", "next_run": "-"},
    ]}), encoding="utf-8")
    assert run_control(harness, "pause") == 2
    assert "remove the duplicates first" in capsys.readouterr().err

    seed(harness)
    monkeypatch.setenv("FAKE_NOOP", "1")
    assert run_control(harness, "pause") == 1
    assert "exited 0 but the job reads" in capsys.readouterr().err


