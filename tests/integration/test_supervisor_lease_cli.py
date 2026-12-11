"""PRD 33 — the lease CLI as an operator and a scheduler actually run it.

IDs: AC-SWP-201..203 (#76). The unit tier drives the module in-process; this
tier runs ``lease.py`` as a child, which is a different claim: the argv the
registry declares, the exit codes, the JSON a script parses, and the kill
semantics against a **real** process group.

Hermetic: one tmp store per case, real ``sleep`` children started with
``start_new_session=True`` so each leads its own group, every wait bounded, and
each child reaped in the test — nothing outlives the case.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEASE = ROOT / "autoresearch" / "supervisor" / "lease.py"
LANE = "overnight"


def run(path, *args, timeout=60):
    """One bounded ``lease.py`` child; its argv is the registry's shape."""
    return subprocess.run([sys.executable, str(LEASE), *args,
                           "--lease-file", str(path)],
                          capture_output=True, text=True, timeout=timeout)


def payload(done):
    """The one JSON object a verb prints, with the exit code kept beside it."""
    assert done.stdout.strip(), (done.returncode, done.stderr)
    return json.loads(done.stdout)


def lane_state(path):
    """The one lane's row, as ``status --json`` reports it."""
    done = run(path, "status", "--lane", LANE, "--json")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["lanes"][0]


def group_sleeper(argv=None, ready=0.0):
    """A child that leads its own process group; its pgid is its pid."""
    return subprocess.Popen(argv or ["sleep", "120"], start_new_session=True)


def wait_state(path, wanted, budget=10.0):
    """Poll ``status`` until the lane reaches ``wanted``; bounded, never a spin."""
    deadline = time.monotonic() + budget
    seen = None
    while time.monotonic() < deadline:
        seen = lane_state(path)["state"]
        if seen == wanted:
            return seen
        time.sleep(0.05)
    raise AssertionError(f"lane stayed {seen!r}, wanted {wanted!r}")


# ─── AC-SWP-201: the operator round trip ────────────────────────────────────


def test_acquire_status_release_is_one_round_trip(tmp_path):
    """AC-SWP-201: acquire -> status -> release, and a second acquire is refused."""
    path = tmp_path / "lease.json"

    taken = run(path, "acquire", "--lane", LANE, "--holder", "operator", "--json")
    assert taken.returncode == 0, taken.stderr
    claim = payload(taken)
    assert claim["ok"] is True and claim["holder"] == "operator"
    assert claim["pid"] > 0 and claim["pgid"] > 0

    row = lane_state(path)
    assert (row["state"], row["holder"]) == ("held", "operator")
    assert row["age_seconds"] >= 0

    refused = run(path, "acquire", "--lane", LANE, "--holder", "second", "--json")
    assert refused.returncode == 1
    reason = payload(refused)
    assert reason["ok"] is False and "operator" in reason["reason"]

    released = run(path, "release", "--lane", LANE, "--holder", "operator",
                   "--pid", str(claim["pid"]), "--json")
    assert released.returncode == 0, released.stderr
    assert payload(released)["released"] is True
    assert lane_state(path)["state"] == "free"

    # A stranger cannot release what a holder holds, and a free lane is a no-op.
    keeper = payload(run(path, "acquire", "--lane", LANE, "--holder", "keeper", "--json"))
    stranger = run(path, "release", "--lane", LANE, "--holder", "stranger",
                   "--pid", str(keeper["pid"]), "--json")
    assert stranger.returncode == 1 and "keeper" in payload(stranger)["reason"]
    assert lane_state(path)["holder"] == "keeper"
    assert run(path, "release", "--lane", LANE, "--holder", "keeper",
               "--pid", str(keeper["pid"])).returncode == 0
    assert run(path, "release", "--lane", LANE, "--holder", "keeper").returncode == 0


def test_a_bare_release_is_refused_and_changes_nothing(tmp_path):
    """AC-SWP-046: release needs the holder and its pid; only --force bypasses."""
    path = tmp_path / "lease.json"
    taken = payload(run(path, "acquire", "--lane", LANE, "--holder", "owner", "--json"))
    for flags in ([], ["--holder", "owner"]):
        refused = run(path, "release", "--lane", LANE, *flags, "--json")
        assert refused.returncode == 1, refused.stdout
        assert payload(refused)["released"] is False
        assert lane_state(path)["holder"] == "owner"
    forced = run(path, "release", "--lane", LANE, "--force", "--json")
    assert forced.returncode == 0, forced.stderr
    assert lane_state(path)["state"] == "free"
    assert taken["pid"] > 0


def test_a_malformed_lane_is_reported_and_cleared_only_by_force(tmp_path):
    """AC-SWP-047: status names a malformed entry; acquire refuses; force clears it."""
    path = tmp_path / "lease.json"
    path.write_text(json.dumps({"lanes": {LANE: {"holder": 123}}}), encoding="utf-8")
    assert lane_state(path)["state"] == "malformed"

    refused = run(path, "acquire", "--lane", LANE, "--holder", "second", "--json")
    assert refused.returncode != 0
    assert lane_state(path)["state"] == "malformed"

    forced = run(path, "release", "--lane", LANE, "--force", "--json")
    assert forced.returncode == 0, forced.stderr
    assert lane_state(path)["state"] == "free"


def test_the_ledger_records_every_decision(tmp_path):
    """AC-SWP-201: the ledger is the audit trail — acquire, refuse, release."""
    path = tmp_path / "lease.json"
    one = payload(run(path, "acquire", "--lane", LANE, "--holder", "one", "--json"))
    run(path, "acquire", "--lane", LANE, "--holder", "two")
    refused = run(path, "release", "--lane", LANE, "--holder", "one", "--json")
    assert refused.returncode == 1
    run(path, "release", "--lane", LANE, "--holder", "one",
        "--pid", str(one["pid"]))
    lines = [json.loads(line) for line in
             (tmp_path / "lease-ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [entry["event"] for entry in lines] == ["acquire", "refuse", "refuse", "release"]
    assert lines[1]["reason"] and "one" in lines[1]["reason"]
    assert (lines[-1]["holder"], lines[-1]["pid"]) == ("one", one["pid"])


# ─── AC-SWP-202: the group outlives the parent ──────────────────────────────


def test_a_group_that_outlives_its_parent_keeps_the_lane_until_swept(tmp_path):
    """AC-SWP-202: the parent dies, the child's group holds; killing it frees."""
    path = tmp_path / "lease.json"
    wrapper = group_sleeper([sys.executable, "-c",
                             "import subprocess, sys; subprocess.Popen("
                             "['sleep', '120']); sys.exit(0)"])
    try:
        wrapper.wait(timeout=30)
        taken = run(path, "acquire", "--lane", LANE, "--holder", "wrapper",
                    "--pid", str(wrapper.pid), "--pgid", str(wrapper.pid), "--json")
        assert taken.returncode == 0, taken.stderr
        wait_state(path, "held")

        # The parent is gone, its child is not: the lane is still held.
        assert lane_state(path)["state"] == "held"
        os.killpg(wrapper.pid, signal.SIGKILL)
        wait_state(path, "dead")

        swept = run(path, "sweep", "--lane", LANE, "--json")
        assert swept.returncode == 0, swept.stderr
        events = payload(swept)["events"]
        assert events and "gone" in events[0]["reason"]
        assert lane_state(path)["state"] == "free"
    finally:
        try:
            os.killpg(wrapper.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


# ─── AC-SWP-203: the hard cap ends a real group ─────────────────────────────


def test_the_hard_cap_ends_a_real_sleeping_group(tmp_path):
    """AC-SWP-203: max_seconds=1, then sweep SIGTERMs the group and frees the lane."""
    path = tmp_path / "lease.json"
    child = group_sleeper()
    try:
        taken = run(path, "acquire", "--lane", LANE, "--holder", "capped",
                    "--pid", str(child.pid), "--pgid", str(child.pid),
                    "--max-seconds", "1", "--json")
        assert taken.returncode == 0, taken.stderr
        time.sleep(1.2)
        assert lane_state(path)["state"] == "expired"

        swept = run(path, "sweep", "--grace", "1", "--kill-grace", "1", "--json")
        assert swept.returncode == 0, swept.stderr
        events = payload(swept)["events"]
        assert events and "cap" in events[0]["reason"]
        assert "ended on SIG" in events[0]["reason"]
        assert lane_state(path)["state"] == "free"
        assert child.wait(timeout=10) is not None
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
