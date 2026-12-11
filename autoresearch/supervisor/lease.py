#!/usr/bin/env python3
"""The fleet lease: one holder per lane, tri-state liveness, a hard cap.

Two launchers on one host cannot see each other's session, a long tool call
looks idle, and a run that loses its parent looks dead while its child is still
writing. This module is the one file both read: a lane has one holder, the
holder is a **process group**, and the question "is it still there?" has three
answers — alive, gone, and *could not look* — because a lane freed beside an
unreadable probe is the fail-open direction.

The pure half (``new_entry``, ``acquire``, ``release``, ``state_of``) takes a
document, a lane and a clock and never mutates its argument, so a rule is
testable without a file. ``LeaseStore`` is the only writer: one ``flock``'d
read-modify-write per document, an atomic ``os.replace`` at mode 0600, and one
JSON line per event in the ledger beside it. A corrupt document raises
``LeaseError`` rather than reading as free — a lease that cannot be read must
never look like an empty one.

Four promises, and the tests that hold them (PRD 33, SC-swp-7):

* one holder per lane — a second claim is refused naming the holder;
* the claim is atomic — concurrent claims have exactly one winner (flock);
* liveness is tri-state — ``None`` never frees and never extends;
* the hard cap is absolute — a holder past ``max_seconds`` is swept: SIGTERM to
  the group, a bounded grace, then SIGKILL, then the lane is freed.

Deliberately not ported from ``vanilla-open-design-autoresearch:autoresearch/
supervisor/lease.py`` (the 1,448-line original this distils): the session
supervisor, the league token budgets, lane blocking, TTL heartbeats and the
``run`` wrapper that spawns a child inside the lease.

What the lane covers, plainly: it guards the ladder's claim -> fire critical
section, and a concurrent tick. It does **not** cover the fired session — the
session outlives the tick and is guarded by ``busy_session`` (the scheduler's
API) and the live round marker the engine writes. Holding the lane for a whole
session (the original's ``run`` wrapper) is deliberately not ported.

One malformed lane never wedges the others: ``status`` and ``release --force``
read non-strict, so a bad entry is reported as ``malformed`` and cleared only
when asked. ``acquire``/``take`` stay strict — a malformed entry is never read
as a free lane.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import signal
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

#: The lane the overnight ladder uses; a lane is a name, never a path.
DEFAULT_LANE = "overnight"
LANE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")

#: Every budget this module reads. A caller may pass a partial ``cfg``; a missing
#: key falls back here, so one overlay cannot silently invent a cap.
DEFAULTS = {
    #: Six hours, like the original: no heartbeat, nudge or extension passes it.
    "max_seconds": 6 * 3600.0,
    #: How long a SIGTERM'd group gets before the SIGKILL, and how long that is
    #: waited for. Both bounded: a sweep inside a cron tick may not hang.
    "grace_seconds": 5.0,
    "kill_grace_seconds": 2.0,
    "lock_timeout_seconds": 10.0,
}

#: The store's home: the runs directory, which ``.gitignore`` already keeps out
#: of the tree (`autoresearch/runs/*`, with only its ``.gitkeep`` tracked).
STORE_REL = ("autoresearch", "runs", "lease.json")
#: The one environment variable that points the store elsewhere (a profile).
ENV_FILE = "AUTORESEARCH_LEASE_FILE"

class LeaseError(RuntimeError):
    """A lease document that cannot be trusted — never read as a free lease."""


class LockBusy(LeaseError):
    """The lock deadline passed: a busy lock, not a document anyone can read."""


def _cfg(cfg, key):
    """One setting: the caller's overlay when it names it, else the default."""
    value = (cfg or {}).get(key)
    return DEFAULTS[key] if value is None else value


def _number(value):
    """``value`` when it is a real number, else None — a bool or a string is absent."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


# -- the pure half ------------------------------------------------------------


def default_path(repo=None):
    """Where the store lives: ``$AUTORESEARCH_LEASE_FILE``, else the runs dir."""
    explicit = os.environ.get(ENV_FILE)
    if explicit:
        return Path(explicit).expanduser()
    base = Path.cwd() if repo is None else Path(repo).expanduser()
    return base.joinpath(*STORE_REL)


def new_entry(holder, now, pid=None, pgid=None, max_seconds=None, note=None,
              session_id=None):
    """One fresh entry: who holds it, which group writes, when it began, its cap.

    ``pid`` and ``pgid`` default to this process and its group, which is what a
    launcher hands over: the lane is the tick's until the tick ends. A cap must
    be positive: zero would be an entry the store refuses to read back, so it is
    refused here rather than written and wedged.
    """
    if max_seconds is not None and (
            _number(max_seconds) is None or _number(max_seconds) <= 0):
        raise LeaseError(f"max_seconds must be a positive number of seconds "
                         f"(got {max_seconds!r})")
    return {
        "holder": holder,
        "pid": os.getpid() if pid is None else int(pid),
        "pgid": os.getpgid(0) if pgid is None else int(pgid),
        "started_at": now,
        "max_seconds": (DEFAULTS["max_seconds"] if max_seconds is None
                        else float(max_seconds)),
        "note": note,
        "session_id": session_id,
    }


def lanes_of(doc):
    """A copy of the document's lane map — the pure half never writes through."""
    return dict((doc or {}).get("lanes") or {})


def with_lanes(doc, lanes):
    """A copy of ``doc`` with its lane map replaced — any other key stays."""
    out = dict(doc or {})
    out["lanes"] = lanes
    return out


def describe(entry):
    """``holder h (pid N, pgid M)``: the identity every refusal names."""
    return (f"holder {entry.get('holder')} (pid {entry.get('pid')}, "
            f"pgid {entry.get('pgid')})")


def acquire(doc, lane, entry):
    """Store ``entry`` under ``lane``, or refuse and leave ``doc`` untouched."""
    if not isinstance(lane, str) or not LANE_NAME.match(lane):
        return False, doc, (f"{lane!r} is not a lane name — letters, digits, "
                            f"'.', '_' and '-' only")
    lanes = lanes_of(doc)
    held = lanes.get(lane)
    if held is not None:
        return False, doc, f"{lane} is held by {describe(held)}"
    lanes[lane] = entry
    return True, with_lanes(doc, lanes), "acquired"


def release(doc, lane, holder=None, pid=None, force=False):
    """Drop ``lane``'s entry — by its holder **and** pid, or with ``force``.

    A release without both halves of the identity is refused: a bare ``release``
    (no holder, no pid) used to clear whatever the lane held, which is the
    opposite of a claim. ``force`` is the one bypass, and it is the only path
    that may clear an entry whose holder cannot name itself. A second release is
    an idempotent success; a stranger's release, or the holder under another pid,
    changes nothing.
    """
    lanes = lanes_of(doc)
    entry = lanes.get(lane)
    if entry is None:
        return True, doc, "was free"
    if not force:
        if holder is None or pid is None:
            return False, doc, (f"{lane} is held by {describe(entry)}; a release "
                                f"needs its holder and pid, or --force")
        if holder != entry.get("holder"):
            return False, doc, (f"{lane} is held by {describe(entry)}; "
                                f"not holder {holder}")
        if pid != entry.get("pid"):
            return False, doc, (f"{lane} is held by {describe(entry)}; "
                                f"not pid {pid}")
    del lanes[lane]
    return True, with_lanes(doc, lanes), "released"


# -- liveness -----------------------------------------------------------------


def _only_zombies(pgid):
    """True when every member of ``pgid`` is a zombie; None when unreadable.

    ``killpg(pgid, 0)`` succeeds for a group whose only members are zombies, so
    a container with no init to reap an orphan would read a dead run as alive
    forever and the lane could never free. A group with no members found is
    None: the answer is the syscall's, not a scan that raced it.
    """
    try:
        names = os.listdir("/proc")
    except OSError:
        return None
    members = 0
    for name in names:
        if not name.isdigit():
            continue
        try:
            raw = Path(f"/proc/{name}/stat").read_text(encoding="utf-8")
        except OSError:
            continue
        end = raw.rfind(")")
        fields = raw[end + 1:].split() if end >= 0 else []
        if len(fields) < 3:
            continue
        try:
            state, group = fields[0], int(fields[2])
        except ValueError:
            continue
        if group != pgid:
            continue
        members += 1
        if state != "Z":
            return False
    return True if members else None


def probe(pgid):
    """True/False/None: is a process group still running code?

    ``killpg(pgid, 0)`` is the cheap answer — success means the group exists,
    ``ProcessLookupError`` means it does not, and a permission error means it
    exists but is not ours, which is not an answer this module may spend.
    """
    if isinstance(pgid, bool) or not isinstance(pgid, int) or pgid <= 0:
        return None
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return None
    zombies = _only_zombies(pgid)
    return False if zombies is True else True


def probe_pid(pid):
    """True/False/None for one pid — the fallback when a group has gone."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return None
    return True


def alive(entry):
    """True/False/None: the group first, then the recorded pid.

    The group is the unit of ownership: a child that survives its parent's death
    is still in it, so a dead pid alone is not a free lane. ``None`` from either
    probe is unknown, and unknown is never free.
    """
    group = probe(entry.get("pgid"))
    if group is not False:
        return group
    rest = probe_pid(entry.get("pid"))
    return None if rest is None else rest is True


def state_of(entry, now=None, alive=alive):
    """``(state, reason)`` for one entry: held, dead, expired, malformed, unknown.

    The cap comes first and is absolute. A cap that is not a positive number is
    ``malformed`` — never silently the default, which would extend a lease the
    writer meant to bound. Then a probe that could not answer: that direction is
    the whole point, ``unknown`` holds the lane *and* leaves the entry exactly as
    it was, so an unreadable host never extends a lease.
    """
    moment = time.time() if now is None else now
    who = describe(entry)
    cap = entry.get("max_seconds")
    if cap is not None and (_number(cap) is None or _number(cap) <= 0):
        return "malformed", f"{who} has an invalid max_seconds {cap!r}"
    cap = DEFAULTS["max_seconds"] if cap is None else float(cap)
    started = _number(entry.get("started_at"))
    age = 0.0 if started is None else max(0.0, moment - started)
    if age >= cap:
        return "expired", (f"{who} ran {age / 3600.0:.1f} h — the "
                           f"{cap / 3600.0:.1f} h cap")
    live = alive(entry)
    if live is None:
        return "unknown", f"cannot read {who} — refusing to free or extend it"
    if live is False:
        return "dead", f"{who} is gone"
    return "held", f"{who}, {age / 60.0:.0f} min"


# -- ending a group -----------------------------------------------------------


def _wait_gone(pgid, budget, sleep=time.sleep):
    """Wait, bounded, for ``pgid`` to stop answering; True when it did."""
    deadline = time.monotonic() + max(0.0, budget)
    while True:
        if probe(pgid) is False:
            return True
        left = deadline - time.monotonic()
        if left <= 0:
            return False
        sleep(min(0.05, left))


def end_group(pgid, grace_seconds=None, kill_grace_seconds=None, sleep=time.sleep):
    """Stop one process group, bounded: SIGTERM, the grace, then SIGKILL.

    Returns one line for the ledger. A group that is already gone is not an
    error, and this process's own group is never signalled — a lane entry that
    names the sweeping process must be freed, not used to signal the tick that
    is freeing it. ``pgid <= 1`` is refused too: 0 is "the caller's group" to
    ``killpg``, and 1 is init's group — neither is a run a lease may end.
    """
    if isinstance(pgid, bool) or not isinstance(pgid, int) or pgid <= 1:
        return f"no process group to end ({pgid!r})"
    if pgid == os.getpgrp():
        return f"refused: {pgid} is this process's own group"
    grace = _cfg({"grace_seconds": grace_seconds}, "grace_seconds")
    kill_grace = _cfg({"kill_grace_seconds": kill_grace_seconds},
                      "kill_grace_seconds")
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return f"group {pgid} was already gone"
    except OSError as exc:
        return f"cannot signal group {pgid}: {type(exc).__name__}"
    if _wait_gone(pgid, grace, sleep):
        return f"group {pgid} ended on SIGTERM"
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        return f"group {pgid} ended before the SIGKILL"
    except OSError as exc:
        return f"cannot SIGKILL group {pgid}: {type(exc).__name__}"
    _wait_gone(pgid, kill_grace, sleep)
    return f"group {pgid} ended on SIGKILL"


#: ``end_group`` lines that mean the group may still be running: a lane they
#: describe is kept, never freed beside a run that could not be stopped.
UNENDED = ("cannot signal group", "cannot SIGKILL group", "no process group")


def ended(line):
    """True when ``end_group``'s line means the group is no longer a run."""
    return line is not None and not str(line).startswith(UNENDED)


# -- the ledger ---------------------------------------------------------------


def record(event, lane, entry=None, reason=None, now=None):
    """One ledger line's worth: every key present, null where it does not apply."""
    at = time.time() if now is None else now
    return {
        "at": datetime.fromtimestamp(at, timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"),
        "epoch": at,
        "lane": lane,
        "event": event,
        "holder": (entry or {}).get("holder"),
        "pid": (entry or {}).get("pid"),
        "pgid": (entry or {}).get("pgid"),
        "reason": reason,
    }


# -- the store ----------------------------------------------------------------


def entry_problem(path, lane, entry):
    """Why an entry cannot be trusted, or None — one rule for every read."""
    if not isinstance(entry, dict):
        return f"{path}: lane {lane!r} is not an entry"
    if not isinstance(entry.get("holder"), str):
        return f"{path}: lane {lane!r} has no string holder"
    for key in ("pid", "pgid"):
        value = entry.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            return f"{path}: lane {lane!r} has invalid {key} {value!r}"
    if _number(entry.get("started_at")) is None:
        return f"{path}: lane {lane!r} has no numeric started_at"
    if entry.get("max_seconds") is not None and (
            _number(entry.get("max_seconds")) is None
            or entry["max_seconds"] <= 0):
        return f"{path}: lane {lane!r} has invalid max_seconds"
    return None


def _check_entry(path, lane, entry):
    """Refuse an entry this module cannot trust, naming the file and the lane."""
    problem = entry_problem(path, lane, entry)
    if problem is not None:
        raise LeaseError(problem)


def _lock(fd, path, timeout):
    """Take the exclusive lock, or fail after ``timeout`` seconds instead of hanging."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise LockBusy(f"lock busy: {path}") from None
            time.sleep(0.05)


class _Tx:
    """One locked transaction: the document read under the lock, its writer."""

    def __init__(self, store, doc):
        self._store = store
        self.doc = doc

    def save(self, doc):
        """Write ``doc`` atomically and make it this transaction's document."""
        self._store.write(doc)
        self.doc = doc

    def log(self, entry):
        """Append one ledger record (the caller builds it with ``record``)."""
        self._store.append(entry)


class LeaseStore:
    """The lease file and its ledger: every read-modify-write under one flock."""

    def __init__(self, path, lock_timeout_seconds=None):
        self.path = Path(path)
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self.ledger_path = self.path.with_name(f"{self.path.stem}-ledger.jsonl")
        self.lock_timeout_seconds = (
            DEFAULTS["lock_timeout_seconds"] if lock_timeout_seconds is None
            else lock_timeout_seconds
        )
        self.ledger_error = None

    @contextlib.contextmanager
    def locked(self, strict=True, timeout=None):
        """Hold the lock, hand over ``tx.doc``, release it whatever happens."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        os.fchmod(fd, 0o600)
        wait = self.lock_timeout_seconds if timeout is None else timeout
        with os.fdopen(fd, "r+", encoding="utf-8") as handle:
            _lock(handle.fileno(), self.lock_path, wait)
            try:
                yield _Tx(self, self.read(strict=strict))
            finally:
                with contextlib.suppress(OSError):
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def read(self, strict=True):
        """The document, or a free one when the file is absent or empty.

        Anything else that is not a lease raises ``LeaseError``: an unreadable
        lease is unknown, and unknown must never be spent as free.
        """
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"lanes": {}}
        if not text.strip():
            return {"lanes": {}}
        try:
            doc = json.loads(text)
        except ValueError as exc:
            raise LeaseError(f"{self.path}: not a lease document ({exc})") from exc
        if not isinstance(doc, dict) or not isinstance(doc.get("lanes", {}), dict):
            raise LeaseError(f"{self.path}: not a lease document (no 'lanes')")
        lanes = doc.get("lanes", {})
        if strict:
            for lane, entry in lanes.items():
                _check_entry(self.path, lane, entry)
        doc["lanes"] = lanes
        return doc

    def write(self, doc):
        """Replace the document atomically: a temp file beside it, mode 0600."""
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent),
                                   prefix=self.path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(doc, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
        self._sync_dir()

    def _sync_dir(self):
        """fsync the directory too, so the rename itself survives a crash."""
        try:
            fd = os.open(self.path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        except OSError:
            return
        try:
            os.fsync(fd)
        except OSError:
            pass
        finally:
            os.close(fd)

    def ledger_problem(self):
        """Why the ledger cannot be appended — read-only, so status can say so."""
        if self.ledger_error:
            return self.ledger_error
        if self.ledger_path.exists() and not self.ledger_path.is_file():
            return f"{self.ledger_path} is not a file"
        parent = self.ledger_path.parent
        if parent.is_dir() and not os.access(parent, os.W_OK):
            return f"{parent} is not writable"
        return None

    def append(self, event):
        """Append one JSON line to the ledger, created at mode 0600.

        The lease file is the authority and the ledger is advisory: a ledger
        that cannot be written is remembered on the store, never raised in place
        of the mutation it explains.
        """
        line = json.dumps(event, sort_keys=True) + "\n"
        try:
            fd = os.open(self.ledger_path,
                         os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
        except OSError as exc:
            self.ledger_error = str(exc)
            return
        try:
            with os.fdopen(fd, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError as exc:
            self.ledger_error = str(exc)


# -- the verbs the ladder and the CLI share -----------------------------------


def _row(lane, entry, state, reason, now):
    """One status row — the same keys whether the lane is free, held or malformed."""
    known = entry if isinstance(entry, dict) else {}
    started = _number(known.get("started_at"))
    return {"lane": lane, "state": state, "reason": reason,
            "holder": known.get("holder"), "pid": known.get("pid"),
            "pgid": known.get("pgid"),
            "age_seconds": None if started is None else max(0.0, now - started)}


def inspect(store, lane=DEFAULT_LANE, now=None):
    """One lane's view without the lock and without a write — a dry run's probe.

    Reading a document that is replaced atomically is safe for a report that acts
    on nothing, and a malformed entry is *reported* rather than raised: one bad
    lane must not hide the others. The live path uses ``take``, which locks and
    stays strict.
    """
    moment = time.time() if now is None else now
    entry = store.read(strict=False).get("lanes", {}).get(lane)
    if entry is None:
        return _row(lane, None, "free", f"lane {lane} is free", moment)
    problem = entry_problem(store.path, lane, entry)
    if problem is not None:
        return _row(lane, entry, "malformed", problem, moment)
    state, reason = state_of(entry, now=moment)
    return _row(lane, entry, state, reason, moment)


def status(store, lane=None, now=None):
    """Every lane (or one) as a view: state, holder, pid, pgid, age, reason."""
    moment = time.time() if now is None else now
    lanes = ([lane] if lane is not None
             else sorted(store.read(strict=False).get("lanes", {})))
    return [inspect(store, name, now=moment) for name in (lanes or [DEFAULT_LANE])]


def _sweep_locked(tx, path, lane, now, alive, ender, grace, kill_grace):
    """End and free one lane under the caller's lock; one event, or None.

    The claim's own sweep, so the sweep and the claim are one transaction. A
    group this pass cannot stop keeps the lane, and the claim that follows is
    refused — never granted beside a run that may still be writing.
    """
    entry = tx.doc["lanes"].get(lane)
    if entry is None or entry_problem(path, lane, entry) is not None:
        return None
    state, reason = state_of(entry, now=now, alive=alive)
    if state not in ("dead", "expired"):
        return None
    stop = alive(entry) is not False
    line = "already gone"
    if stop:
        line = ender(entry.get("pgid"), grace_seconds=grace,
                     kill_grace_seconds=kill_grace)
    if stop and not ended(line):
        event = record("refuse", lane, entry, f"kept: {state} — {reason} — {line}",
                       now=now)
        tx.log(event)
        return event
    freed = release(tx.doc, lane, force=True)[1]
    tx.save(freed)
    event = record("sweep", lane, entry, f"{state}: {reason} — {line}", now=now)
    tx.log(event)
    return event


def sweep(store, lane=None, now=None, grace_seconds=None, kill_grace_seconds=None,
          alive=alive, ender=end_group):
    """Free every lane whose holder is gone or past its cap, ending its group.

    Three steps, not one lock: collect under the lock; signal **outside** it —
    SIGTERM and its grace are slow, and a concurrent tick must not hit
    ``LockBusy`` because a sweep is waiting on a dying group; then re-lock and
    free only the entries still exactly as they were read and whose group this
    pass stopped. A lane whose group could not be signalled is kept, with the
    reason in the ledger. ``lane`` limits the pass to one name.
    """
    moment = time.time() if now is None else now
    with store.locked(strict=False) as tx:
        found = []
        for name in sorted(tx.doc["lanes"]):
            if lane is not None and name != lane:
                continue
            entry = tx.doc["lanes"][name]
            if entry_problem(store.path, name, entry) is not None:
                continue
            state, reason = state_of(entry, now=moment, alive=alive)
            if state not in ("dead", "expired"):
                continue
            found.append((name, dict(entry), state, reason))
    events = []
    for name, entry, state, reason in found:
        stop = alive(entry) is not False
        line = "already gone"
        if stop:
            line = ender(entry.get("pgid"), grace_seconds=grace_seconds,
                         kill_grace_seconds=kill_grace_seconds)
        if stop and not ended(line):
            event = record("refuse", name, entry,
                           f"kept: {state} — {reason} — {line}", now=moment)
            with store.locked(strict=False) as tx:
                tx.log(event)
            events.append(event)
            continue
        with store.locked(strict=False) as tx:
            if tx.doc["lanes"].get(name) != entry:
                continue  # changed while we were signalling: not ours to free
            freed = release(tx.doc, name, force=True)[1]
            tx.save(freed)
            event = record("sweep", name, entry, f"{state}: {reason} — {line}",
                           now=moment)
            tx.log(event)
            events.append(event)
    return events


def take(store, lane, holder, pid=None, pgid=None, note=None, max_seconds=None,
         session_id=None, now=None, alive=alive, ender=end_group,
         grace_seconds=None, kill_grace_seconds=None):
    """Claim a lane, sweeping a dead or expired holder it replaces — one lock.

    The sweep and the claim share the transaction, so two processes cannot both
    sweep one stale entry and then both claim the lane it freed.
    """
    moment = time.time() if now is None else now
    entry = new_entry(holder, moment, pid=pid, pgid=pgid, max_seconds=max_seconds,
                      note=note, session_id=session_id)
    with store.locked() as tx:
        _sweep_locked(tx, store.path, lane, moment, alive, ender, grace_seconds,
                      kill_grace_seconds)
        ok, doc, reason = acquire(tx.doc, lane, entry)
        if ok:
            tx.save(doc)
            tx.log(record("acquire", lane, entry, reason, now=moment))
        else:
            tx.log(record("refuse", lane, tx.doc["lanes"].get(lane), reason,
                          now=moment))
        return ok, reason


def give_back(store, lane, holder, pid=None, now=None):
    """Release this holder's lane; a stranger's claim is refused, not cleared."""
    ok, reason = False, "no store"
    with store.locked() as tx:
        entry = tx.doc["lanes"].get(lane)
        ok, doc, reason = release(tx.doc, lane, holder=holder, pid=pid)
        if ok:
            tx.save(doc)
        tx.log(record("release" if ok else "refuse", lane, entry, reason, now=now))
    return ok, reason


def force_release(store, lane, now=None):
    """Clear a lane whatever it holds — the one bypass, and the ledger says so.

    Reads non-strict, because the case this exists for is an entry ``read``
    refuses (a malformed one): the file is answerable, one lane is not, and
    that lane must be clearable instead of wedging every verb.
    """
    with store.locked(strict=False) as tx:
        entry = tx.doc["lanes"].get(lane)
        ok, doc, reason = release(tx.doc, lane, force=True)
        if ok:
            tx.save(doc)
        tx.log(record("release" if ok else "refuse", lane, entry,
                      "forced" if entry is not None else reason, now=now))
    return ok, reason


def format_status(rows):
    """The human view: one line per lane, naming holder, pid, pgid, age, state."""
    return "".join(f"lane {row['lane']}: {row['state']} — {row['reason']}\n"
                   for row in rows)


# -- the CLI ------------------------------------------------------------------


class _Parser(argparse.ArgumentParser):
    """The CLI's parser: a usage error is the CLI's own line, not argparse's."""

    def error(self, message):
        raise LeaseError(message)


def _common(parser):
    """Every verb takes the store path and the JSON switch; both are declared."""
    parser.add_argument("--lease-file", default=None,
                        help=f"the lease JSON (default: ${ENV_FILE}, else "
                             f"{'/'.join(STORE_REL)})")
    parser.add_argument("--json", action="store_true", dest="json_output",
                        help="emit one JSON object instead of text")
    return parser


def build_parser():
    """``lease.py <status|acquire|release|sweep> [flags]`` — one verb each."""
    parser = _Parser(prog="lease.py",
                     description="The fleet lease: one holder per lane, a hard cap.")
    sub = parser.add_subparsers(dest="verb", required=True)

    state = _common(sub.add_parser("status", help="every lane and its state"))
    state.add_argument("--lane", help="only this lane")
    state.set_defaults(handler=_cmd_status)

    get = _common(sub.add_parser("acquire", help="claim a free lane, or be refused"))
    get.add_argument("--lane", default=DEFAULT_LANE, help="the lane to claim")
    get.add_argument("--holder", required=True, help="who claims it")
    get.add_argument("--pid", type=int, help="the holder's pid (default: this one)")
    get.add_argument("--pgid", type=int, help="the writer's process group")
    get.add_argument("--note", help="one line about the run")
    get.add_argument("--session-id", help="the session the holder fired")
    get.add_argument("--max-seconds", type=float,
                     help="the hard cap in seconds (default: six hours)")
    get.set_defaults(handler=_cmd_acquire)

    drop = _common(sub.add_parser("release", help="drop a lane this holder holds"))
    drop.add_argument("--lane", default=DEFAULT_LANE, help="the lane to release")
    drop.add_argument("--holder", help="the holder's name (required unless --force)")
    drop.add_argument("--pid", type=int, help="the holder's pid (required unless --force)")
    drop.add_argument("--force", action="store_true",
                      help="clear the lane whatever holder it names (logged)")
    drop.set_defaults(handler=_cmd_release)

    end = _common(sub.add_parser("sweep", help="free dead and expired lanes"))
    end.add_argument("--lane", help="only this lane")
    end.add_argument("--grace", type=float, help="seconds between SIGTERM and SIGKILL")
    end.add_argument("--kill-grace", type=float, help="seconds to wait after SIGKILL")
    end.set_defaults(handler=_cmd_sweep)
    return parser


def _emit(payload, as_json, text):
    """One JSON object, or one line of text: the verb's only output."""
    if as_json:
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    else:
        sys.stdout.write(text)


def _store(args):
    path = args.lease_file or str(default_path())
    return LeaseStore(path)


def _cmd_status(args):
    """Print every lane; text names the holder, the ids and the age."""
    store = _store(args)
    rows = status(store, lane=args.lane)
    problem = store.ledger_problem()
    text = format_status(rows)
    if problem:
        text += f"ledger: unusable — {problem}\n"
    _emit({"lease_file": str(store.path), "lanes": rows, "ledger_error": problem},
          args.json_output, text)
    return 0


def _cmd_acquire(args):
    """Claim a lane and print the claim, or the refusal and exit 1."""
    store = _store(args)
    ok, reason = take(store, args.lane, args.holder, pid=args.pid, pgid=args.pgid,
                      note=args.note, session_id=args.session_id,
                      max_seconds=args.max_seconds)
    row = inspect(store, args.lane)
    _emit({"ok": ok, "lane": args.lane, "holder": args.holder,
           "pid": row["pid"], "pgid": row["pgid"], "reason": reason,
           "ledger_error": store.ledger_problem()},
          args.json_output,
          f"lane {args.lane}: {'acquired by ' + args.holder if ok else reason}\n")
    return 0 if ok else 1


def _cmd_release(args):
    """Release a lane; a bare release is refused, and so is a stranger's."""
    store = _store(args)
    if args.force:
        ok, reason = force_release(store, args.lane)
    else:
        ok, reason = give_back(store, args.lane, args.holder, pid=args.pid)
    _emit({"ok": ok, "lane": args.lane, "released": ok, "reason": reason,
           "ledger_error": store.ledger_problem()},
          args.json_output,
          f"lane {args.lane}: {reason}\n")
    return 0 if ok else 1


def _cmd_sweep(args):
    """Free every dead or expired lane, printing one line per event."""
    store = _store(args)
    events = sweep(store, lane=args.lane, grace_seconds=args.grace,
                   kill_grace_seconds=args.kill_grace)
    rows = status(store, lane=args.lane)
    _emit({"lease_file": str(store.path), "events": events, "lanes": rows,
           "ledger_error": store.ledger_problem()},
          args.json_output,
          "".join(f"{event['lane']}: {event['reason']}\n" for event in events)
          or "no lane to sweep\n")
    return 0


def main(argv=None):
    """Dispatch one verb; 0 ok, 1 refused, 2 unusable — the exit code is a contract."""
    try:
        args = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    except LeaseError as exc:
        print(f"lease: {exc}", file=sys.stderr)
        return 2
    try:
        return args.handler(args)
    except LockBusy as exc:
        print(f"lease: {exc}", file=sys.stderr)
        return 2
    except LeaseError as exc:
        print(f"lease: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"lease: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
