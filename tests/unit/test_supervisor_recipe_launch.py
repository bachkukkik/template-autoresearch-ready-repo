"""PRD 21 — the unattended-loop recipe: guard ladder, prompt, launcher.

Part 2 of the AC-URC-001..024 module (part 1: `test_supervisor_recipe.py`).
Split for the 40 KB cap; test functions move unchanged, except the lease
rename in AC-URC-022c.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from _supervisor_support import (
    ENGINE,
    RECIPE,
    ROOT,
    SUPERVISOR,
    binding,
    control,
    guards,
    harness,
    install,
    launch,
    snapshot,
)


# ─── the guard ladder, as pure functions ─────────────────────────────────────


def _at(hour, minute=0):
    return datetime(2026, 11, 16, hour, minute, tzinfo=timezone.utc)


def test_window_boundaries_and_zones():
    """AC-URC-014: [start, end), wrap, equal-hours, and a named zone that is not UTC."""
    assert guards.in_window(_at(0), 0, 7, "UTC") is True
    assert guards.in_window(_at(6, 59), 0, 7, "UTC") is True
    assert guards.in_window(_at(7, 0), 0, 7, "UTC") is False
    assert guards.in_window(_at(23), 22, 6, "UTC") is True
    assert guards.in_window(_at(3), 22, 6, "UTC") is True
    assert guards.in_window(_at(12), 22, 6, "UTC") is False
    assert guards.in_window(_at(12), 5, 5, "UTC") is True
    assert guards.in_window(_at(12), 0, 7, "Asia/Bangkok") is False
    with pytest.raises(Exception):
        guards.in_window(_at(12), 0, 7, "Not/AZone")


def test_busy_session_reads_every_session_and_the_idle_floor():
    """AC-URC-015: streaming blocks, a quiet floor blocks, another profile does not."""
    now = 1_800_000_000.0
    streaming = [{"session_id": "s1", "profile": "p", "is_streaming": True, "updated_at": 0}]
    assert guards.busy_session(streaming, now=now, idle_minutes=10, profile="p") == "s1"
    recent = [{"session_id": "s2", "profile": "p", "updated_at": now - 120}]
    assert guards.busy_session(recent, now=now, idle_minutes=10, profile="p") == "s2"
    old = [{"session_id": "s3", "profile": "p", "updated_at": now - 11 * 60}]
    assert guards.busy_session(old, now=now, idle_minutes=10, profile="p") is None
    other = [{"session_id": "s4", "profile": "q", "updated_at": now - 60}]
    assert guards.busy_session(other, now=now, idle_minutes=10, profile="p") is None
    assert guards.busy_session([], now=now, idle_minutes=10, profile="p") is None


def test_marker_state_fails_closed(tmp_path):
    """AC-URC-016: absent -> clear; live -> block; dead pid -> clear; unreadable -> block."""
    marker = tmp_path / "round.marker"
    assert guards.marker_state(marker) == (False, "no marker")

    marker.write_text(json.dumps({"pid": os.getpid(), "epoch": time.time(), "started": "now"}))
    blocking, reason = guards.marker_state(marker)
    assert blocking is True and "run pid" in reason

    live = subprocess.Popen([sys.executable, "-c", "pass"])
    live.wait()
    marker.write_text(json.dumps({"pid": live.pid, "epoch": time.time(), "started": "then"}))
    assert guards.marker_state(marker)[0] is False

    marker.write_text("{not json")
    assert guards.marker_state(marker)[0] is True
    marker.write_text(json.dumps({"started": "no pid"}))
    assert guards.marker_state(marker)[0] is True
    marker.write_text(json.dumps({"pid": os.getpid(), "started": "no epoch"}))
    assert guards.marker_state(marker)[0] is True


REAL_RUN = "python3 -P -m autoresearch run --repo /r --agent command --max-iterations 2"
FLAGGED_RUN = "python3 -P -m autoresearch --repo /r run --agent command"
NON_ROUNDS = [
    "python3 -P -m autoresearch status --repo /r",
    "python3 -P -m autoresearch objective resolve --leg val_bpb",
    "vim autoresearch/README.md",
    "bash bin/autoresearch doctor",
    "grep -r autoresearch/ docs/",
]


def test_round_marker_matches_the_argv_shape_actually_used():
    """AC-URC-017: the broad prefilter sees the line, the specific pattern decides."""
    assert guards.process_in_flight([REAL_RUN]) == REAL_RUN
    assert guards.process_in_flight([FLAGGED_RUN]) == FLAGGED_RUN
    for line in NON_ROUNDS:
        assert guards.process_in_flight([line]) is None, line
    for line in [REAL_RUN, FLAGGED_RUN]:
        assert re.search(guards.ROUND_PREFILTER, line)

    naive = re.compile(r"autoresearch run")
    assert naive.search(REAL_RUN)
    assert not naive.search(FLAGGED_RUN), "the literal guard must fail on flags — that was PR #40"
    assert guards.ROUND_PATTERN.search(FLAGGED_RUN)


def _subprocess_problems(paths):
    problems = []
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            if node.func.attr != "run" or getattr(node.func.value, "id", "") != "subprocess":
                continue
            keywords = {kw.arg: kw.value for kw in node.keywords}
            shell = keywords.get("shell")
            if isinstance(shell, ast.Constant) and shell.value:
                problems.append(f"{path}:{node.lineno} shell=True")
            if "timeout" not in keywords:
                problems.append(f"{path}:{node.lineno} no timeout")
    return problems


def test_no_shell_true_and_every_child_is_timed():
    """AC-URC-018: the new modules never use a shell and every child has a timeout."""
    paths = sorted(SUPERVISOR.glob("*.py")) + [RECIPE / "launch.py",
                                               ENGINE / "autoresearch" / "marker.py"]
    assert _subprocess_problems(paths) == []

    snippet = "import subprocess\nsubprocess.run(['x'], shell=True)\n"
    probe = Path(__file__).parent / f"_probe_shell_{os.getpid()}.py"
    probe.write_text(snippet, encoding="utf-8")
    try:
        found = _subprocess_problems([probe])
    finally:
        probe.unlink()
    assert any("shell=True" in item for item in found)
    assert any("no timeout" in item for item in found)


# ─── the prompt: rendered from repo state, naming only real commands ─────────

STUB_ENGINE = '''
import sys

if "status" in sys.argv:
    print("round 4 · value 10 -> 9 (kept)")
elif "doctor" in sys.argv:
    print("stub-adapter 1.0")
elif "--help" in sys.argv:
    print("usage: autoresearch {init,run,status,report,objective,doctor} ...")
else:
    print("unexpected argv: " + " ".join(sys.argv[1:]), file=sys.stderr)
    sys.exit(2)
'''


def stub_engine(tmp_path):
    path = tmp_path / "engine"
    path.write_text(f"#!{sys.executable}\n" + STUB_ENGINE, encoding="utf-8")
    path.chmod(0o755)
    return path


def prompt_context(tmp_path, state=None):
    engine = stub_engine(tmp_path)
    state = state or (tmp_path / "state")
    state.mkdir(exist_ok=True)
    cfg = launch.merge_config({"repo": str(ROOT), "engine": str(engine),
                               "state_dir": str(state)})
    return launch.gather_context(cfg, ROOT, str(engine)), engine, state


def test_prompt_renders_the_active_leg_record_and_charter(tmp_path):
    """AC-URC-019: objective leg, engine status/doctor, last verdict, charter — no placeholder."""
    state = tmp_path / "state"
    state.mkdir()
    (state / "record.json").write_text(json.dumps({
        "verdict": "improved",
        "readings": [{"name": "val_bpb", "before": 1.2, "after": 1.1, "unit": "bits/byte"}],
    }), encoding="utf-8")
    ctx, engine, _ = prompt_context(tmp_path, state)
    text = launch.render(ctx, template_text=(RECIPE / "prompt.tmpl.txt").read_text())

    assert "template-val-bpb" in text and "val_bpb" in text
    assert "round 4 · value 10 -> 9" in text
    assert "stub-adapter 1.0" in text
    assert "verdict improved" in text and "1.2 -> 1.1" in text
    assert "ADOPTER-SUPPLIED" in text and "Overnight charter" in text
    assert "${" not in text and "<seconds>" not in text
    # The config speaks minutes; the engine's --max-wall takes seconds. One derived value.
    assert "--max-wall 2700" in text
    assert str(engine) in text


def test_prompt_objective_line_degrades_without_raising():
    """AC-URC-019b: a missing or broken record is a labelled string, never an exception."""
    assert "did not parse" in launch.objective_line("{not json")
    assert "no active objective" in launch.objective_line(json.dumps({"objectives": []}))
    line = launch.objective_line(json.dumps({"objectives": [{
        "id": "only", "status": "active", "legs": [{"name": "m", "direction": "higher",
                                                    "unit": "u", "command": "c",
                                                    "repeats": 1, "noise_floor": 0.1}],
        "weights": {"m": 1.0}, "rotation": ["m"]}]}))
    assert "only (active): leg m" in line and "higher is better" in line
    assert "guard '(none)'" in line


def test_prompt_names_only_commands_the_engine_has(tmp_path):
    """AC-URC-020: every verb the prompt names exists; an invented verb would fail."""
    from autoresearch import cli

    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    verbs = set(sub.choices) | {"profile"}
    ctx, engine, _ = prompt_context(tmp_path)
    text = launch.render(ctx, template_text=(RECIPE / "prompt.tmpl.txt").read_text())
    named = set(re.findall(re.escape(str(engine)) + r" ([a-z][a-z-]*)", text))
    assert named, text[:400]
    assert named <= verbs, named - verbs
    assert "frobnicate" not in verbs


# ─── the launcher: dry-run inert, ladder order, fire ─────────────────────────


def launcher_script(tmp_path, config):
    """An installed-shape directory: config, template and charter beside the script."""
    base = tmp_path / "scripts"
    base.mkdir()
    (base / "autoresearch-overnight-launch.config.json").write_text(json.dumps(config), encoding="utf-8")
    (base / "autoresearch-overnight-prompt.tmpl.txt").write_text(
        (RECIPE / "prompt.tmpl.txt").read_text(), encoding="utf-8")
    (base / "autoresearch-overnight-charter.md").write_text(
        (RECIPE / "charter.md").read_text(), encoding="utf-8")
    return base / "autoresearch-overnight-launch.py"


def base_config(tmp_path, **overrides):
    engine = stub_engine(tmp_path)
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    config = {"repo": str(ROOT), "engine": str(engine), "state_dir": str(state),
              "lease_file": str(tmp_path / "lease.json"),
              "webui_url": "http://127.0.0.1:9", "profile": "default",
              "overnight_start_hour": 0, "overnight_end_hour": 7, "timezone": "UTC"}
    config.update(overrides)
    return config


def test_launcher_dry_run_touches_nothing_and_consults_no_guard(tmp_path, monkeypatch, capsys):
    """AC-URC-021: --dry-run renders and returns before the guard helpers are even loaded."""
    script = launcher_script(tmp_path, base_config(tmp_path))
    before = snapshot(tmp_path)

    def explode(*args, **kwargs):
        raise AssertionError("a dry run must not load the guards")

    monkeypatch.setattr(launch, "helpers", explode)
    assert launch.main(["--dry-run"], script=script) == 0
    out = capsys.readouterr().out
    assert "template-val-bpb" in out and "${" not in out
    assert snapshot(tmp_path) == before


class StubBinding:
    """A binding-shaped object: the launcher's half of the interface only."""

    NAME = "stub"

    def __init__(self, sessions=None, error=None):
        self._sessions = sessions or []
        self._error = error
        self.fired = []

    def sessions(self, url, profile):
        if self._error:
            raise self._error
        return self._sessions

    def fire(self, url, profile, repo, prompt):
        self.fired.append(prompt)
        return "sid-1"


def wire(monkeypatch, stub, window=True, process=None):
    monkeypatch.setattr(launch, "helpers", lambda repo, name="hermes": (guards, stub))
    monkeypatch.setattr(guards, "in_window", lambda **kwargs: window)
    monkeypatch.setattr(guards, "live_process", lambda: process)


def test_launcher_api_error_logs_and_never_fires(tmp_path, monkeypatch):
    """AC-URC-022: an unreadable session API is a logged skip, not a blind fire."""
    script = launcher_script(tmp_path, base_config(tmp_path))
    stub = StubBinding(error=RuntimeError("connection refused"))
    wire(monkeypatch, stub)
    assert launch.main(["--force"], script=script) == 0
    log = (script.parent / "autoresearch-overnight.log").read_text()
    assert "api-error RuntimeError" in log and "not firing blind" in log
    assert stub.fired == []


def test_launcher_outside_the_window_is_silent(tmp_path, monkeypatch):
    """AC-URC-022b: outside [start, end) the tick ends with no log line and no call."""
    script = launcher_script(tmp_path, base_config(tmp_path))
    stub = StubBinding(sessions=[])
    wire(monkeypatch, stub, window=False)
    assert launch.main([], script=script) == 0
    assert not (script.parent / "autoresearch-overnight.log").exists()
    assert stub.fired == []


def test_launcher_busy_session_and_held_lane_both_block(tmp_path, monkeypatch):
    """AC-URC-022c: a working session blocks; so does a lane a live holder holds."""
    config = base_config(tmp_path)
    script = launcher_script(tmp_path, config)

    busy = StubBinding(sessions=[{"session_id": "s-live", "profile": "default",
                                  "is_streaming": True, "updated_at": 0}])
    wire(monkeypatch, busy)
    assert launch.main(["--force"], script=script) == 0
    assert busy.fired == []
    assert "s-live is live — no fire" in (script.parent / "autoresearch-overnight.log").read_text()

    lease = Path(config["lease_file"])
    lease.write_text(json.dumps({"lanes": {"overnight": {
        "holder": "other-launcher", "pid": os.getpid(), "pgid": os.getpgid(0),
        "started_at": time.time(), "max_seconds": 21600.0}}}))
    idle = StubBinding(sessions=[])
    wire(monkeypatch, idle)
    assert launch.main(["--force"], script=script) == 0
    assert idle.fired == []
    assert "a run is in play" in (script.parent / "autoresearch-overnight.log").read_text()


def test_launcher_live_round_marker_blocks_beside_a_free_lane(tmp_path, monkeypatch):
    """AC-URC-022c: a live round marker still blocks — a manual run takes no lane.

    The lease covers launchers; the engine's round marker covers what no lease can
    see — a manual ``autoresearch run`` that never claimed the lane. Both guards
    run, marker first, so neither replaces the other.
    """
    config = base_config(tmp_path)
    script = launcher_script(tmp_path, config)
    marker = Path(config["state_dir"]) / "round.marker"
    marker.parent.mkdir(parents=True, exist_ok=True)
    live = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        marker.write_text(json.dumps({"pid": live.pid, "epoch": time.time(),
                                      "started": "now"}), encoding="utf-8")
        stub = StubBinding(sessions=[])
        wire(monkeypatch, stub)
        assert launch.main(["--force"], script=script) == 0
        assert stub.fired == []
        log = (script.parent / "autoresearch-overnight.log").read_text()
        assert "round marker" in log and "no fire" in log
        # The marker guard runs before the claim, so the lane was never touched.
        assert not Path(config["lease_file"]).exists()
    finally:
        live.kill()
        live.wait(timeout=10)


def test_launcher_fires_once_and_records_the_session(tmp_path, monkeypatch, capsys):
    """AC-URC-022d: the idle tick fires one session with the rendered prompt and records it."""
    config = base_config(tmp_path)
    script = launcher_script(tmp_path, config)
    stub = StubBinding(sessions=[])
    wire(monkeypatch, stub)
    assert launch.main(["--force"], script=script) == 0
    assert len(stub.fired) == 1
    assert "template-val-bpb" in stub.fired[0] and "Overnight charter" in stub.fired[0]
    state = json.loads((script.parent / "autoresearch-overnight-state.json").read_text())
    assert state["session_id"] == "sid-1"
    assert "fired autoresearch session sid-1" in capsys.readouterr().out


def test_launcher_state_write_failure_does_not_fail_the_tick(tmp_path, monkeypatch, capsys):
    """AC-URC-022e: a fired session with an unwritable state file is still exit 0."""
    config = base_config(tmp_path)
    script = launcher_script(tmp_path, config)
    stub = StubBinding(sessions=[])
    wire(monkeypatch, stub)
    # An unwritable target, without depending on permissions: a directory where the JSON
    # file belongs makes read_text and write_text both raise OSError.
    (script.parent / "autoresearch-overnight-state.json").mkdir()

    assert launch.main(["--force"], script=script) == 0
    assert len(stub.fired) == 1
    log = (script.parent / "autoresearch-overnight.log").read_text()
    assert "fired sid-1 but the state file is unwritable" in log
    assert "fired autoresearch session sid-1" in capsys.readouterr().out


# ─── the engine writes the marker ───────────────────────────────────────────


def test_engine_run_writes_and_clears_the_round_marker(tmp_path):
    """AC-URC-023: a run announces itself in the marker file and removes it at exit."""
    from test_engine_support import init_run, make_target, run_args, run_cli, write_agent
    from autoresearch import marker as marker_mod

    # One spelling of both names across the writer and the guard, or the file the run
    # writes is not the file the ladder reads.
    assert (marker_mod.ENV, marker_mod.FILENAME) == (guards.MARKER_ENV, guards.MARKER_NAME)

    repo = make_target(tmp_path)
    init_run(repo)
    marker = repo / ".autoresearch" / "round.marker"
    seen = tmp_path / "seen.json"
    agent = write_agent(tmp_path, f'''
import json, pathlib
marker = pathlib.Path({str(marker)!r})
pathlib.Path({str(seen)!r}).write_text(marker.read_text() if marker.is_file() else "ABSENT")
print("CHANGE: nothing to do")
''')
    assert run_cli(run_args(repo, agent, extra=["--max-iterations", "1"])) == 0
    assert not marker.exists()
    payload = json.loads(seen.read_text())
    assert isinstance(payload, dict) and payload["pid"] > 0
    assert payload["repo"] == str(repo)


# ─── the installer is scheduler-agnostic ────────────────────────────────────


class FakeBinding:
    """A second scheduler: every name the installer and controller use, no Hermes anywhere."""

    NAME = "fake"
    ROOT_ENV = ("FAKE_ROOT", "FAKE_SCOPE")
    BIN_ENV = "FAKE_BIN"
    PROFILE_ENV = "FAKE_PROFILE"

    def __init__(self):
        self.calls = []
        self.jobs = []

    def root_from_home(self, value):
        path = Path(value)
        return path.parent.parent if path.parent.name == "profiles" else path

    def profile_home(self, root, profile):
        root = Path(root)
        return root if profile == "default" else root / "profiles" / profile

    def is_profile(self, home):
        return (Path(home) / "config.yaml").is_file()

    def cli_env(self, root):
        return {**os.environ, "FAKE_SCOPE": str(root)}

    def list_jobs(self, binary, profile, root):
        self.calls.append("list")
        return list(self.jobs), None

    def job_argv(self, binary, profile, recipe, job_id=None):
        self.calls.append(("job", job_id))
        if job_id is None:
            self.jobs = [{"id": "fake-1", "state": "active", "name": recipe["name"],
                          "schedule": recipe["schedule"], "script": recipe["script"],
                          "next_run": "later"}]
        return [sys.executable, "-c", "pass"]

    def state_argv(self, binary, profile, verb, job_id):
        return [sys.executable, "-c", "pass"]

    def sessions(self, url, profile):
        return []

    def fire(self, url, profile, repo, prompt):
        return "sid"

    def read_hint(self, home, name):
        return None


def test_install_runs_against_a_binding_that_is_not_hermes(harness):
    """AC-URC-024: the installer's only scheduler knowledge is the binding it is given."""
    fake = FakeBinding()
    code = install.main([str(RECIPE), "--profile", "overnight", "--root", str(harness.root),
                         "--bin", "fake-scheduler"], binding=fake)
    assert code == 0
    assert fake.calls == ["list", ("job", None), "list"]
    assert (harness.home / "scripts" / "autoresearch-overnight-launch.py").is_file()
    # The seam, in source: no caller carries a scheduler command, env name or alias. The
    # binding module is exempt — it *is* the scheduler.
    for name in ("install.py", "control.py", "overnight/launch.py"):
        source = (SUPERVISOR / name).read_text(encoding="utf-8")
        for coupling in ("cron list", "cron create", "cron edit", "cron pause", "cron resume",
                         "HERMES_", "--hermes-root"):
            assert coupling not in source, (name, coupling)


def test_launcher_helpers_resolve_from_the_real_repo():
    """AC-URC-024b: the real modules load by path — unpatched, so a broken helper is red.

    Every launcher test patches ``helpers``; a helper that cannot be imported would then
    stay green while every real fire skipped. This case imports the shipped pair the way
    a fire does and asserts the functions the ladder calls are on them.
    """
    guard_mod, binding_mod = launch.helpers(ROOT, "hermes")

    assert guard_mod.__file__ == str(SUPERVISOR / "guards.py")
    assert binding_mod.__file__ == str(SUPERVISOR / "hermes_binding.py")
    for name in ("in_window", "busy_session", "marker_state", "marker_path",
                 "live_process", "log_skip"):
        assert callable(getattr(guard_mod, name)), name
    for name in ("NAME", "URL_ENV", "sessions", "fire", "list_jobs", "profile_home"):
        assert hasattr(binding_mod, name), name
    assert binding_mod.NAME == "hermes"
    # The failures are a named exception, not an ImportError from the loader.
    with pytest.raises(launch.HelpersUnavailable):
        launch.helpers(ROOT / "no-such-repo", "hermes")
    with pytest.raises(launch.HelpersUnavailable):
        launch.helpers(ROOT, "no-such-binding")
