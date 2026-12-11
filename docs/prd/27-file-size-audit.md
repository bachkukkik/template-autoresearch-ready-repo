# PRD 27 — File-Size Audit: A 40 KB Byte Ceiling

> intent: put a numeric ceiling on every tracked file, so a file that stops
> being reviewable fails CI instead of growing quietly. The cap is the
> script's default — 40 KB — and CI runs it with no flag; the three file
> classes this repo may not shrink are exempt by policy. **Domain:** `size` —
> tracked-file byte size. **Canonical tests:**
> `tests/unit/test_audit_size.py` (`AC-SIZE-001..006`). **Renumbered:** ported
> from `bachkukkik/template-agentic-ready-repo` @ `18694c5`
> (`docs/prd/10-file-size-audit.md`). `10` here is the methodology record, so
> the ported pair lands at 26/27 in both layers.

## Context

A file that grows without a ceiling stops being reviewable: a 200 KB article
is skipped by reviewers and truncated by context windows, and an agent asked
to edit it pays for bytes it does not need. Nothing measured tracked file size
here before this gate, so growth was bounded by attention alone.

Upstream sized its cap to its own corpus: 91 tracked entries, 87 regular files,
largest 19,830 bytes, so a 20 KB cap was live with 650 bytes of headroom. This
repo's corpus is larger and its tail is structural: the files that bind a 40 KB
cap are `docs/11-worked-example-pipelines.md` (40,166 bytes) and the engine's
`ledger.py` (~38.6 KB), and 40 KB is the smallest cap at which the splits still
owed above it are natural seams. 20 KB would split load-bearing engine modules
for a gate the one real-world adopter of this template deleted rather than meet.
These counts move as the repo grows — `python3 scripts/audit-size.py --json` is
the authoritative source.

`[ASSUMPTION]` No `kb/` page covers file size: `grep -ril 'size cap' kb/`
returns nothing. 40 KB is a policy choice, and so is the exemption below.

## Deliverable

`scripts/audit-size.py` — stdlib-only CLI:

| Flag | Default | Effect |
|------|---------|--------|
| `FILE...` | tracked scope | Measure exactly these paths. |
| `--max-kb` | `40.0` | Cap = `int(max_kb * 1024)` = 40960 bytes. |
| `--json` | off | One JSON object instead of the table and findings. |
| `--verbose` | off | Print the per-file table even when clean. |

- Scope: the regular files in `git ls-files`. Untracked files never fail the
gate. A tree that is not a git repository falls back to a recursive walk.
- Skipped entries: the tracked symlinks (`CLAUDE.md`, `GEMINI.md`,
`.github/copilot-instructions.md`, `.claude/{commands,plugins,skills}`,
`.opencode/commands`). A link's own size says nothing about its target, and
every target is already in scope under its real path.
- The cap is inclusive: exactly 40,960 bytes passes, 40,961 fails.
- Strict by default: exit 1 when any measured file is over the cap.
- An unreadable file is a warning on stderr, counted as 0 bytes, never raised.
- Exempt paths are never measured, so they can never affect the exit code, and
they are never silent: each is counted as `exempt` in the summary line and in
the `--json` totals.

`tests/unit/test_audit_size.py` — hermetic unit tier (`AC-SIZE-0NN`):

| ID | Asserts |
|----|---------|
| `AC-SIZE-001` | The shipped tree passes at the 40 KB default, with **no flag**; totals agree with the rows; the largest row sorts first. |
| `AC-SIZE-002` | The default cap is inclusive and exact — 40,961 bytes fails, 40,960 passes — and `--max-kb 50` lifts the cap over the same file. |
| `AC-SIZE-003` | The default is 40.0 KB, `limit_bytes` yields 40960, `--help` exits 0, and a missing path exits 1 naming it. |
| `AC-SIZE-004` | Positional paths replace the tracked scope rather than add to it. |
| `AC-SIZE-005` | The auditor and its test module hold the 80-column rule. |
| `AC-SIZE-006` | The three policy exemptions are skipped and counted, never reported as offenders, and a same-sized ordinary file — and a frozen contract example, which needs no exemption — are still offenders at the 40 KB default. |

## Deviations from upstream

Four statements, because a port that hides its arithmetic is a port nobody can
audit later.

1. **The default is 40 KB, not 20 KB.** Upstream's 20 KB was sized to a
95-file corpus whose largest file was 19,830 bytes; this corpus has a longer
tail, and the two files that bind the cap are `docs/11` (40,166 bytes) and
`ledger.py` (~38.6 KB). 40 KB is the smallest cap at which the splits still
owed above it are natural seams, so no load-bearing module has to be cut for
the number. `AC-SIZE-002` and `AC-SIZE-003` pin the 40 KB boundary and
arithmetic, so the number cannot drift silently. 20 KB was considered and
rejected on PRD 33 SC-swp-10: it would split load-bearing engine modules for a
gate the only real-world adopter of this template deleted rather than adopt.
2. **CI runs the default, with no flag.** The `Prose gates` step runs
`python3 scripts/audit-size.py`, and `AC-SIZE-001` asserts the same default
from inside the unit tier, so a hand-run CLI and a CI run cannot disagree.
There is no adopted number separate from the script's default.
3. **`EXEMPT_PATHS` covers only classes this repo may not shrink.** The
mechanism is three literal entries — no globs, no config file, no CLI flag —
and each has a doctrine reason:

   | Entry | Kind | Why exempt |
   |-------|------|------------|
   | `kb/raw/` | directory prefix | Funnel rule 3 makes raw sources append-or-archive: an ingest may never edit or trim an existing source, so a byte cap could only be met by an edit the doctrine forbids. |
   | `kb/log.md` | whole path | The knowledge log is append-only (funnel rule 5): its growth *is* the record, and trimming it loses history rather than fat. |
   | `autoresearch/uv.lock` | whole path | Generated by `uv`: its size follows the dependency graph, and a hand edit breaks the lock. |

   The frozen contract examples are **not** exempt: `AC-TPL-014` pins
   `autoresearch/contract/prepare.py`, the example's own `prepare.py` is
   37,083 bytes — under the cap — so an exemption there would be load-bearing
   for nothing. `AC-SIZE-006` pins that an example over the cap is an offender.

4. **Measured state.** The five files that were over 40,960 bytes when PRD 33
opened — `test_harness_neutrality.py` (56,312), `loop.py` (50,902),
`test_engine_loop.py` (45,262) and `test_supervisor_recipe.py` (42,236), plus
`PRD.md` — were split along their existing seams in that same PR (PRD 33
SC-swp-10): test functions moved unchanged (except the one lease rename in
AC-URC-022c) and each group's collected count was unchanged by the split. The
largest
measured file is now under the cap, and `python3 scripts/audit-size.py` exits 0
with no flag.

**What the deviation costs.** 40 KB is 2× upstream's number, so the gate is
coarser than upstream's: it catches a file that has become unreviewable rather
than a file that crept past a tight budget. That is the price of a cap that the
tree can actually hold; the alternative was a gate that failed the tree it
ships with (28 files were over 20 KB when PRD 33 opened).

## Success Criteria

- **SC-fs-1** — Every measured tracked file is within the 40,960-byte default
cap, the totals agree with the per-file rows, and the largest row sorts first,
with no `--max-kb` flag. _Verify:_ `tests/unit/test_audit_size.py`
(`AC-SIZE-001`).
- **SC-fs-2** — The default cap is inclusive: 40,961 bytes fails and 40,960
passes, and `--max-kb 50` lifts the cap over the same file. _Verify:_
`tests/unit/test_audit_size.py` (`AC-SIZE-002`).
- **SC-fs-3** — The default is 40.0 KB, `limit_bytes` yields 40960, `--help`
exits 0, and a missing path exits 1 naming the path. _Verify:_
`tests/unit/test_audit_size.py` (`AC-SIZE-003`).
- **SC-fs-4** — Positional paths replace the tracked scope rather than add to
it, so a test can measure one synthetic oversize file. _Verify:_
`tests/unit/test_audit_size.py` (`AC-SIZE-004`).
- **SC-fs-5** — The auditor and its test module hold the 80-column rule.
_Verify:_ `tests/unit/test_audit_size.py` (`AC-SIZE-005`).
- **SC-fs-6** — `kb/raw/`, `kb/log.md` and `autoresearch/uv.lock` are exempt
whatever their size, are counted as `exempt`, and a same-sized ordinary file —
and a frozen contract example, which needs no exemption — are still offenders
at the default cap. _Verify:_ `tests/unit/test_audit_size.py` (`AC-SIZE-006`).

## Test Mapping

| SC | Test | Tier |
|----|------|------|
| Shipped tree within the 40 KB default | `AC-SIZE-001` | unit |
| Inclusive boundary and the flag | `AC-SIZE-002` | unit |
| CLI contract and cap arithmetic | `AC-SIZE-003` | unit |
| Explicit-path override | `AC-SIZE-004` | unit |
| Sources fit the 80-column rule | `AC-SIZE-005` | unit |
| Policy exemptions skipped and counted | `AC-SIZE-006` | unit |

## CI/CD Gate

Two enforcements, one number. The `unit` job's `Prose gates` step runs
`python3 scripts/audit-size.py` with no flag, so an over-cap tracked file fails
the job; the step sits after the `Unit tests` step in the same job, so pytest
reports first and the prose gates then confirm the corpus. `AC-SIZE-001`
asserts the same default from inside the unit tier, so a hand-run CLI and a CI
run cannot disagree. A failure names the file and its byte count.
`PROSE_GATES_ENABLED=false` is the documented adopter opt-out (PRD 33
SC-swp-9): the step and the corpus assertion skip together, and `AC-SIZE-006`
still proves the exemptions.

## Source attribution

No `kb/` page covers file size, so the 40 KB number is `[ASSUMPTION]` above.
Conventions: `AGENTS.md` §5 (PRD → Test → CI) and `PRD.md` § *Verification
Policy*. The tracked-scope rule follows funnel rule 1 (`AGENTS.md`): a document
outside stages 1–6 is a defect, and an untracked file is not part of the
doctrine the gate protects. The exemption reasons follow funnel rules 3 and 5
(`kb/raw/` append-or-archive, `kb/log.md` append-only) plus `uv`'s lock being
generated. Ported from
`bachkukkik/template-agentic-ready-repo` @ `18694c5`, PRD 10.

## Assumptions

- `[ASSUMPTION]` 40 KB is the right cap for this corpus: it is the smallest cap
at which the remaining splits are natural seams (`docs/11` at 40,166 bytes and
`ledger.py` at ~38.6 KB are the files that bind it), so no load-bearing module
is cut for the number.
- `[ASSUMPTION]` The three exemption classes are complete: every other class in
this tree can shrink, so an over-cap file elsewhere is a refactor, not a
policy exception.
- `[ASSUMPTION]` A byte cap is the right proxy for reviewability; it does not
measure structure, so a 39 KB file can be well organised and a 15 KB one can
be a tangle.

## Confidence

**High** — the mechanism is verified (`tests/unit/test_audit_size.py`: 6
passed) and the policy is the enforcement: the default is 40 KB, CI runs it
with no flag, and the corpus meets it after PRD 33's five splits. The three
exemptions are doctrine classes, not a way around the number, and the frozen
contract examples are measured.
