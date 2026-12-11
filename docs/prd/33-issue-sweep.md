# PRD 33 — Issue Sweep: Real-World Fixes for Every Open Issue

> Intent: close every open issue on this repository with a fix grounded in
> what the real-world instance (`vanilla-open-design-autoresearch`) proved,
> not in what the issue first proposed. Where the downstream evidence says
> the proposal is premature, the issue closes with that evidence instead of
> code. **Domain:** `swp` — the sweep.
> **Canonical tests:** `tests/unit/test_sweep_small.py` (`AC-SWP-001..011`),
> `tests/unit/test_sweep_program_hash.py` (`AC-SWP-020..022`),
> `tests/unit/test_supervisor_launch.py` (`AC-SWP-030..036`),
> `tests/unit/test_supervisor_lease.py` (`AC-SWP-040..049`),
> `tests/integration/test_supervisor_lease_cli.py` (`AC-SWP-201..203`),
> `tests/unit/test_prose_gates_optional.py` (`AC-SWP-050..052`),
> `tests/unit/test_agents_md_budget.py` (`AC-SWP-070`).
> **Stage 6:** [docs/33](../33-issue-sweep.md) and
> [docs/25](../25-unattended-loop-recipe.md) (PRD 21's pending record).
> **Grounding:**
> [unattended-loop-recipe](../../kb/concepts/unattended-loop-recipe.md),
> [run-record-contract](../../kb/concepts/run-record-contract.md),
> [challengeable-ruling](../../kb/concepts/challengeable-ruling.md).
> **Builds on:** PRD 18, 21, 22, 26, 27, 28, 32.

## Context

A read-only survey on 2026-12-11 compared each open item with the template
at `116a69f` and the downstream instance at `58268ec`:

| Item | Template today | Downstream (real world) | Decision |
|---|---|---|---|
| Dependabot docker | scans `/autoresearch`; no Dockerfile there, every run fails | n/a | point at `/autoresearch/service` |
| PR #72 | PR-Agent pin `e673a02` (0.50.0); AC-PRA-004 red on the bump | same pin | adopt 0.51.0 (`e34269a`, MIT) with its breaking changes applied |
| #69 | AC-VET-010 scans the inherited `docs/prd/`; an adopter's first PRD `50` is red by construction | no such test | check only the template's own numbers |
| #71 | close record carries no `program.md` hash | every seat run records `program.md`'s sha256 (seasons 35–48) | optional `program_sha256` in provenance, never required on replay |
| #73 | `main()` never passes `script` to the template lookup; no target context | target repo/profile are config keys seeded into the prompt context | the downstream shape: config keys, not a hook |
| #70 | no pre-fire check | budget ceilings on the lease; argv + bounded timeout + skip in its launcher | optional argv-only `pre_fire_cmd`, fail closed |
| #76 | two-state live-run marker; a dead pid frees the lane | `lease.py` + `session_lease.py`, docs/48 verdict `works` | a minimal generic lease |
| #77 | n/a | contest layer never used: 12 seat artefacts, every one `cases: 0` | close with the evidence |
| #74 | prose gates mandatory | downstream deleted both gates | opt-out repo variable, default on |
| #64 | 20 KB policy unmet; CI at 60 KB | gate deleted | 40 KB policy, five files split |
| #75 | `AGENTS.md` headroom 506 chars | no slimming precedent | compress with pointers to ≥ 3,000 |

## Scope

- `.github/dependabot.yml`; `.github/workflows/{pr-agent,ci}.yml`;
  `.pr_agent.toml`.
- `tests/unit/test_veteran_register.py` (AC-VET-010).
- Engine: `autoresearch/engine/autoresearch/{record,ledger,loop}.py`
  (`program_sha256`), and `loop.py` split under 40 KB with its public names
  re-exported.
- Supervisor: `autoresearch/supervisor/overnight/{launch.py,
  config.example.json,prompt.tmpl.txt}`, a new
  `autoresearch/supervisor/lease.py`, the guard ladder.
- Gates: `scripts/audit-size.py` (`DEFAULT_MAX_KB = 40`), the `Pyramid gate`
  and `Prose gates` steps, `tests/unit/test_audit_chars.py`,
  `tests/unit/test_audit_size.py`.
- Size splits: `tests/unit/test_harness_neutrality.py`,
  `tests/unit/test_engine_loop.py`, `tests/unit/test_supervisor_recipe.py`,
  `PRD.md`.
- `AGENTS.md` compression; `ADOPTING.md` switches table.

## Out of Scope

- The downstream engine contest layer (#77) — closed on evidence.
- The downstream session supervisor, steward and league lease budgets beyond
  one optional token ceiling.
- Reaching 20 KB: 28 files exceed it, among them load-bearing engine modules
  (`ledger.py` 38 KB) and stage-6 records (`docs/11` 40 KB); the real-world
  instance deleted the gate rather than meet it.

## Success Criteria

- **SC-swp-1 — Dependabot scans a directory that holds the Dockerfile.** The
  docker entry names `/autoresearch/service`, and every docker entry's
  directory contains a `Dockerfile`. _Verify:_
  `tests/unit/test_sweep_small.py` (AC-SWP-001).
- **SC-swp-2 — PR-Agent 0.51.0 is adopted with its breaking changes.** The
  action is pinned to `e34269a` with a `v0.51.0` comment; `.pr_agent.toml`
  carries no section 0.51.0 ignores and states the new token default; PRD 18
  names the new pin. _Verify:_ `tests/unit/test_pr_agent_adoption.py`
  (AC-PRA-004) and `tests/unit/test_sweep_small.py` (AC-SWP-002).
- **SC-swp-3 — An adopter's PRD 50 is not a violation (#69).** AC-VET-010
  checks the template's own declared numbers: an adopter file numbered `50`
  or above passes, a template-owned number at `50` or above still fails, and
  the collision negative control is unchanged. _Verify:_
  `tests/unit/test_veteran_register.py` (AC-VET-010) and
  `tests/unit/test_sweep_small.py` (AC-SWP-010, AC-SWP-011).
- **SC-swp-4 — A run is attributed to its program (#71).** Keep and discard
  provenance carries `program_sha256` (the file's hash, or the inline text's
  when no file exists, or absent); `record.md` prints it; replay never
  requires it, so older ledgers validate unchanged. _Verify:_
  `tests/unit/test_sweep_program_hash.py` (AC-SWP-020, AC-SWP-021,
  AC-SWP-022).
- **SC-swp-5 — The prompt renders from the installed recipe (#73).** `main()`
  renders `<prefix>-prompt.tmpl.txt` beside the installed script in both the
  dry-run and the live path; `target_repo` and `target_profile` are optional
  config keys seeded into the prompt context (`target_repo` empty and
  `target_profile` keeping its existing `example` default, so an unset
  config renders byte-identical to before). _Verify:_
  `tests/unit/test_supervisor_launch.py` (AC-SWP-030, AC-SWP-031).
- **SC-swp-6 — A recipe can veto a fire (#70).** Optional `pre_fire_cmd` is
  an argv list (a string is refused at config load); it runs after the
  ladder and before the fire with a bounded timeout and no shell; a non-zero
  exit or a timeout logs a skip with its reason and exits 0. _Verify:_
  `tests/unit/test_supervisor_launch.py` (AC-SWP-032 … AC-SWP-036).
- **SC-swp-7 — One writer per lane, proven the downstream way (#76).**
  Release requires the holder's name and pid (only `--force` skips it, and
  `--force` also clears a malformed entry); `sweep --lane` touches only that
  lane; an expired holder whose group cannot be signalled keeps the lane;
  the ladder records a process group it owns; the live-run marker guard
  stays beside the lease.
  `lease.py` grants a lane to one holder; liveness is tri-state and an
  unreadable probe (`None`) never frees and never extends; a hard cap ends a
  holder that outlives it; ownership is the holder's process group, so a
  child that survives its parent still holds the lane; `acquire`,
  `release`, `status` and `sweep` are commands in the registry; the ladder
  claims the lease after the live-run marker guard, which stays. _Verify:_
  `tests/unit/test_supervisor_lease.py` (AC-SWP-040 … AC-SWP-049) and
  `tests/integration/test_supervisor_lease_cli.py` (AC-SWP-201 …
  AC-SWP-203).
- **SC-swp-8 — PRD 21 has its stage-6 record.** `docs/25` verifies the recipe
  without a live scheduler: install into a temporary root (dry-run, then
  real), the installed launcher's `--dry-run`, and a lease held across two
  launches. _Verify:_ [docs/25](../25-unattended-loop-recipe.md) §
  *Verification*.
- **SC-swp-9 — Prose gates are opt-out (#74).** The `Prose gates` step's
  char and size audits run unless the repository variable
  `PROSE_GATES_ENABLED` is `false`; the two corpus-wide assertions skip under
  the same switch; the pyramid audit and every synthetic audit test still
  run; `ADOPTING.md` names the switch beside `SERVICE_ENABLED`. _Verify:_
  `tests/unit/test_prose_gates_optional.py` (AC-SWP-050, AC-SWP-051,
  AC-SWP-052).
- **SC-swp-10 — The size policy is 40 KB and the tree meets it (#64).**
  `scripts/audit-size.py` defaults to 40 KB, CI runs it without a flag, the
  five files over 40 KB are split along their existing seams (public names
  re-exported, no test weakened), no new exemption is added, and gap 27
  closes. _Verify:_
  `tests/unit/test_audit_size.py` (AC-SIZE-001 … AC-SIZE-006).
- **SC-swp-11 — `AGENTS.md` keeps ≥ 3,000 characters of headroom (#75).**
  Every removed fact has a published home named in docs/33; the Document
  Funnel rules, the Lifecycle labels and the Standing Order headings are
  unchanged. _Verify:_ `tests/unit/test_agents_md_budget.py` (AC-SWP-070).
- **SC-swp-12 — #77 closes on evidence.** The issue is closed with the
  downstream count (`cases: 0` in every artefact) and a pointer to the arena
  tribunal's decision rules. _Verify:_ `gh issue view 77` (manual, recorded
  in docs/33).
- **SC-swp-13 — No regression.** `bash tests/run.sh` is green, the four
  pre-PR `act` jobs pass, and remote CI is green including Docker E2E.
  _Verify:_ docs/33 § *Verification*.

## Test Mapping

| SC | Test IDs | Test file | Tier |
|----|----------|-----------|------|
| SC-swp-1 | AC-SWP-001 | `tests/unit/test_sweep_small.py` | unit |
| SC-swp-2 | AC-PRA-004, AC-SWP-002 | `tests/unit/test_pr_agent_adoption.py`, `tests/unit/test_sweep_small.py` | unit |
| SC-swp-3 | AC-VET-010, AC-SWP-010, AC-SWP-011 | `tests/unit/test_veteran_register.py`, `tests/unit/test_sweep_small.py` | unit |
| SC-swp-4 | AC-SWP-020..022 | `tests/unit/test_sweep_program_hash.py` | unit |
| SC-swp-5 | AC-SWP-030, AC-SWP-031 | `tests/unit/test_supervisor_launch.py` | unit |
| SC-swp-6 | AC-SWP-032..036 | `tests/unit/test_supervisor_launch.py` | unit |
| SC-swp-7 | AC-SWP-040..049, AC-SWP-201..203 | `tests/unit/test_supervisor_lease.py`, `tests/integration/test_supervisor_lease_cli.py` | unit + integration |
| SC-swp-8 | — | `docs/25-unattended-loop-recipe.md` | manual |
| SC-swp-9 | AC-SWP-050..052 | `tests/unit/test_prose_gates_optional.py` | unit |
| SC-swp-10 | AC-SIZE-001..006 | `tests/unit/test_audit_size.py` | unit |
| SC-swp-11 | AC-SWP-070 | `tests/unit/test_agents_md_budget.py` | unit |
| SC-swp-12 | — | `docs/33-issue-sweep.md` | manual |
| SC-swp-13 | full suite | `tests/run.sh` | all |

## CI/CD Gate

- Unit ACs in `unit`, integration ACs in `integration`; no new job.
- The lease is stdlib only; every subprocess carries a timeout; no
  `shell=True`.
- `audit-size.py` runs without a flag at 40 KB; `audit-chars.py` at 80
  columns; both skip only when `PROSE_GATES_ENABLED` is `false`.

## Assumptions

- [ASSUMPTION] **A minimal lease keeps the downstream invariants.** The
  downstream lease is 1,448 lines (2,381 with its session supervisor); the
  template ports the lane lock,
  tri-state liveness, hard cap and process-group ownership, and leaves the
  session supervisor and league budgets downstream.
- [ASSUMPTION] **40 KB is the honest cap.** Five files exceed it and each has
  a natural seam; 32 KB would split six engine modules for a gate the
  real-world instance deleted.

## Confidence

**High** for SC-swp-1..6, 9, 12, 13 (small, verified mechanisms). **Medium**
for SC-swp-7..8, 10, 11 (larger ports and refactors).
