"""PRD 33 — the overnight launcher's installed template and its pre-fire check.

IDs: AC-SWP-030..036 (#73, #70).

Hermetic: an installed-shape scripts directory under ``tmp_path`` carries the
config, the template and the charter beside a script path that is never run.
The guards and the binding are stubbed the way ``test_supervisor_recipe`` stubs
them, so a case asserts what fired and what was skipped — never a scheduler.
The engine is a path that does not exist: every prompt probe degrades to a
labelled string, and no case waits on a subprocess it did not start.
"""

from __future__ import annotations

import hashlib
import json
import sys
from importlib import util as importlib_util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SUPERVISOR = ROOT / "autoresearch" / "supervisor"
RECIPE = SUPERVISOR / "overnight"
CONFIG_NAME = "autoresearch-overnight-launch.config.json"
SCRIPT_NAME = "autoresearch-overnight-launch.py"
LOG_NAME = "autoresearch-overnight.log"
PROMPT_NAME = "autoresearch-overnight-prompt.tmpl.txt"


def _load(name, path):
    """Load a module by path under a name of its own — no package, no sys.path edit."""
    spec = importlib_util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, path
    module = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launch = _load("sweep_launch", RECIPE / "launch.py")
guards = _load("sweep_guards", SUPERVISOR / "guards.py")


# ─── the installed-shape directory and its stubs ────────────────────────────


def config(root, **overrides):
    """The smallest config a live tick accepts; the probe targets do not exist."""
    values = {
        "repo": str(root / "repo"),
        "engine": str(root / "no-engine"),
        "state_dir": ".autoresearch",
        "lease_file": str(root / "lease.json"),
        "webui_url": "http://127.0.0.1:9",
        "profile": "default",
        "overnight_start_hour": 0,
        "overnight_end_hour": 7,
        "timezone": "UTC",
    }
    values.update(overrides)
    return values


def installed(root, cfg, templates=None):
    """A scripts directory: the config beside the script, plus any template a case needs."""
    Path(cfg["repo"]).mkdir(parents=True, exist_ok=True)
    base = root / "scripts"
    base.mkdir(parents=True, exist_ok=True)
    (base / CONFIG_NAME).write_text(json.dumps(cfg), encoding="utf-8")
    for name, text in (templates or {}).items():
        (base / name).write_text(text, encoding="utf-8")
    return base / SCRIPT_NAME


def shipped_prompt():
    """The recipe's own template, as an installed copy would carry it."""
    return (RECIPE / "prompt.tmpl.txt").read_text(encoding="utf-8")


class StubBinding:
    """The binding half the launcher calls: sessions, fire, and the ids it fired."""

    NAME = "stub"

    def __init__(self, sessions=None):
        self._sessions = [] if sessions is None else sessions
        self.fired = []

    def sessions(self, url, profile):
        return self._sessions

    def fire(self, url, profile, repo, prompt):
        self.fired.append(prompt)
        return "sid-1"


def wire(monkeypatch, stub):
    """Bind the stub and a window/process ladder that lets the tick reach the fire."""
    monkeypatch.setattr(launch, "helpers", lambda repo, name="hermes": (guards, stub))
    monkeypatch.setattr(guards, "in_window", lambda **kwargs: True)
    monkeypatch.setattr(guards, "live_process", lambda: None)


def log_text(script):
    path = script.parent / LOG_NAME
    return path.read_text(encoding="utf-8") if path.is_file() else ""


# ─── #73: the rendered template is the installed one ────────────────────────


def test_installed_prefix_template_is_rendered_in_both_paths(tmp_path, monkeypatch, capsys):
    """AC-SWP-030: the template beside the installed script wins over the packaged one.

    Both paths are covered because they render twice: ``--dry-run`` prints, and the
    live tick hands the prompt to the binding. A launcher that renders the packaged
    template would pass neither assertion — the shipped text names no test corpus.
    """
    script = installed(tmp_path, config(tmp_path), {
        PROMPT_NAME: "INSTALLED TEMPLATE ${repo}\n",
        "prompt.tmpl.txt": "PLAIN TEMPLATE ${repo}\n",
    })

    assert launch.main(["--dry-run"], script=script) == 0
    printed = capsys.readouterr().out
    assert "INSTALLED TEMPLATE" in printed
    assert "PLAIN TEMPLATE" not in printed
    assert "Autoresearch — overnight run." not in printed
    assert "pre_fire_cmd" not in printed

    stub = StubBinding()
    wire(monkeypatch, stub)
    assert launch.main(["--force"], script=script) == 0
    assert len(stub.fired) == 1
    assert "INSTALLED TEMPLATE" in stub.fired[0]
    assert "PLAIN TEMPLATE" not in stub.fired[0]


def test_target_keys_seed_the_prompt(tmp_path, capsys):
    """AC-SWP-031: ``target_repo`` and ``target_profile`` reach the rendered prompt.

    With a target set, every ``--repo .`` in the shipped template becomes the target:
    a session told to measure one tree must not be handed commands that measure this
    one instead.
    """
    script = installed(tmp_path, config(tmp_path, target_repo="/srv/measured-checkout",
                                       target_profile="vanilla-open-design"),
                       {PROMPT_NAME: shipped_prompt()})

    assert launch.main(["--dry-run"], script=script) == 0
    text = capsys.readouterr().out
    assert "Target repo" in text and "/srv/measured-checkout" in text
    assert "Target profile: vanilla-open-design" in text
    assert text.count("--repo /srv/measured-checkout") == 4
    assert "--repo ." not in text
    # The repo line names the harness checkout, not the measured tree: with a target
    # set, ``repo`` is where the session opens, and the target is what it measures.
    assert "the harness checkout" in text
    assert "the measured checkout" not in text


#: The default ctx is literal so the pinned digest cannot drift with tmp paths, a
#: clock, or a probe that answers differently on another host. Every key the shipped
#: template substitutes is present; a template edit that changes the default render
#: fails the digest, which is the point.
DEFAULT_CTX = {
    "repo": "<repo>",
    "repo_role": "the measured checkout; this session was opened here",
    "target_repo": "",
    "repo_arg": ".",
    "target_line": "",
    "engine": "<engine>",
    "target_profile": "example",
    "state_dir": "<state_dir>",
    "max_iterations": 5,
    "max_wall_minutes": 45,
    "max_wall_seconds": 2700,
    "fired_at": "2026-12-11 00:00 UTC",
    "objective_line": "<objective>",
    "engine_status": "<status>",
    "last_record": "<record>",
    "engine_doctor": "<doctor>",
    "catalog": "<catalog>",
    "charter": "<charter>",
}

#: sha256 of the shipped template rendered with ``DEFAULT_CTX`` (no target keys).
DEFAULT_PROMPT_SHA256 = "f3a95c8ae5b140725d36b5b7440623d54ffb2f32d3079bcd31922186ad0d2ad2"


def test_empty_target_keys_render_the_pinned_default_prompt():
    """AC-SWP-031: no target keys means the default prompt is the pinned one.

    A pinned digest replaces the old ``git show HEAD:`` comparison: that compared
    the working template against whatever the branch point held, so it could not
    fail on a prose edit, and it skipped entirely without history. The digest is of
    the *rendered* default, so both the template text and the substitution are
    pinned; the shape assertions below keep the failure readable.
    """
    text = launch.render(dict(DEFAULT_CTX), template_text=shipped_prompt())
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == DEFAULT_PROMPT_SHA256
    # The identity is only worth asserting if the template still carries the shape the
    # keys replace: four relative ``--repo`` arguments and no target line at all.
    assert text.count("--repo .") == 4
    assert "Target repo" not in text
    assert "${" not in text


# ─── #70: an optional pre-fire check can veto the fire ──────────────────────


def test_pre_fire_cmd_must_be_an_argv_list(tmp_path, capsys):
    """AC-SWP-032: a string is refused at config load, by name; a list is accepted."""
    script = installed(tmp_path, config(tmp_path, pre_fire_cmd="make check"))
    with pytest.raises(launch.ConfigError, match="pre_fire_cmd"):
        launch.load_config(script)

    assert launch.main(["--dry-run"], script=script) == 2
    assert "pre_fire_cmd" in capsys.readouterr().err

    for bad in (["make", ""], {"cmd": "make"}, 7):
        (script.parent / CONFIG_NAME).write_text(
            json.dumps(config(tmp_path, pre_fire_cmd=bad)), encoding="utf-8")
        with pytest.raises(launch.ConfigError, match="pre_fire_cmd"):
            launch.load_config(script)

    (script.parent / CONFIG_NAME).write_text(
        json.dumps(config(tmp_path, pre_fire_cmd=[])), encoding="utf-8")
    assert launch.load_config(script)["pre_fire_cmd"] == []


def test_an_unknown_config_key_refuses_the_tick_and_names_it(tmp_path, capsys):
    """AC-SWP-032: a misspelt key is a configuration error, never a silent default.

    ``pre_fire_cmds`` looks like the veto and validates nothing: before this check a
    dry run exited 0 with the check silently absent. The ladder is fail-closed, so an
    unreadable intent is refused loudly — exit 2, stderr naming the key.
    """
    script = installed(tmp_path, config(tmp_path, pre_fire_cmds=["make", "check"]))
    with pytest.raises(launch.ConfigError, match="pre_fire_cmds"):
        launch.load_config(script)

    assert launch.main(["--dry-run"], script=script) == 2
    err = capsys.readouterr().err
    assert "pre_fire_cmds" in err and "unknown config key" in err

    (script.parent / CONFIG_NAME).write_text(
        json.dumps(config(tmp_path, second_typo=1, first_typo=2)), encoding="utf-8")
    with pytest.raises(launch.ConfigError) as caught:
        launch.load_config(script)
    # Every unknown key is named, in a stable order, so one run repairs them all.
    assert "first_typo" in str(caught.value) and "second_typo" in str(caught.value)
    assert str(caught.value).index("first_typo") < str(caught.value).index("second_typo")


def test_a_malformed_config_is_a_configuration_error_not_a_traceback(tmp_path, capsys):
    """AC-SWP-032: unparseable or non-object JSON is exit 2 with a line, not exit 1.

    A scheduler reads exit codes: a bare traceback is exit 1, which reads as "the
    tick failed" and hides that the deployment is misconfigured.
    """
    script = installed(tmp_path, config(tmp_path))
    path = script.parent / CONFIG_NAME

    for raw, needle in (("{\"profile\": ", "JSONDecodeError"),
                        ("[]", "not a JSON object")):
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(launch.ConfigError, match=needle):
            launch.load_config(script)
        assert launch.main(["--dry-run"], script=script) == 2
        err = capsys.readouterr().err
        assert "overnight:" in err and CONFIG_NAME in err
        assert "Traceback" not in err


def test_pre_fire_timeout_must_be_a_positive_number(tmp_path):
    """AC-SWP-032: 0, a negative, a string and a bool are all refused by name."""
    for bad in (0, -1, "60", True):
        (tmp_path / CONFIG_NAME).write_text(
            json.dumps(config(tmp_path, pre_fire_timeout=bad)), encoding="utf-8")
        with pytest.raises(launch.ConfigError, match="pre_fire_timeout"):
            launch.load_config(tmp_path / SCRIPT_NAME)


def test_pre_fire_cmd_zero_exit_lets_the_tick_fire(tmp_path, monkeypatch):
    """AC-SWP-033: a passing check costs nothing — the tick fires as before."""
    cmd = [sys.executable, "-c", "print('check ok')"]
    script = installed(tmp_path, config(tmp_path, pre_fire_cmd=cmd))
    stub = StubBinding()
    wire(monkeypatch, stub)

    assert launch.main(["--force"], script=script) == 0
    assert len(stub.fired) == 1
    assert "pre_fire_cmd" not in log_text(script)


def test_pre_fire_cmd_failure_skips_and_never_fires(tmp_path, monkeypatch):
    """AC-SWP-034: a non-zero exit or an unrunnable argv logs a skip, exit 0, no fire."""
    cases = (
        ("exit", [sys.executable, "-c", "raise SystemExit(1)"], "pre_fire_cmd: exit 1"),
        ("error", ["no-such-checker", "--strict"], "pre_fire_cmd: error"),
    )
    for name, cmd, reason in cases:
        root = tmp_path / name
        script = installed(root, config(root, pre_fire_cmd=cmd))
        stub = StubBinding()
        wire(monkeypatch, stub)

        assert launch.main(["--force"], script=script) == 0
        assert stub.fired == []
        log = log_text(script)
        assert f"skip, {reason}" in log


def test_pre_fire_cmd_runs_in_the_harness_checkout(tmp_path, monkeypatch):
    """AC-SWP-034: the check's cwd is ``repo`` (the harness checkout), not a target.

    A check that reads the tree it is vetoing must not be handed the wrong one; the
    test pins the working directory a child actually sees, and the OSError message
    names the argv element that could not start.
    """
    cmd = [sys.executable, "-c",
           "import os, sys; sys.stderr.write(os.getcwd()); raise SystemExit(1)"]
    script = installed(tmp_path, config(tmp_path, pre_fire_cmd=cmd))
    stub = StubBinding()
    wire(monkeypatch, stub)

    assert launch.main(["--force"], script=script) == 0
    assert stub.fired == []
    repo = Path(config(tmp_path)["repo"]).resolve()
    assert f"pre_fire_cmd: exit 1 — {repo}" in log_text(script)

    broken = installed(tmp_path / "missing", config(tmp_path / "missing",
                                                    pre_fire_cmd=["no-such-checker"]))
    stub = StubBinding()
    wire(monkeypatch, stub)
    assert launch.main(["--force"], script=broken) == 0
    assert stub.fired == []
    assert "pre_fire_cmd: error — FileNotFoundError: no-such-checker" in log_text(broken)


def test_a_long_pre_fire_tail_is_bounded_in_the_skip_message(tmp_path, monkeypatch):
    """AC-SWP-034: a chatty check cannot flood the log — the tail is capped at 200."""
    cmd = [sys.executable, "-c",
           "import sys; sys.stderr.write('x' * 5000); raise SystemExit(3)"]
    script = installed(tmp_path, config(tmp_path, pre_fire_cmd=cmd))
    stub = StubBinding()
    wire(monkeypatch, stub)

    assert launch.main(["--force"], script=script) == 0
    assert stub.fired == []
    log = log_text(script)
    assert "skip, pre_fire_cmd: exit 3 — " + "x" * 200 + " (" in log
    assert "x" * 201 not in log


def test_pre_fire_cmd_timeout_skips_and_never_fires(tmp_path, monkeypatch):
    """AC-SWP-035: a bounded check that overruns is a skip, not a fire and not a crash."""
    cmd = [sys.executable, "-c", "import time; time.sleep(30)"]
    script = installed(tmp_path, config(tmp_path, pre_fire_cmd=cmd, pre_fire_timeout=0.25))
    stub = StubBinding()
    wire(monkeypatch, stub)

    assert launch.main(["--force"], script=script) == 0
    assert stub.fired == []
    assert "skip, pre_fire_cmd: timeout" in log_text(script)


def test_dry_run_reports_the_pre_fire_command_and_runs_nothing(tmp_path, monkeypatch, capsys):
    """AC-SWP-036: ``--dry-run`` prints the argv it would run and starts nothing."""
    marker = tmp_path / "ran.txt"
    cmd = [sys.executable, "-c", f"open({str(marker)!r}, 'w').write('ran')"]
    script = installed(tmp_path, config(tmp_path, pre_fire_cmd=cmd))

    def explode(*args, **kwargs):
        raise AssertionError("a dry run must not load the guards")

    monkeypatch.setattr(launch, "helpers", explode)
    assert launch.main(["--dry-run"], script=script) == 0
    out = capsys.readouterr().out
    assert "pre_fire_cmd" in out and " ".join(cmd) in out
    assert not marker.exists()
