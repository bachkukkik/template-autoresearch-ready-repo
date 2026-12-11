"""Shared harness for the two AC-URC-001..024 modules.

Split out of `test_supervisor_recipe.py` when the module crossed the 40 KB cap:
the fake scheduler, the `harness` fixture and the nine launcher helpers were
byte-identical in both halves. Importing them keeps every test body unchanged —
the helper names resolve as module globals, exactly as they did in-file.
"""

from __future__ import annotations

import hashlib
import json
import sys
import types
from importlib import util as importlib_util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SUPERVISOR = ROOT / "autoresearch" / "supervisor"
RECIPE = SUPERVISOR / "overnight"
ENGINE = ROOT / "autoresearch" / "engine"
CONFIG_NAME = "autoresearch-overnight-launch.config.json"


def _load(name, path):
    """Load a module by path under a name of its own — no package, no sys.path edit."""
    spec = importlib_util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, path
    module = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


schema = _load("sup_schema", SUPERVISOR / "schema.py")
guards = _load("sup_guards", SUPERVISOR / "guards.py")
install = _load("sup_install", SUPERVISOR / "install.py")
control = _load("sup_control", SUPERVISOR / "control.py")
launch = _load("sup_launch", RECIPE / "launch.py")
binding = install.load_binding("hermes")


# ─── the fake scheduler ──────────────────────────────────────────────────────

FAKE_BODY = '''
import json
import os
import secrets
import sys
from pathlib import Path

STORE = Path(os.environ["FAKE_JOBS"])
LOG = os.environ.get("FAKE_LOG")
ROOT = Path(os.environ["FAKE_ROOT"])
PROFILE = "default"


def jobs():
    if not STORE.is_file():
        return []
    return json.loads(STORE.read_text()).get("jobs", [])


def save(found):
    STORE.write_text(json.dumps({"jobs": found}, indent=1))
    home = ROOT if PROFILE == "default" else ROOT / "profiles" / PROFILE
    (home / "cron").mkdir(parents=True, exist_ok=True)
    (home / "cron" / "jobs.json").write_text(json.dumps({"jobs": found}, indent=1))


def render(found):
    print("Jobs for profile " + PROFILE + ":")
    for job in found:
        print("  " + job["id"] + " [" + job["state"] + "]")
        print("    Name: " + job["name"])
        print("    Schedule: " + str(job["schedule"]))
        print("    Script: " + str(job["script"]))
        print("    Next run: " + str(job["next_run"]))


def flag(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv):
    global PROFILE
    if LOG:
        with Path(LOG).open("a") as handle:
            handle.write(" ".join(argv) + "\\n")
    if argv[:1] == ["-p"] and len(argv) > 1:
        PROFILE = argv[1]
        argv = argv[2:]
    if argv[:2] == ["cron", "list"]:
        render(jobs())
        return 0
    found = jobs()
    if argv[:2] == ["cron", "create"]:
        new = {"id": secrets.token_hex(6), "state": "active", "name": flag(argv, "--name"),
               "schedule": flag(argv, "--schedule"), "script": flag(argv, "--script"),
               "next_run": "2026-11-17 00:00 UTC"}
        found.append(new)
        if os.environ.get("FAKE_DUPLICATE"):
            found.append({**new, "id": secrets.token_hex(6)})
        save(found)
        print("created")
        return 0
    if argv[:2] == ["cron", "edit"]:
        for job in found:
            if job["id"] == argv[2]:
                job["schedule"] = flag(argv, "--schedule", job["schedule"])
                job["script"] = flag(argv, "--script", job["script"])
        save(found)
        print("edited")
        return 0
    if argv[:2] in (["cron", "pause"], ["cron", "resume"]):
        if not os.environ.get("FAKE_NOOP"):
            wanted = "paused" if argv[1] == "pause" else "active"
            for job in found:
                if job["id"] == argv[2]:
                    job["state"] = wanted
        save(found)
        print(argv[1] + "ed")
        return 0
    print("unsupported: " + " ".join(argv), file=sys.stderr)
    return 2


sys.exit(main(sys.argv[1:]))
'''


@pytest.fixture
def harness(tmp_path, monkeypatch):
    """A profile root, a fake scheduler binary and its store, all under tmp_path."""
    for name in ("HERMES_ROOT", "HERMES_HOME", "HERMES_BIN", "HERMES_PROFILE",
                 "FAKE_DUPLICATE", "FAKE_NOOP"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / "harness"
    home = root / "profiles" / "overnight"
    home.mkdir(parents=True)
    (home / "config.yaml").write_text("model: x\n", encoding="utf-8")
    binary = tmp_path / "hermes"
    binary.write_text(f"#!{sys.executable}\n" + FAKE_BODY, encoding="utf-8")
    binary.chmod(0o755)
    store = tmp_path / "jobs.json"
    log = tmp_path / "argv.log"
    monkeypatch.setenv("FAKE_JOBS", str(store))
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("FAKE_ROOT", str(root))
    return types.SimpleNamespace(tmp=tmp_path, root=root, home=home, binary=binary,
                                 store=store, log=log)


def jobs_of(harness):
    return json.loads(harness.store.read_text())["jobs"] if harness.store.is_file() else []


def seed(harness, **overrides):
    job = {"id": "abc123", "state": "active", "name": "autoresearch-overnight",
           "schedule": "every 60m", "script": "autoresearch-overnight-launch.py",
           "next_run": "2026-11-17 00:00 UTC"}
    job.update(overrides)
    harness.store.write_text(json.dumps({"jobs": [job]}, indent=1))
    return job


def argv_log(harness):
    return harness.log.read_text().splitlines() if harness.log.is_file() else []


def run_install(harness, *extra):
    return install.main([str(RECIPE), "--profile", "overnight", "--root", str(harness.root),
                         "--bin", str(harness.binary), *extra], binding=binding)


def run_control(harness, verb, *extra):
    return control.main([verb, str(RECIPE), "--profile", "overnight", "--root",
                         str(harness.root), "--bin", str(harness.binary), *extra],
                        binding=binding)


def snapshot(base):
    """Every file and directory under ``base`` with its digest — a tree a dry run may not move."""
    found = {}
    for path in sorted(Path(base).rglob("*")):
        rel = path.relative_to(base).as_posix()
        found[rel] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "dir"
    return found


def write_installed_config(harness, data):
    scripts = harness.home / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / CONFIG_NAME).write_text(json.dumps(data), encoding="utf-8")
