# PRD 32 — Launchpad Realignment: Proven Core, Challengeable Referee

> Intent: make this template a **launchpad** — a repo of any domain borrows it
> on top of its own code and runs autoresearch that is *proven*, not merely
> scaffolded. Re-ground the template against the real upstream
> (`karpathy/autoresearch`) and harvest, in generic form, what the mature
> downstream instance (`vanilla-open-design-autoresearch`, 48 seasons, 107
> rounds) proved: the replay-validated ledger, the chained round record, and a
> referee whose ruling a team can **challenge**.
> **Domain:** `lpd` — the launchpad realignment.
> **Canonical tests:** `tests/unit/test_launchpad_kb.py` (`AC-LPD-001..005`),
> `tests/unit/test_launchpad_ledger.py` (`AC-LPD-010..016`),
> `tests/unit/test_arena_chain.py` (`AC-LPD-020..024`),
> `tests/unit/test_arena_tribunal.py` (`AC-LPD-030..036`),
> `tests/unit/test_arena_contested.py` (`AC-LPD-040..044`),
> `tests/integration/test_launchpad_proof.py` (`AC-LPD-201..204`).
> **Stage 6:** [docs/32](../32-launchpad-realignment.md) — verdict `works`.
> **Grounding:**
> [karpathy-autoresearch](../../kb/entities/karpathy-autoresearch.md),
> [challengeable-ruling](../../kb/concepts/challengeable-ruling.md),
> [evaluator-legitimacy](../../kb/concepts/evaluator-legitimacy.md),
> [cs-style-arena](../../kb/concepts/cs-style-arena.md).
> **Builds on:** PRD 02 (contract), PRD 17 (engine), PRD 20 (eval layer),
> PRD 22 (target profile), PRD 31 (arena reference game).
> **Closes:** issue #63 (replay trusts the recorded margin's value).

## Context

Three findings from a read-only survey on 2026-12-11 drive this PRD.

1. **Upstream stopped moving; the template misquotes it.**
   `karpathy/autoresearch`
   is still at `228791fb499a` (2026-03-26) with `program.md` byte-identical to
   the template's capture. But the template's raw capture renders loop step 3
   as `git commit -am` (upstream: bare `git commit`) and discard as
   `git reset --hard HEAD~1` (upstream: "git reset back to where you
   started"), and `kb/comparisons/autoresearch-platform-forks.md` conflates two
   curated lists. Upstream's swarm work exists only on a dormant `agenthub`
   branch the kb never recorded. Issue #651 upstream quantifies the noise gap
   (run-to-run σ 0.012–0.031 val_bpb) the template only notes qualitatively.
2. **The fork proved a generic core the template half-carries.** Its ledger
   replay re-derives the keep margin from the event's own values (fork
   `d6f1c22`); the template still trusts the recorded number — a ledger row
   claiming `margin: 0.01` over values implying `0.9` validates clean (#63).
   The fork also validates cost and records the margin quantile per event.
3. **The challengeable referee is the fork's differentiator.** Two seats
   (team A, team B) play on one frozen referee; every round record seals its
   predecessor (`prev_sha256`, `rules_sha256`, Merkle root at close), and a
   team may contest a ruling through a tribunal: file → steelman → hashed
   protocol → clean re-measure → ruling under a stated review class →
   one appeal on a *different* route. The fork carries it in 1,147 + 545 LOC
   (156 tribunal tests) — and has **never played a live case**. Its chain is
   its newest mechanism: added 2026-12-10, it has sealed one closed season
   (47) plus season 48's in-flight rounds. The template's arena kit (PRD 31)
   has seats and settlement but no chain and no tribunal.

A launchpad must be smaller than the instance it was distilled from. So this
PRD ports **formats and invariants**, not the fork's 30,946-line `core/`.

## Scope

- **kb re-grounding** — two new `kb/raw/` captures (upstream re-check; fork
  arena/tribunal harvest, quotes embedded, shas cited), `llm-wiki` synthesis
  into `kb/entities/karpathy-autoresearch.md`,
  `kb/comparisons/autoresearch-platform-forks.md`, a new
  `kb/concepts/challengeable-ruling.md`, `kb/index.md`, `kb/log.md`.
- **Engine ledger hardening** — `autoresearch/engine/autoresearch/ledger.py`
  (+ the minimum in `decide.py` / `loop.py`): margin re-derivation, per-event
  `margin_quantile`, cost validation. Legacy ledgers still replay.
- **Arena kit: chain + tribunal** — `autoresearch/contract/examples/arena/`
  gains `chain.py` and `tribunal.py` (stdlib, pure where possible), `play.py`
  gains `chain` and `tribunal` subcommands, and `ex2-iris-knn-cs/` gains a
  `tribunal/` folder with two scripted cases and a `chain.json`. Existing
  vendored `scoreboard.*` bytes do not change.
- **Proof gate** — one integration test that builds a fresh adopter-shaped
  repo in `tmp_path`, drives the real engine CLI with a scripted agent, and
  proves a keep, a clean replay and a refused forged margin.
- **Launchpad entry** — an `ADOPTING.md` § *Launchpad* naming the proven
  core, the optional layers, and the proof behind each.

## Out of Scope

- The fork's league runner (`core/arena.py`), its 36 metric definitions, its
  steward, seasons, g19 legs and dashboards — domain-specific.
- The engine's one-party contest layer (`contest.py`) and the fleet lease —
  generic but heavy; filed as issues, not ported.
- Making the char/size audits optional, and slimming `AGENTS.md` — filed as
  issues. (The service *is* in scope: SC-lpd-14..17 demote it to an opt-in
  layer; removing it is not.)
- Changing the examples' own `git reset --hard HEAD~1` mechanics — that is the
  template's documented driver choice, not an upstream claim.

## Success Criteria

- **SC-lpd-1 — Upstream is re-grounded and the misquotes are corrected.** A
  `kb/raw/articles/2026-12-11-*` capture records upstream HEAD, the
  `program.md` digest, the `agenthub` branch and issue #651; the karpathy
  entity page states the discard as "git reset back to where you started" and
  no longer attributes `--hard HEAD~1` or `commit -am` to upstream; the forks
  page no longer says yibie holds ~153 entries. _Verify:_
  `tests/unit/test_launchpad_kb.py` (AC-LPD-001, AC-LPD-002, AC-LPD-003).
- **SC-lpd-2 — The fork harvest is captured with provenance.** A
  `kb/raw/articles/2026-12-11-*` capture quotes the fork's record shapes
  (scoreboard, tribunal case, protocol) and its domain-neutral lessons with
  fork commit shas, and `kb/concepts/challengeable-ruling.md` exists, is
  indexed and cites it. No tracked file names a `scratchpads/` path. _Verify:_
  `tests/unit/test_launchpad_kb.py` (AC-LPD-004).
- **SC-lpd-3 — Replay re-derives the margin (#63).** For a keep that records
  `values`, replay recomputes `max(floor, q × SE)` from the event's own values
  and quantile; a recorded margin below the re-derived one is a problem naming
  the seq, an honest one passes, and a ledger with no `margin` replays by the
  floor rule as before. _Verify:_ `tests/unit/test_launchpad_ledger.py`
  (AC-LPD-010, AC-LPD-011, AC-LPD-012, AC-LPD-013).
- **SC-lpd-4 — The quantile travels with the event.** A keep/discard event
  written by the engine carries `margin_quantile` (`z` or `t`); replay uses the
  event's quantile; an event without one replays as `z`; an unknown quantile
  is a problem. _Verify:_ `tests/unit/test_launchpad_ledger.py` (AC-LPD-014,
  AC-LPD-015).
- **SC-lpd-5 — Cost is replay-validated.** A settled event whose `cost`
  carries a non-numeric, negative or non-finite `tokens` / `wall_seconds` is a
  problem; an absent cost is not (absent, never zero). _Verify:_
  `tests/unit/test_launchpad_ledger.py` (AC-LPD-016).
- **SC-lpd-6 — No regression.** Every pre-existing test passes; the only
  edits to a pre-existing test are those a new key or an opt-in skip forces
  (`margin_quantile` in `test_hypothesis_claim.py`'s exact key set, the
  service modules' `importorskip`), each named in docs/32. Includes the
  vendored arena replays (AC-ARN-020) and the engine replay
  (AC-ENG-201). _Verify:_ `bash tests/run.sh` (unit + integration) green.
- **SC-lpd-7 — Every record seals its predecessor.** `chain.py` hashes
  canonical JSON (`sort_keys`, compact separators) with `prev_sha256` inside
  the hashed text, `rules_sha256` over the *parsed* rules (a whitespace edit is
  not a rule change, a moved value is), a Merkle root over a closed list, and
  `verify` that names the first broken link and refuses an edit, a deletion, a
  reorder and a truncation. _Verify:_ `tests/unit/test_arena_chain.py`
  (AC-LPD-020, AC-LPD-021, AC-LPD-022, AC-LPD-023, AC-LPD-024).
- **SC-lpd-8 — A ruling is challengeable under fixed rules.** `tribunal.py`
  holds the case lifecycle as an edge table (a skipped or backwards transition
  is refused and nothing changes); the protocol is hashed at registration and a
  changed protocol is refused at run; review classes `exact` (any difference
  upholds) and `noisy` (uphold only if `|median − original| >
  max(noise_floor, 1.96 × SE)`); fewer than two reads or an inconclusive
  result **affirms**; one appeal per team per season on a route that must
  differ from the referee's; a forfeited bond goes to the pot, never to the
  rival. _Verify:_ `tests/unit/test_arena_tribunal.py` (AC-LPD-030 …
  AC-LPD-036).
- **SC-lpd-9 — One contested ruling is worked end to end.** `ex2-iris-knn-cs`
  ships two scripted cases — one **upheld** (the re-measure overturns the
  ruled value) and one **affirmed** (inconclusive) — whose `play.py tribunal`
  replay reproduces the vendored case records byte for byte, and whose
  `chain.json` verifies over the vendored scoreboards and both closed cases;
  the vendored `scoreboard.json` / `scoreboard.md` bytes are unchanged.
  _Verify:_ `tests/unit/test_arena_contested.py` (AC-LPD-040, AC-LPD-041,
  AC-LPD-042, AC-LPD-043) and `tests/integration/test_launchpad_proof.py`
  (AC-LPD-201).
- **SC-lpd-10 — The launchpad proves itself in CI.** In a fresh `tmp_path`
  repo holding only an adopter's three pieces (a metric command, a guard, an
  editable file), the real engine CLI with a scripted agent records a baseline
  and at least one keep that improves the metric; `status` replays the ledger
  clean (exit 0); the same ledger with one keep's `margin` forged below the
  re-derived value fails replay (exit 3) naming the seq. Runs in the existing
  `integration` job, no network, no model, under 60 s. _Verify:_
  `tests/integration/test_launchpad_proof.py` (AC-LPD-202, AC-LPD-203,
  AC-LPD-204).
- **SC-lpd-11 — The entry says what is proven.** `ADOPTING.md` §
  *Launchpad* lists the proven core (contract, engine, target profile,
  replay-validated ledger, chained round record) and the optional layers
  (arena + tribunal, supervisor, service), each with the doc or test that
  proves it, and names the proof test as the adopter's first green run.
  _Verify:_ `tests/unit/test_launchpad_kb.py` (AC-LPD-005).
- **SC-lpd-12 — The tribunal's limits are stated, not hidden.** The arena
  `README.md` says the tribunal is exercised by scripted cases only and has
  never decided a live round, here or downstream. _Verify:_
  `tests/unit/test_arena_contested.py` (AC-LPD-044).
- **SC-lpd-14 — The real-world path is the primary entry.** Upstream runs
  research as *a coding agent in the repo, pointed at `program.md`*; the
  downstream instance ran 48 seasons from the host CLI. Neither runs research
  through a service. `README.md` § *Quick Start* leads with the CLI +
  `program.md` path and places `docker compose` under an *Optional: service
  layer* heading; `AGENTS.md` § 4 makes `bash tests/run.sh` the unconditional
  check and the compose steps conditional on the service layer. _Verify:_
  `tests/unit/test_launchpad_service_optional.py` (AC-LPD-050).
- **SC-lpd-15 — The core tiers run without the service's dependencies.**
  `tests/requirements.txt` lists the core test deps only; the service's
  runtime deps move to `tests/requirements-service.txt`; every test module
  that imports `fastapi`, `fastmcp` or `autoresearch_service` skips at module
  level when they are absent (`pytest.importorskip`), so an adopter who never
  installs the `service` extra gets skips, not reds. _Verify:_
  `tests/unit/test_launchpad_service_optional.py` (AC-LPD-051).
- **SC-lpd-16 — CI gates on the service only when it is enabled.** The `e2e`
  job runs when the repository variable `SERVICE_ENABLED` is `true`; `qc-gate`
  accepts an `e2e` result of `skipped` only when it is not, and still fails on
  any other non-success. This repository sets the variable, so its own CI keeps
  proving the layer; a fresh adopter's repo starts with it off. _Verify:_
  `tests/unit/test_launchpad_service_optional.py` (AC-LPD-052).
- **SC-lpd-17 — The service runs declared target profiles, not a hard-coded
  dict.** `workloads.py` builds its allowlist from the profile names under
  `autoresearch/targets/` through PRD 22's validator; the bundled contract is
  `autoresearch/targets/contract.json`, resolving to the same verify, guard,
  metric, direction, scope and protect the old `_SPECS` entry held; an unknown
  name, a path or `..` is refused as before (REST 400); a profile added to the
  directory becomes a workload with no code change. That makes
  `autoresearch/targets/*.json` executable configuration — reviewed like code,
  never written from a request. The optional `commands` / `noise_floor` keys
  are read by the service only; `engine_argv` stays as PRD 22 states. _Verify:_
  `tests/unit/test_launchpad_service_optional.py` (AC-LPD-053, AC-LPD-054,
  AC-LPD-055).
- **SC-lpd-13 — Deferred work is filed, not dropped.** Issues exist for: the
  char/size audits as optional gates,
  slimming `AGENTS.md`, porting the fleet lease (PRD 21 staleness), and porting
  the engine contest layer. _Verify:_ the issue numbers recorded in
  [docs/32](../32-launchpad-realignment.md) § *Verification* (manual,
  `gh issue view N`).

## Test Mapping

| SC | Test IDs | Test file | Tier |
|----|----------|-----------|------|
| SC-lpd-1 | AC-LPD-001, AC-LPD-002, AC-LPD-003 | `tests/unit/test_launchpad_kb.py` | unit |
| SC-lpd-2 | AC-LPD-004 | `tests/unit/test_launchpad_kb.py` | unit |
| SC-lpd-3 | AC-LPD-010..013 | `tests/unit/test_launchpad_ledger.py` | unit |
| SC-lpd-4 | AC-LPD-014, AC-LPD-015 | `tests/unit/test_launchpad_ledger.py` | unit |
| SC-lpd-5 | AC-LPD-016 | `tests/unit/test_launchpad_ledger.py` | unit |
| SC-lpd-6 | full suite | `tests/run.sh` | unit + integration |
| SC-lpd-7 | AC-LPD-020..024 | `tests/unit/test_arena_chain.py` | unit |
| SC-lpd-8 | AC-LPD-030..036 | `tests/unit/test_arena_tribunal.py` | unit |
| SC-lpd-9 | AC-LPD-040..043, AC-LPD-201 | `tests/unit/test_arena_contested.py`, `tests/integration/test_launchpad_proof.py` | unit + integration |
| SC-lpd-10 | AC-LPD-202..204 | `tests/integration/test_launchpad_proof.py` | integration |
| SC-lpd-11 | AC-LPD-005 | `tests/unit/test_launchpad_kb.py` | unit |
| SC-lpd-12 | AC-LPD-044 | `tests/unit/test_arena_contested.py` | unit |
| SC-lpd-13 | — | `docs/32-launchpad-realignment.md` | manual |
| SC-lpd-14 | AC-LPD-050 | `tests/unit/test_launchpad_service_optional.py` | unit |
| SC-lpd-15 | AC-LPD-051 | `tests/unit/test_launchpad_service_optional.py` | unit |
| SC-lpd-16 | AC-LPD-052 | `tests/unit/test_launchpad_service_optional.py` | unit |
| SC-lpd-17 | AC-LPD-053..055 | `tests/unit/test_launchpad_service_optional.py` | unit |

## CI/CD Gate

- Unit ACs run in the existing `unit` job, integration ACs in the existing
  `integration` job. No new job, no network, no model call, no Docker.
- `chain.py` and `tribunal.py` are stdlib only; `tribunal.py`'s decision
  functions open nothing and read no clock (timestamps are passed in), so a
  scripted replay is byte-identical on every machine.
- `scripts/audit-chars.py` (80 cols) and `scripts/audit-size.py --max-kb 60`
  apply to every new file; `scripts/audit_pyramid.py` applies to the engine
  and service changes (its scan excludes `autoresearch/contract/`, so the
  arena modules' comment budget is measured by hand in docs/32).
- No new tracked root and no new dependency.

## Assumptions

- [ASSUMPTION] **A scripted case exercises the same code a live one would.**
  The tribunal's re-measure reads recorded values from the protocol; a live
  case would produce them from a clean checkout. The template proves the
  decision rules, not a live hearing — and says so (SC-lpd-12).
- [ASSUMPTION] **Formats beat modules for a launchpad.** An adopter copies a
  record shape and an invariant more easily than a 13k-line referee; the
  fork's own history (two independent re-derivations of hypothesis support)
  is the evidence that ported modules diverge anyway.

## Confidence

**High** for SC-lpd-1..6, 10 and 14..17 (upstream-verified facts, a
fork-proven ledger fix, small code). **Medium** for SC-lpd-7 (the chain shape
is fork-proven over one closed season only) and SC-lpd-8..9 (a fork-tested
mechanism that has never decided a live case).