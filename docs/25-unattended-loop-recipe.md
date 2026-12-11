# 25 — Unattended Loop Recipe

> **What this records.** PRD 21's overnight recipe as it stands after PRD 33:
> one generic installer, the fire-time launcher, the guard ladder and the
> lane lease that now gates the fire — verified without a live scheduler.
> **Provenance:** intent [PRD 21](prd/21-unattended-loop-recipe.md) and
> [PRD 33](prd/33-issue-sweep.md) SC-swp-5..8; the lease is distilled from
> `vanilla-open-design-autoresearch:autoresearch/supervisor/lease.py` @
> `e8ce7bc` (its docs/48 verdict `works`).

## What

A tracked recipe (`autoresearch/supervisor/overnight/`) that one idempotent
installer copies into a scheduler profile, and whose launcher renders a prompt
from this repo's state at fire time and fires one session only when every
guard and the lane lease allow it.

## Why

- PRD 21 shipped the recipe with no stage-6 record: no run had shown the
  installer, the launcher and the guards working together.
- The two-state live-run marker freed a lane on a dead pid and could not see a
  child that outlived its parent; the real-world instance replaced that layer
  with a lease after two crons played the same league (#76).
- The installed launcher rendered the packaged prompt instead of the one
  beside it, and had no way to name an external target checkout (#73) or to
  veto a fire with a domain check (#70).

## How

The tick runs one ladder; any step that refuses logs a skip and exits 0:

| # | Step | Refuses when |
|---|---|---|
| 1 | config | a key outside `DEFAULTS`, malformed JSON, a string `pre_fire_cmd` (exit 2) |
| 2 | window | outside the configured overnight window |
| 3 | api error | the last session ended on an API error |
| 4 | busy session | a session in the profile is active within `idle_minutes` |
| 5 | live-run marker | the engine's `round.marker` names a live run |
| 6 | process scan | an engine run is visible in the process table |
| 7 | lane lease | the lane is held by a live process group, or its holder cannot be judged (`None` never frees) |
| 8 | `pre_fire_cmd` | the operator's argv check exits non-zero or times out |
| 9 | fire | — the prompt renders from `<prefix>-prompt.tmpl.txt` beside the installed script |

The lease (`autoresearch/supervisor/lease.py`, stdlib) records holder, pid and
process group under an exclusive `flock` with an atomic, fsynced replace at
mode 0600. Liveness is tri-state; a holder past its hard cap (six hours by
default) has its group ended with a bounded TERM then KILL, and a group that
cannot be signalled keeps the lane. Release needs the holder and its pid
unless `--force`. The tick calls `setsid` at entry, so the group it records is
its own. The lease guards the ladder-to-fire critical section and a
concurrent tick; the fired session itself is guarded by the busy-session and
live-run-marker steps.

## Verification

```bash
bash tests/run.sh
python3 -m pytest tests/unit/test_supervisor_lease.py \
  tests/integration/test_supervisor_lease_cli.py \
  tests/unit/test_supervisor_launch.py \
  tests/unit/test_supervisor_recipe.py \
  tests/unit/test_supervisor_recipe_launch.py \
  tests/integration/test_supervisor_install.py -q
```

A recipe walk on 2026-12-11 into a temporary profile root, with the fake
scheduler from `tests/unit/_supervisor_support.py`:

| Step | Command | Result |
|---|---|---|
| dry-run install | `install.py autoresearch/supervisor/overnight --profile overnight --root <tmp> --bin <fake> --dry-run` | `would write …launch.config.json`, `would run … cron create … --schedule every 60m`, `[dry-run, nothing written]` |
| install | same, without `--dry-run` | `created`, `job 08ba06325be2 … [installed, verified]`; four files under `profiles/overnight/scripts/` (launcher, its config, prompt template, charter) |
| re-install | same again | `edited`, same job id, one job in the store |
| installed launcher | `<prefix>-launch.py --dry-run` | exit 0, a 76-line prompt rendered from the installed template |
| live holder | `lease.py acquire --holder manual-run --pid <sleep> --pgid <sleep>` | `acquired`, exit 0 |
| second claim | `lease.py acquire --holder second-tick` | exit 1, `held by holder manual-run (pid …, pgid …)` |
| launcher sees it | `<prefix>-launch.py --dry-run` | `lease …: held — holder manual-run …` |
| stranger release | `lease.py release --holder manual-run` | exit 1, `a release needs its holder and pid, or --force` |
| holder dies | `kill -TERM -<pgid>`, then `lease.py status` | `dead — holder manual-run … is gone`; the next acquire succeeds |

The lease suite and its CLI integration test pass three times in a row
(38 tests, about 8 s each); the claim race runs eight processes over five
rounds behind a barrier with exactly one winner each round.

## What Works

- The installer is idempotent: a second install edits the same job.
- The installed prompt template wins over the packaged one; `target_repo`
  points every `--repo` at the measured checkout, and an unset config renders
  the same prompt as before (pinned by digest).
- A held lane blocks the ladder and the CLI alike; a dead group frees it; an
  unsignalable expired group does not; a sweep signals outside the lock, so a
  concurrent claim does not stall.
- A typo in a config key, malformed JSON or a string `pre_fire_cmd` stops the
  tick with exit 2 instead of silently disabling a check.

## What Fails

- **No live scheduler has fired this recipe here.** Every run above uses the
  fake scheduler; the downstream instance is the production evidence.
- **The lease covers the tick, not the session.** It is released when the
  fire returns; a long session is guarded by the busy-session and live-run
  marker steps, which see a stalled tool call as idle after `idle_minutes`.
- **One lease file per host and PID namespace.** `flock` is advisory and
  unsafe on NFS, and `/proc` pids are namespace-local.
- **The ledger grows** about two lines per tick and is never rotated.

## Resolution

- Live fire: record the first real overnight run in this file when an adopter
  installs the recipe on a real scheduler.
- Session coverage: the downstream `run` wrapper, which holds the lane for
  the whole session, is deliberately not ported (PRD 33 *Out of Scope*);
  raise `idle_minutes` toward `max_wall_minutes` where sessions stall.
- Host scope: keep the lease file on local disk, one per host.
- Ledger: truncate `lease-ledger.jsonl` by hand when no lane is held.

## Verdict

Works without a live scheduler: the recipe installs idempotently, renders
from the installed template, and fires only through a fail-closed ladder whose
lane lease holds the downstream invariants; the first real fire is still to be
recorded.
