"""PRD 33 — the fleet lease: one holder per lane, tri-state liveness, a cap.

IDs: AC-SWP-040..049 (#76). The lease is the template's distillation of
`vanilla-open-design-autoresearch:autoresearch/supervisor/lease.py` — the lane
lock, the tri-state probe, the hard cap and process-group ownership, without
the session supervisor or the league token budgets.

Hermetic where it can be: a tmp store, a fake `killpg` for the ordering case,
and exactly one real child for the group case (reaped, bounded). The ladder
cases stub the binding the way `test_supervisor_launch` does, so a case asserts
what fired and what was skipped — never a scheduler.
"""

from __future__ import annotations

import contextlib
import io
import json
import multiprocessing
import os
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from importlib import util as importlib_util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SUPERVISOR = ROOT / "autoresearch" / "supervisor"
RECIPE = SUPERVISOR / "overnight"
LEASE_FILE = SUPERVISOR / "lease.py"
CONFIG_NAME = "autoresearch-overnight-launch.config.json"
SCRIPT_NAME = "autoresearch-overnight-launch.py"
LANE = "overnight"


def _load(name, path):
    """Load a module by path under a name of its own — no package, no sys.path."""
    spec = importlib_util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, path
    module = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lease = _load("unit_lease", LEASE_FILE)
launch = _load("unit_lease_launch", RECIPE / "launch.py")
guards = _load("unit_lease_guards", SUPERVISOR / "guards.py")


@pytest.fixture()
def store(tmp_path):
    """A store in a tmp directory: no lane, no ledger, no lock."""
    return lease.LeaseStore(tmp_path / "lease.json")


def held(tmp_path, pgid, pid=None, started=None, max_seconds=3600.0, holder="other"):
    """A document holding the one lane for a group, written where a store reads it."""
    entry = lease.new_entry(holder, time.time() if started is None else started,
                            pid=pgid - 1 if pid is None else pid, pgid=pgid,
                            max_seconds=max_seconds)
    path = tmp_path / "lease.json"
    path.write_text(json.dumps({"lanes": {LANE: entry}}), encoding="utf-8")
    return path


# ─── AC-SWP-040: one holder per lane ────────────────────────────────────────


def test_acquire_grants_a_free_lane_and_refuses_a_held_one(store):
    """AC-SWP-040: the first acquire wins; the second is refused naming the holder."""
    ok, reason = lease.take(store, LANE, "first", pid=os.getpid(),
                            pgid=os.getpgid(0))
    assert ok and reason == "acquired"
    assert lease.status(store)[0]["holder"] == "first"

    ok, reason = lease.take(store, LANE, "second", pid=os.getpid(),
                            pgid=os.getpgid(0))
    assert not ok
    assert "first" in reason and "held" in reason.lower()
    assert lease.status(store)[0]["holder"] == "first"


def test_a_lane_name_that_is_not_a_name_is_refused(store):
    """AC-SWP-040: the lane is a name, so a path or a blank is refused, not stored."""
    for bad in ("", "../x", "a/b", "lane "):
        ok, _, reason = lease.acquire({"lanes": {}}, bad,
                                      lease.new_entry("h", time.time(), pid=1, pgid=1))
        assert not ok and "lane" in reason.lower()


# ─── AC-SWP-041: the claim is atomic ────────────────────────────────────────

#: Eight racers, five rounds: a barrier so every claim hits the lock together.
RACERS, ROUNDS = 8, 5


def _race(path, holder, barrier, results):
    """One racer: load the lease, wait for the barrier, claim, report the outcome."""
    module = _load("race_lease", LEASE_FILE)
    try:
        barrier.wait(timeout=30)
        ok, _ = module.take(module.LeaseStore(path), LANE, holder,
                            pid=os.getpid(), pgid=os.getpgid(0))
        results.put("won" if ok else "lost")
    except (module.LeaseError, OSError) as exc:
        results.put(f"error: {exc}")


def test_concurrent_claims_have_exactly_one_winner(tmp_path):
    """AC-SWP-041: eight processes race one lane for five rounds; one wins each."""
    try:
        context = multiprocessing.get_context("fork")
    except ValueError:  # pragma: no cover — no fork on this host
        pytest.skip("no fork: the barrier race needs real processes")
    started = time.monotonic()
    for round_number in range(ROUNDS):
        path = tmp_path / f"lease-{round_number}.json"
        barrier, results = context.Barrier(RACERS), context.Queue()
        racers = [context.Process(target=_race,
                                  args=(str(path), f"h{i}", barrier, results))
                  for i in range(RACERS)]
        for racer in racers:
            racer.start()
        outcomes = [results.get(timeout=60) for _ in racers]
        for racer in racers:
            racer.join(timeout=60)
            assert racer.exitcode == 0, racer.exitcode
        assert outcomes.count("won") == 1, outcomes
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert list(doc["lanes"]) == [LANE]
    assert time.monotonic() - started < 10.0


# ─── AC-SWP-042: tri-state liveness ─────────────────────────────────────────


def test_liveness_is_tri_state_and_an_unreadable_probe_holds(tmp_path):
    """AC-SWP-042: None never frees the lane and never extends it."""
    path = held(tmp_path, pgid=424242, pid=424241)
    doc = json.loads(path.read_text(encoding="utf-8"))
    before = json.dumps(doc["lanes"][LANE], sort_keys=True)

    entry = doc["lanes"][LANE]
    assert lease.state_of(entry, alive=lambda e: None)[0] == "unknown"
    assert lease.state_of(entry, alive=lambda e: True)[0] == "held"
    assert lease.state_of(entry, alive=lambda e: False)[0] == "dead"

    events = lease.sweep(lease.LeaseStore(path), alive=lambda e: None)
    assert events == []
    assert json.dumps(lease.LeaseStore(path).read()["lanes"][LANE],
                      sort_keys=True) == before


def test_the_probe_reads_the_group_and_answers_bool_or_none(monkeypatch):
    """AC-SWP-042: killpg -> True, ProcessLookupError -> False, EPERM -> None."""
    assert lease.probe(0) is None and lease.probe("x") is None
    assert lease.probe(os.getpgid(0)) is True
    assert lease.probe(2 ** 22 + 7) is False

    def denied(pgid, sig):
        raise PermissionError("not ours")

    monkeypatch.setattr(lease.os, "killpg", denied)
    assert lease.probe(os.getpgid(0)) is None


# ─── AC-SWP-043: a dead holder frees the lane ───────────────────────────────


def test_a_dead_holder_frees_the_lane_and_records_the_reason(tmp_path):
    """AC-SWP-043: a probe that answers False frees the lane; the ledger says why."""
    path = held(tmp_path, pgid=424242, pid=424241, holder="crashed")
    store = lease.LeaseStore(path)
    assert lease.status(store)[0]["state"] == "dead"

    events = lease.sweep(store)
    assert [e["event"] for e in events] == ["sweep"]
    assert "crashed" in events[0]["reason"] and "gone" in events[0]["reason"]
    assert store.read()["lanes"] == {}
    assert "crashed" in store.ledger_path.read_text(encoding="utf-8")


def test_a_free_lane_is_free_and_a_stale_entry_does_not_block_a_new_claim(tmp_path):
    """AC-SWP-043: the claim sweeps the dead entry it replaces, in one lock."""
    path = held(tmp_path, pgid=424242, pid=424241, holder="crashed")
    store = lease.LeaseStore(path)
    assert lease.take(store, LANE, "fresh", pid=os.getpid(),
                      pgid=os.getpgid(0))[0] is True
    assert lease.status(store)[0]["holder"] == "fresh"
    assert "sweep" in store.ledger_path.read_text(encoding="utf-8")


# ─── AC-SWP-044: the hard cap ───────────────────────────────────────────────


def signalled(monkeypatch, alive_after):
    """A fake group: record every signal, report alive until ``alive_after``."""
    calls = []
    state = {"alive": True}

    def killpg(pgid, sig):
        calls.append((pgid, sig))
        if sig == 0 and not state["alive"]:
            raise ProcessLookupError(pgid)
        if sig == alive_after:
            state["alive"] = False

    monkeypatch.setattr(lease.os, "killpg", killpg)
    return calls


def test_a_holder_past_the_cap_is_expired_and_swept(store, monkeypatch):
    """AC-SWP-044: the cap is reported; the sweep sends SIGTERM, then SIGKILL."""
    calls = signalled(monkeypatch, signal.SIGKILL)
    ok, _ = lease.take(store, LANE, "long-runner", pid=424241, pgid=424242,
                       max_seconds=1.0, now=time.time() - 10)
    assert ok
    assert lease.status(store)[0]["state"] == "expired"

    events = lease.sweep(store, grace_seconds=0.05, kill_grace_seconds=0.05)
    assert "cap" in events[0]["reason"]
    assert [(sig, pgid) for pgid, sig in calls if sig] == [
        (signal.SIGTERM, 424242), (signal.SIGKILL, 424242)]
    assert store.read()["lanes"] == {}


def test_the_cap_wait_is_bounded_when_the_group_ignores_sigterm(store, monkeypatch):
    """AC-SWP-044: a group that never dies costs the grace, then SIGKILL, no more."""
    calls = signalled(monkeypatch, None)
    lease.take(store, LANE, "stuck", pid=424241, pgid=424242, max_seconds=1.0,
               now=time.time() - 10)
    started = time.monotonic()
    lease.sweep(store, grace_seconds=0.1, kill_grace_seconds=0.1)
    assert time.monotonic() - started < 5
    assert [sig for _, sig in calls if sig] == [signal.SIGTERM, signal.SIGKILL]


def test_the_sweep_never_signals_its_own_process_group(store):
    """AC-SWP-044: this process's own group is refused, not signalled."""
    lease.take(store, LANE, "self", pid=os.getpid(), pgid=os.getpgid(0),
               max_seconds=1.0, now=time.time() - 10)
    events = lease.sweep(store, grace_seconds=0.05, kill_grace_seconds=0.05)
    assert "own" in events[0]["reason"]
    assert store.read()["lanes"] == {}


# ─── AC-SWP-045: ownership is the process group ─────────────────────────────


def test_a_child_that_outlives_its_parent_keeps_the_lane(tmp_path):
    """AC-SWP-045: the parent dies, the group lives, the lane stays held."""
    wrapper = subprocess.Popen(
        [sys.executable, "-c",
         "import subprocess, sys; subprocess.Popen(['sleep', '30']); sys.exit(0)"],
        start_new_session=True)
    try:
        wrapper.wait(timeout=30)
        entry = lease.new_entry("wrapper", time.time(), pid=wrapper.pid,
                                pgid=wrapper.pid, max_seconds=3600.0)
        deadline = time.monotonic() + 5
        while lease.alive(entry) is not True and time.monotonic() < deadline:
            time.sleep(0.05)
        assert lease.alive(entry) is True
        assert lease.probe_pid(wrapper.pid) is False
        assert "gone" not in lease.state_of(entry)[1]
    finally:
        try:
            os.killpg(wrapper.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


# ─── AC-SWP-046: only the holder releases ───────────────────────────────────


def test_only_the_holder_may_release_a_lane(store):
    """AC-SWP-046: a stranger's release is refused; the holder's own succeeds."""
    ok, _ = lease.take(store, LANE, "mine", pid=os.getpid(), pgid=os.getpgid(0))
    assert ok

    ok, reason = lease.give_back(store, LANE, "stranger", pid=os.getpid())
    assert not ok and "mine" in reason
    ok, reason = lease.give_back(store, LANE, "mine", pid=os.getpid() + 1)
    assert not ok and "pid" in reason
    assert lease.status(store)[0]["holder"] == "mine"

    ok, reason = lease.give_back(store, LANE, "mine", pid=os.getpid())
    assert ok
    assert lease.status(store)[0]["state"] == "free"
    # A second release is an idempotent no-op, not a refusal.
    assert lease.give_back(store, LANE, "mine", pid=os.getpid())[0] is True


# ─── AC-SWP-047: the operator surface ───────────────────────────────────────


def test_status_names_lane_holder_pid_pgid_age_and_state(store, capsys):
    """AC-SWP-047: the text names holder, pid, pgid, age and state."""
    lease.take(store, LANE, "watcher", pid=os.getpid(), pgid=os.getpgid(0))
    row = lease.status(store)[0]
    assert (row["lane"], row["state"], row["holder"]) == (LANE, "held", "watcher")
    assert row["pid"] == os.getpid() and row["pgid"] == os.getpgid(0)
    assert row["age_seconds"] >= 0

    text = lease.format_status([row])
    for token in (LANE, "held", "watcher", f"pid {row['pid']}",
                  f"pgid {row['pgid']}", "0 min"):
        assert token in text, token


def test_the_cli_prints_one_line_or_json(tmp_path):
    """AC-SWP-047: ``status`` is text by default and JSON with ``--json``."""
    path = tmp_path / "lease.json"
    base = [sys.executable, str(LEASE_FILE), "status", "--lease-file", str(path)]
    text = subprocess.run(base, capture_output=True, text=True, timeout=60)
    assert text.returncode == 0 and f"lane {LANE}: free" in text.stdout

    payload = subprocess.run([*base, "--json"], capture_output=True, text=True,
                             timeout=60)
    assert payload.returncode == 0
    doc = json.loads(payload.stdout)
    assert doc["lanes"][0]["state"] == "free"


# ─── AC-SWP-048: no secret, and a gitignored home ───────────────────────────


def test_the_store_holds_no_secret_and_lives_under_the_ignored_runs_dir(store):
    """AC-SWP-048: the entry carries no credential; the default home is ignored."""
    lease.take(store, LANE, "h", pid=os.getpid(), pgid=os.getpgid(0))
    doc = json.loads(store.path.read_text(encoding="utf-8"))
    entry = doc["lanes"][LANE]
    assert set(entry) <= {"holder", "pid", "pgid", "started_at", "max_seconds",
                          "note", "session_id"}
    text = store.path.read_text(encoding="utf-8").lower()
    assert not any(word in text for word in ("token", "secret", "password",
                                             "api_key"))

    default = lease.default_path(ROOT)
    assert default == ROOT / "autoresearch" / "runs" / "lease.json"
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "autoresearch/runs/*" in ignored
    assert "!autoresearch/runs/.gitkeep" in ignored


# ─── AC-SWP-049: the ladder uses the lease ──────────────────────────────────


class StubBinding:
    """The binding half the ladder calls: sessions, fire, and the ids it fired."""

    NAME = "stub"

    def __init__(self, sessions=None):
        self._sessions = [] if sessions is None else sessions
        self.fired = []
        self.lane_at_fire = None

    def sessions(self, url, profile):
        return self._sessions

    def fire(self, url, profile, repo, prompt):
        self.fired.append(prompt)
        row = lease.status(lease.LeaseStore(lease.default_path(repo)))[0]
        self.lane_at_fire = (row["state"], row["holder"])
        return "sid-1"


def installed(root, **overrides):
    """A scripts directory with the config beside the script; nothing else."""
    cfg = {"repo": str(root / "repo"), "engine": str(root / "no-engine"),
           "state_dir": ".autoresearch", "webui_url": "http://127.0.0.1:9",
           "profile": "default", "overnight_start_hour": 0,
           "overnight_end_hour": 7, "timezone": "UTC"}
    cfg.update(overrides)
    (root / "repo").mkdir(parents=True, exist_ok=True)
    base = root / "scripts"
    base.mkdir(parents=True, exist_ok=True)
    (base / CONFIG_NAME).write_text(json.dumps(cfg), encoding="utf-8")
    (base / "prompt.tmpl.txt").write_text("tick ${repo}\n", encoding="utf-8")
    return base / SCRIPT_NAME, Path(cfg["repo"])


def wire(monkeypatch, stub):
    """Bind the stub and a ladder that reaches the lease on any host.

    The process scan reads the real process table, so an engine run on the
    host would refuse the fire before the lease is ever consulted.
    """
    monkeypatch.setattr(launch, "helpers", lambda repo, name="hermes": (guards, stub))
    monkeypatch.setattr(guards, "in_window", lambda **kwargs: True)
    monkeypatch.setattr(guards, "live_process", lambda: None)


def log_text(script):
    path = script.parent / "autoresearch-overnight.log"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def test_the_ladder_holds_the_lane_while_it_fires_and_frees_it_on_exit(
        tmp_path, monkeypatch):
    """AC-SWP-049: a free lane is acquired, held through the fire, released on exit."""
    script, repo = installed(tmp_path)
    stub = StubBinding()
    wire(monkeypatch, stub)

    assert launch.main(["--force"], script=script) == 0
    assert len(stub.fired) == 1
    assert stub.lane_at_fire == ("held", "autoresearch-overnight-launch:default")
    assert lease.status(lease.LeaseStore(lease.default_path(repo)))[0]["state"] == "free"


def test_the_ladder_refuses_a_lane_a_live_holder_holds(tmp_path, monkeypatch):
    """AC-SWP-049: a held lane is a logged skip naming the holder, never a fire."""
    script, repo = installed(tmp_path)
    path = lease.default_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = lease.new_entry("other-launcher", time.time(), pid=os.getpid(),
                            pgid=os.getpgid(0))
    path.write_text(json.dumps({"lanes": {LANE: entry}}), encoding="utf-8")

    stub = StubBinding()
    wire(monkeypatch, stub)
    assert launch.main(["--force"], script=script) == 0
    assert stub.fired == []
    log = log_text(script)
    assert "a run is in play" in log and "other-launcher" in log


def test_the_ladder_does_not_fire_through_an_unreadable_lane(tmp_path, monkeypatch):
    """AC-SWP-049: a lease that cannot be read is a skip, never read as free."""
    script, repo = installed(tmp_path)
    path = lease.default_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not a lease\n", encoding="utf-8")

    stub = StubBinding()
    wire(monkeypatch, stub)
    assert launch.main(["--force"], script=script) == 0
    assert stub.fired == []
    assert "lease" in log_text(script) and "no fire" in log_text(script)


def test_a_repo_without_the_lease_module_skips_instead_of_firing(
        tmp_path, monkeypatch):
    """AC-SWP-049: no lease beside the guards is a skip — an unleased fire is the bug."""
    script, _ = installed(tmp_path)
    bare = tmp_path / "bare"
    bare.mkdir()
    shutil.copy(SUPERVISOR / "guards.py", bare / "guards.py")
    stub = StubBinding()
    bare_guards = _load("bare_guards", bare / "guards.py")
    monkeypatch.setattr(bare_guards, "live_process", lambda: None)
    monkeypatch.setattr(launch, "helpers", lambda *a, **k: (bare_guards, stub))
    monkeypatch.setattr(guards, "in_window", lambda **kwargs: True)
    assert launch.main(["--force"], script=script) == 0
    assert stub.fired == []
    assert "lease" in log_text(script) and "no lease, no fire" in log_text(script)


def test_the_ladder_dry_run_reports_the_lane_and_acquires_nothing(
        tmp_path, monkeypatch, capsys):
    """AC-SWP-049: ``--dry-run`` prints the lease state and writes no store."""
    script, repo = installed(tmp_path)
    (repo / "autoresearch").mkdir(parents=True, exist_ok=True)
    os.symlink(SUPERVISOR, repo / "autoresearch" / "supervisor")
    monkeypatch.setattr(launch, "helpers",
                        lambda *a, **k: pytest.fail("a dry run loads no guard"))
    assert launch.main(["--dry-run"], script=script) == 0
    out = capsys.readouterr().out
    assert "lease" in out and "free" in out
    assert not lease.default_path(repo).exists()


# ─── the review findings: an identity, a filter, a non-strict read ──────────


def test_release_needs_the_holder_and_the_pid(tmp_path):
    """AC-SWP-046: a bare release and a holder without its pid are refused."""
    path = held(tmp_path, pgid=424242, pid=424241, holder="owner")
    store = lease.LeaseStore(path)
    doc = store.read()
    for kwargs in ({}, {"holder": "owner"}, {"pid": 424241}):
        ok, _, reason = lease.release(doc, LANE, **kwargs)
        assert not ok and "holder" in reason and "pid" in reason, kwargs
    assert store.read()["lanes"][LANE]["holder"] == "owner"
    ok, cleared, reason = lease.release(doc, LANE, force=True)
    assert ok and cleared["lanes"] == {}


def test_an_expired_group_that_cannot_be_signalled_keeps_the_lane(tmp_path):
    """AC-SWP-042/044: an ender that could not signal never frees the lane."""
    path = held(tmp_path, pgid=os.getpgid(0), pid=os.getpid(), started=time.time() - 60,
                max_seconds=1.0, holder="stuck")
    store = lease.LeaseStore(path)
    for line in ("cannot signal group 424242: PermissionError", None):
        events = lease.sweep(store, ender=lambda *a, **k: line)
        assert [event["event"] for event in events] == ["refuse"]
        assert "kept" in events[0]["reason"]
        assert store.read()["lanes"][LANE]["holder"] == "stuck"
    assert "kept" in store.ledger_path.read_text(encoding="utf-8")


def test_end_group_refuses_pid_one_and_the_own_group(monkeypatch):
    """AC-SWP-044: pgid 0, -1, 1 and this process's own group are never signalled."""
    calls = []
    monkeypatch.setattr(lease.os, "killpg", lambda pgid, sig: calls.append((pgid, sig)))
    for pgid in (0, -1, 1):
        assert "no process group" in lease.end_group(pgid)
    assert "own" in lease.end_group(os.getpgrp())
    assert calls == []


def test_a_zero_cap_is_refused_by_both_halves(store):
    """AC-SWP-044: a cap of zero is invalid to write and invalid to read."""
    with pytest.raises(lease.LeaseError):
        lease.new_entry("h", time.time(), pid=1, pgid=1, max_seconds=0)
    with pytest.raises(lease.LeaseError):
        lease.take(store, LANE, "h", pid=os.getpid(), pgid=os.getpgid(0), max_seconds=0)
    entry = {"holder": "h", "pid": 424241, "pgid": 424242,
             "started_at": time.time(), "max_seconds": 0}
    assert lease.state_of(entry, alive=lambda e: True)[0] == "malformed"
    store.path.write_text(json.dumps({"lanes": {LANE: entry}}), encoding="utf-8")
    with pytest.raises(lease.LeaseError):
        store.read()


def test_a_release_ledger_line_names_the_holder_it_released(store):
    """AC-SWP-046: the ledger records the entry before the lane is dropped."""
    lease.take(store, LANE, "mine", pid=os.getpid(), pgid=os.getpgid(0))
    assert lease.give_back(store, LANE, "mine", pid=os.getpid())[0]
    last = json.loads(store.ledger_path.read_text(encoding="utf-8").splitlines()[-1])
    assert (last["event"], last["holder"], last["pid"]) == ("release", "mine", os.getpid())


def test_the_store_lock_and_ledger_are_private(store):
    """AC-SWP-048: 0600 on the document, its lock and its ledger."""
    lease.take(store, LANE, "h", pid=os.getpid(), pgid=os.getpgid(0))
    for path in (store.path, store.lock_path, store.ledger_path):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600, path


def test_status_names_a_malformed_lane_instead_of_raising(store):
    """AC-SWP-047: one malformed entry is reported, and the other lanes still read."""
    store.path.write_text(json.dumps({"lanes": {LANE: {"holder": 123}}}),
                          encoding="utf-8")
    row = lease.status(store)[0]
    assert row["state"] == "malformed" and "holder" in row["reason"]
    assert lease.inspect(store, LANE)["state"] == "malformed"


def test_a_malformed_lane_is_never_read_as_free(store):
    """AC-SWP-040/049: acquire stays strict on a malformed entry until --force clears it."""
    store.path.write_text(json.dumps({"lanes": {LANE: {"holder": 123}}}),
                          encoding="utf-8")
    with pytest.raises(lease.LeaseError):
        lease.take(store, LANE, "second", pid=os.getpid(), pgid=os.getpgid(0))
    ok, reason = lease.force_release(store, LANE)
    assert ok and store.read()["lanes"] == {}
    assert "forced" in store.ledger_path.read_text(encoding="utf-8")


def test_the_sweep_honours_the_lane_filter(store):
    """AC-SWP-043: ``sweep --lane a`` frees a and leaves b alone."""
    for name in ("a", "b"):
        lease.take(store, name, f"gone-{name}", pid=424241, pgid=424242)
    assert [e["lane"] for e in lease.sweep(store, lane="a")] == ["a"]
    assert sorted(store.read()["lanes"]) == ["b"]


def test_a_slow_sweep_does_not_wedge_a_concurrent_take(tmp_path):
    """AC-SWP-041/044: the sweep signals outside the lock, so a take is never LockBusy."""
    path = tmp_path / "lease.json"
    expired = lease.new_entry("old", time.time() - 7200, pid=os.getpid(),
                              pgid=os.getpgid(0), max_seconds=1.0)
    path.write_text(json.dumps({"lanes": {"expired": expired}}), encoding="utf-8")
    store = lease.LeaseStore(path, lock_timeout_seconds=0.1)
    entered, release_ender = threading.Event(), threading.Event()

    def slow(pgid, **kwargs):
        entered.set()
        assert release_ender.wait(timeout=10)
        return "group 424242 ended on SIGTERM"

    events = []
    worker = threading.Thread(target=lambda: events.extend(lease.sweep(store, ender=slow)))
    worker.start()
    try:
        assert entered.wait(timeout=10), "the sweep never reached the ender"
        ok, reason = lease.take(store, "other", "fresh", pid=os.getpid(),
                                pgid=os.getpgid(0))
    finally:
        release_ender.set()
        worker.join(timeout=10)
    assert ok, reason
    assert [event["lane"] for event in events] == ["expired"]
    assert sorted(store.read()["lanes"]) == ["other"]


def test_status_surfaces_a_ledger_that_cannot_be_written(store):
    """AC-SWP-047: an unwritable ledger is a named problem, not a silent loss."""
    store.ledger_path.mkdir()
    argv = ["status", "--lease-file", str(store.path), "--json"]
    payload = json.loads(_run_cli(argv))
    assert "ledger" in payload["ledger_error"] and payload["ledger_error"]


def _run_cli(argv):
    """The CLI in-process, its stdout captured — one verb, one payload."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert lease.main(argv) == 0, out.getvalue()
    return out.getvalue()


# ─── the tick's own group: a dead tick must free its lane ───────────────────

STUB_BINDING = '''"""A binding that fires into a file and waits: only the group matters here."""
import json
import os
import time

NAME = "stub"
URL_ENV = "AUTORESEARCH_STUB_URL"


def sessions(url, profile):
    return []


def fire(url, profile, repo, prompt):
    with open(os.environ["AUTORESEARCH_STUB_OUT"], "w", encoding="utf-8") as handle:
        json.dump({"pid": os.getpid(), "pgid": os.getpgid(0)}, handle)
    time.sleep(60)
    return "sid-1"
'''


def test_the_tick_leads_its_own_group_so_a_dead_tick_frees_its_lane(tmp_path):
    """AC-SWP-045: a killed launcher reads gone, not held for the whole cap."""
    repo = tmp_path / "repo"
    supervisor = repo / "autoresearch" / "supervisor"
    supervisor.mkdir(parents=True)
    for name in ("guards.py", "lease.py"):
        shutil.copy(SUPERVISOR / name, supervisor / name)
    (supervisor / "stub_binding.py").write_text(STUB_BINDING, encoding="utf-8")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    script = scripts / SCRIPT_NAME
    shutil.copy(RECIPE / "launch.py", script)
    (scripts / "prompt.tmpl.txt").write_text("tick ${repo}\n", encoding="utf-8")
    store_path = tmp_path / "lease.json"
    config = {"repo": str(repo), "engine": str(tmp_path / "no-engine"),
              "binding": "stub", "webui_url": "http://127.0.0.1:9",
              "profile": "default", "state_dir": ".autoresearch",
              "lease_file": str(store_path), "overnight_start_hour": 0,
              "overnight_end_hour": 7, "timezone": "UTC"}
    (scripts / CONFIG_NAME).write_text(json.dumps(config), encoding="utf-8")
    seen, empty_bin = tmp_path / "seen.json", tmp_path / "bin"
    empty_bin.mkdir()  # no pgrep: the ladder's process scan degrades to None
    child = subprocess.Popen(
        [sys.executable, str(script), "--force"],
        env={**os.environ, "AUTORESEARCH_STUB_OUT": str(seen),
             "PATH": str(empty_bin)})
    try:
        deadline = time.monotonic() + 30
        while not seen.is_file() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert seen.is_file(), "the stub binding never fired"
        identity = json.loads(seen.read_text(encoding="utf-8"))
        assert identity["pgid"] == identity["pid"] == child.pid
        store = lease.LeaseStore(store_path)
        assert lease.status(store)[0]["state"] == "held"
        child.kill()
        child.wait(timeout=10)
        state, deadline = None, time.monotonic() + 10
        while time.monotonic() < deadline:
            state = lease.status(store)[0]["state"]
            if state == "dead":
                break
            time.sleep(0.05)
        assert state == "dead"
        assert "gone" in lease.status(store)[0]["reason"]
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)

