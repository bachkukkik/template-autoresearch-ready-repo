# 33 — Issue Sweep

> **What this records.** PRD 33 as built: every open issue on this repository
> resolved against what the real-world instance proved, plus the Dependabot
> path nobody filed. **Provenance:** intent
> [PRD 33](prd/33-issue-sweep.md); downstream
> `vanilla-open-design-autoresearch` @ `58268ec` (survey) and `102ca37`
> (re-count for #77); PR-Agent `v0.51.0` @ `e34269a`.

## What

One branch that fixes or closes issues #64, #69, #70, #71, #73, #74, #75,
#76 and #77, supersedes Dependabot PR #72, and repairs the Dependabot docker
directory.

## Why

- Nine issues were open, five of them filed by PRD 32 as deferred work; one
  scheduled job (Dependabot docker) failed on every run.
- Several issues proposed a fix the real-world instance had already disproved
  or reshaped; the sweep took the proven shape, or closed on the count.

## How

| Item | Verdict | Change |
|---|---|---|
| Dependabot docker | fix | directory `/autoresearch/service`, where the Dockerfile lives |
| PR #72 | fix differently | PR-Agent `v0.51.0` adopted here with its breaking changes: `[pr_code_suggestions]` dropped, `min_finding_confidence` replaces a retired knob, the 256000 default named beside the gateway's 32000 |
| #69 | fix differently | the numbering check binds the template's own PRD numbers (`TEMPLATE_PRD_NUMBERS`); an adopter's `50`+ passes, a template squat fails |
| #71 | fix differently | optional `program_sha256` in keep/discard provenance (file digest, else inline text, else absent), printed in `record.md`; replay never requires it |
| #73 | fix differently | the installed `<prefix>-prompt.tmpl.txt` renders; `target_repo` / `target_profile` are config keys — the downstream shape, not a hook |
| #70 | fix as written, hardened | argv-only `pre_fire_cmd` with a bounded timeout; any failure skips the fire; unknown config keys and malformed JSON exit 2 |
| #76 | fix (minimal port) | `autoresearch/supervisor/lease.py`: one holder per lane, tri-state liveness, hard cap ending the process group, holder-and-pid release; claimed after the marker guard |
| #74 | fix | `Pyramid gate` always runs; `Prose gates` skip when `PROSE_GATES_ENABLED` is `false`, as do the two corpus tests only |
| #64 | fix differently | 40 KB default with no CI flag; `loop.py` split into five siblings, three test modules split, `PRD.md`'s history moved to `docs/prd/README.md`; no new exemption |
| #75 | fix | `AGENTS.md` compressed with pointers; protected sections byte-identical |
| #77 | close with evidence | the engine contest layer never fired downstream |

`AGENTS.md` dropped facts already published elsewhere: the ASCII funnel
(`README.md` § *Document Funnel*), three per-harness rows merged into one,
the symlink paragraph (`ADOPTING.md` § *Step 1*, § *Step 4*), the
development-command block (`README.md` § *Quick Start*), the skill-to-phase
list (`README.md` § *Skills*), and the pr-agent and security detail
(`docs/prd/18`, `.credentials/README.md`, `SECURITY.md`).

## Verification

```bash
bash tests/run.sh
python3 scripts/audit_pyramid.py
python3 scripts/audit-chars.py
python3 scripts/audit-size.py
python3 -m pytest tests/unit/test_agents_md_budget.py -q
```

Observed on 2026-12-11 in the branch worktree:

| Check | Result |
|---|---|
| `tests/unit` | 890 passed (with `tests/requirements-service.txt`); core-only, the seven service modules skip |
| `audit-size.py` (no flag) | every tracked file within 40,960 bytes, 0 over, largest 40,166 B (`docs/11`) |
| `audit-chars.py` | 0 of 7,926 lines over 80 |
| `audit_pyramid.py` | 3 foundations green, ratio 6.1 % |
| `AGENTS.md` | 19,494 → 16,848 characters, 362 → 307 lines, headroom 3,152 (AC-SWP-070) |
| prose-gate opt-out | a 113-character line in a copy: `PROSE_GATES_ENABLED=false` → green; unset → `test_chars_holds_on_real_repo` red |
| lease suite ×3 | 38 passed each run with the service deps (32 + 6 integration skips core-only); eight-process claim race, one winner per round |
| loop split | 46 of 47 function bodies AST-identical to `main`; the 47th is #71's one line |
| test splits | 96 → 97 tests: 95 moved unchanged, one renamed and one added by the lease work |
| PR-Agent pin | `gh api repos/The-PR-Agent/pr-agent/git/ref/tags/v0.51.0` → `e34269a…`, licence MIT |
| #77 count | `find autoresearch/league/runs -name 'seat-*-contest.json'` downstream → 12 files, every one `cases: 0`, `docket_root: null`; no `.autoresearch/contest/` |

The recipe walk for the lease and launcher is recorded in
[docs/25](25-unattended-loop-recipe.md).

## What Works

- Every issue has a test or a measured close; no SC rests on prose alone.
- The proven downstream shapes were taken where the issue proposed another:
  config keys over a hook (#73), provenance over a required field (#71), the
  lease's invariants over its 1,448 lines, 2,381 with the session
  supervisor (#76).
- Reviews before merge caught a lease release any caller could trigger, a
  sweep that ignored its lane, an opt-out that its own test defeated, and a
  size exemption justified by the wrong file; all were fixed.

## What Fails

- **The lease is a minimal port.** It guards the tick, not the fired
  session; the downstream session supervisor and league budgets stay
  downstream (see docs/25 *What Fails*).
- **`TEMPLATE_PRD_NUMBERS` needs one line per new template PRD.** A template
  PRD added without it fails AC-VET-010 by design.
- **The 40 KB cap has 794 bytes of headroom** on its largest file
  (`docs/11`).
- **#77's mechanism stays unported.** An adopter who wants a contestable
  keep/discard reads the arena tribunal instead.

## Resolution

- Lease: port the session wrapper when an adopter's sessions outlive
  `idle_minutes` in practice.
- Numbering: the failure message names the missing registration.
- Size: split `docs/11` into index and detail when it next grows.
- Contest: reopen #77 when a downstream seat files its first case.

## Verdict

Works: all nine issues and the Dependabot fault are resolved on the branch,
each against the real-world instance's evidence, with every gate green; the
lease and the contest decision are deliberately minimal and say so.
