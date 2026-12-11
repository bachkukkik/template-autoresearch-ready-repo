# supervisor — the unattended loop as a tracked, installable recipe

A schedule that starts research is **code**. This directory holds the loop's job
definition, the exact files the scheduler runs and the knobs they read, so the layer
that wakes the engine is diffed, reviewed and tested like everything else — instead of
living only inside a harness profile, where it has no history and no second machine.

```
autoresearch/supervisor/
├── install.py            one generic installer, one idempotent install
├── control.py            status | pause | resume over the same job lookup
├── schema.py             recipe.json's fields and validator
├── guards.py             the guard ladder, as pure functions
├── lease.py              one holder per lane: tri-state liveness + a hard cap
├── hermes_binding.py     the one scheduler binding this repo ships
└── overnight/            this repo's recipe: the engine, one bounded run a night
    ├── recipe.json       name, schedule, installed script, files map
    ├── config.example.json   every operator knob, no secrets
    ├── install.sh        8 lines: exec ../install.py "$(dirname "$0")" "$@"
    ├── launch.py         render from repo state, run the guard ladder, fire one session
    ├── prompt.tmpl.txt   the brief the fired session reads
    └── charter.md        ADOPTER-SUPPLIED: the one paragraph a recipe cannot write
```

The installed copy under `<profile>/scripts/` is **build output**. Edit the recipe
here, reinstall, never the other way round: `shutil.copy2` keeps the pair byte-equal
and a test proves it with `cmp`.

## Install

```bash
# 1. plan — prints every copy, config write and command; writes nothing
bash autoresearch/supervisor/overnight/install.sh --profile default --root /srv/agent-harness --dry-run

# 2. install (create or edit — never a second job)
bash autoresearch/supervisor/overnight/install.sh --profile default --root /srv/agent-harness \
  --set repo="$(pwd)"

# 3. read the job back, then render the prompt it would send
python3 autoresearch/supervisor/control.py status autoresearch/supervisor/overnight --profile default --root /srv/agent-harness
python3 <profile>/scripts/autoresearch-overnight-launch.py --dry-run

# 4. resume only when you mean to — installing never unpauses a paused job
python3 autoresearch/supervisor/control.py resume autoresearch/supervisor/overnight --profile default --root /srv/agent-harness
```

Flags: `--profile` (default `default`), `--root` / `--scheduler-root`, `--bin`, `--binding`
(default `hermes`), `--set KEY=VALUE` (repeatable, JSON-coerced), `--dry-run`.

**The root never comes from `$HOME`.** Resolution is `--root` → the binding's root env
(`HERMES_ROOT`) → its scope-home env (`HERMES_HOME`, whose root is its parent's parent
when the parent is `profiles`) → the current directory; the source is printed, and a
directory without the scheduler's profile marker is refused (exit 2) before anything is
copied or called. Inside a scheduler-spawned process `$HOME` is a per-profile home: a
plausible empty tree there reads as "no jobs", and that is exactly how a duplicate job
is minted.

## Config

`install.py` writes `<script stem>.config.json` beside the installed script, merged
`config.example.json` ← the installed config ← `--set`. The stem rule lets several
recipes share one `scripts/` directory. `config_renames` in `recipe.json` folds a
retired key into its replacement **before** the merge, so an operator's value moves —
the new key always wins and the old name never lingers.

The run reads its values in the same shape: `DEFAULTS` ←
`<launch stem>.config.json` ← `config.json`, plus one environment value — the
WebUI URL, under the env name the binding declares in `URL_ENV` (the name lives
only in the binding module; set it there or set `webui_url` in the config).
`webui_url` defaults to empty, no recipe holds a credential, and a key outside
`DEFAULTS` is a load-time error naming every unknown key (exit 2), so a typo
cannot silently disable a check.

`config.json` is trusted input: `pre_fire_cmd` runs as the session's uid, so
anyone who can write the config can execute code as that user. Its permissions
are part of the deployment; a config on a shared writable path is a hole, not a
knob.

## The guard ladder

Every guard answers one question — may this tick start a session? — and every guard
fails **closed**: skip a tick rather than write twice.

1. `--dry-run` returns before the first guard.
2. Outside `[start, end)` in the configured zone → exit 0, no output, no log line.
3. An unreadable session API → `api-error … not firing blind`, exit 0.
4. A session still working (streaming, or touched inside `idle_minutes`) → skip. Every
   session is read, not only the last one fired: a worker between tool calls reports
   `agent_running=false`.
5. A run still in play → skip, proved twice: the engine's `round.marker`
   (`guards.marker_state`) and the `pgrep` scan (`guards.live_process`). A
   manual `autoresearch run` writes the marker and takes no lane, so the lease
   alone cannot see it; this guard runs **before** the claim.
6. A **held lane** → skip: the tick claims the lane (`lease.py`, next section)
   after the marker guards and before the pre-fire check, and releases it on
   exit, so two launchers cannot fire into one ledger. A lane whose holder is
   gone or past its hard cap is swept and then claimed; a lane whose liveness
   cannot be read is *held* — never freed, never extended — and a lease file
   that cannot be read is a skip, not a free lane.

   The lease did not replace the marker; it answers a different question. The
   marker says "an engine run is writing" (whoever started it), the lease says
   "another launcher is mid-claim" atomically. A marker whose pid was gone freed
   the lane without asking whether a child of that pid still wrote — that is the
   defect #76 closed, and the marker stays beside the lease for the run no
   launcher owns.

## The lane lease

`lease.py` is the one file two launchers on one host read. It is the template's
distillation of `vanilla-open-design-autoresearch:autoresearch/supervisor/lease.py`
@ `e8ce7bc` (1,448 lines; its `docs/48-fleet-lease.md` verdict is `works`): the
lane lock, the tri-state probe, the hard cap and process-group ownership, and
nothing else. It is ~890 lines here, about 570 of them code; the rest is
docstrings and the CLI's own help.

A lane is a name (`overnight` by default), and a lane has one holder. The holder
is a **process group**, not a pid: a child that outlives its parent keeps the
lane, because a pid that is gone proves nothing.

| Invariant | AC | Where |
|---|---|---|
| one holder per lane; a second claim is refused naming the holder | AC-SWP-040 | `tests/unit/test_supervisor_lease.py` |
| the claim is atomic — concurrent claims have one winner (`flock`) | AC-SWP-041 | same |
| liveness is tri-state; `None` never frees and never extends | AC-SWP-042 | same |
| a dead holder frees the lane, with the reason in the ledger | AC-SWP-043 | same |
| a holder past `max_seconds` (6 h) is swept: SIGTERM, grace, SIGKILL | AC-SWP-044 | same |
| ownership is the process group | AC-SWP-045 | same |
| only the holder (holder + pid) releases; a bare release is refused | AC-SWP-046 | same |
| `status` names lane, holder, pid, pgid, age, state; `--json` | AC-SWP-047 | same |
| a malformed entry is reported as `malformed`, never read as free | AC-SWP-047 | same |
| no secret in the file; the home is the gitignored runs directory | AC-SWP-048 | same |
| the ladder holds the lane while it fires and frees it on exit | AC-SWP-049 | same |
| the CLI round trip and two real process-group cases | AC-SWP-201..203 | `tests/integration/test_supervisor_lease_cli.py` |

```bash
# every verb is a catalog command, with the flags its own --help prints
autoresearch supervisor lease-status                    # lane, holder, ids, age, state
autoresearch supervisor lease-status --json             # one object, for a script
autoresearch supervisor lease-acquire --holder manual --note "by hand"
autoresearch supervisor lease-release --holder manual --pid 12345  # needs both
autoresearch supervisor lease-release --force           # clear a stuck lane (logged)
autoresearch supervisor lease-sweep                     # free dead and expired lanes
autoresearch supervisor lease-sweep --lane overnight    # just one lane
```

The store is `autoresearch/runs/lease.json` (gitignored, mode 0600, replaced
atomically and followed by a directory `fsync`) with one JSON line per decision
in `lease-ledger.jsonl` beside it (mode 0600): acquire, refuse, sweep, release.
`AUTORESEARCH_LEASE_FILE` moves both, and the launcher's `lease_file` config key
moves the ladder's. The file holds a holder name, two integers and two clocks —
never a token, and nothing in it is a credential.

The ledger grows by about two lines a tick and is rotated **by hand**:
truncating it is safe while no lane is held (it is advisory; the lease file is
the authority). One lease file serves one host and one PID namespace: `flock`
is advisory (never across NFS), and the pids in the file mean nothing in
another namespace.

**What the lane covers, plainly**: the claim → fire critical section and a
concurrent tick — *not* the fired session. The session outlives the tick; it is
guarded by `busy_session` (the scheduler's API, which no lease can read) and by
the live round marker. Holding the lane for a whole session is the downstream
`run` wrapper and is deliberately not ported.

**Deliberately not ported** (each a later issue downstream, or never a template
need): the session supervisor (`session_lease.py`, 933 lines) and its
`take`/`bind`/`abandon` verbs; the league token budgets and `budget_tokens`;
lane blocking (`blocks`); TTL heartbeats and the extend-on-progress loop; and the
`run` wrapper that spawns a child *inside* the lease.

Recovery when a lane reads `held` and no run is live: `lease-status` names the
pid and the group, `ps -p <pid> -o pid,args` proves it is not a run, and
`lease-sweep` frees a group that is gone. `lease-release --force` clears a lane
whose entry is `malformed` (the state `lease-status` prints); a file that is not
JSON at all is deleted by hand.

## What is adopter-supplied

The recipe is a template in exactly these places, each marked in the file
itself:

- `overnight/charter.md` — the intent paragraph. The launcher substitutes a labelled
  `[ADOPTER-SUPPLIED …]` placeholder when the file is absent, so a fresh install says
  so in the prompt instead of pretending it has a charter.
- `config.example.json` — `repo`, `target_repo`, `target_profile`,
  `lease_file`, `timezone`, the window and the budget. `repo` defaults to `.`, which is
  the profile home; the launcher's helper load needs
  `autoresearch/supervisor/guards.py` and `<binding>_binding.py` in the
  configured repo and skips with a reason when either file is missing — so a
  misconfigured install logs a skip rather than starting an unguarded session
  at nothing. It checks those two files exist; it does not prove the repo is
  a checkout of this harness.
- `target_repo` and `target_profile` — the measured tree, when the session
  opens in a different checkout. `target_repo` empty (the default) keeps
  every `--repo` in the prompt relative to `repo`; set, it replaces them and
  the prompt names it as the tree to measure. `target_profile` is a profile
  name, never a path.
- `pre_fire_cmd` and `pre_fire_timeout` — an optional check the tick runs
  after the guard ladder passes and before the fire: an argv list, never a
  shell string, run with `cwd=<repo>` (the harness checkout, not the
  configured `target_repo`), with `pre_fire_timeout` seconds (default 60). A
  non-zero exit, a timeout or an OSError logs `skip, pre_fire_cmd: …` and
  fires nothing; empty (the default) is no check. `--dry-run` prints the
  argv it would run and runs nothing.
- `webui_url` — a URL, never a credential.

Nothing else is a hole: the prompt's state lines, the engine commands and the charter
section are all rendered at fire time from the repo and the config.

## The scheduler binding

`install.py` and `control.py` name no scheduler beyond `--binding`; the launcher names
`autoresearch/supervisor/`'s guard helpers and asks its binding for the one URL env name
it reads (`URL_ENV`) — it carries that name nowhere itself. Everything else
scheduler-shaped lives in `hermes_binding.py`: the `cron list --all` parser, the
`create|edit|pause|resume` argv, where a profile home sits, which file proves a
directory is a profile, and the loopback call that starts a session. Its module
docstring is the **interface**: fifteen names — `NAME`, `ROOT_ENV`, `BIN_ENV`,
`PROFILE_ENV`, `URL_ENV`, `root_from_home`, `profile_home`, `is_profile`, `cli_env`,
`list_jobs`, `job_argv`, `state_argv`, `sessions`, `fire`, `read_hint` — plus a
sixteenth requirement the launcher enforces by filename: the module must be
`<NAME>_binding.py`. A second scheduler is that module plus one `BINDINGS` entry in
`install.py`; no caller changes.

This repository ships exactly one binding. `[ASSUMPTION]` an adopter's ticker parses
the interval token `every 60m`; a cron expression needs `croniter`, which some tickers
lack — the job then stores `next_run_at: null` and errors after the first fire. The
window lives in `launch.py` for that reason, where it is a tested pure function.

## Add a recipe

1. `mkdir autoresearch/supervisor/<recipe>/`, copy `overnight/recipe.json` and change
   `name`, `schedule`, `script`, `files`, `note`.
2. Add `config.example.json`, `install.sh` (the same 8 lines) and the files `files` names.
3. `bash autoresearch/supervisor/<recipe>/install.sh --dry-run` — the schema refuses a
   missing key, a missing file, a `script` that is not in `files`, or a non-bare
   installed filename.
4. Install, `status`, and only then `resume`.
