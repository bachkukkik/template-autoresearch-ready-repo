# docs/gaps — Gap Observations

Funnel stage 5 (see *Document Funnel* in `AGENTS.md`). A gap doc records **one
observed divergence** between two adjacent funnel stages. It is transient: it
exists to be closed.

Two kinds, and only two:

| Kind | Divergence | Typical cause |
|------|-----------|---------------|
| `kb ↔ prd` | The PRD asserts something the KB does not support, or the KB holds knowledge no PRD acts on | PRD written ahead of the knowledge, or stale intent |
| `prd ↔ code` | The codebase does not do what the PRD says, or does something no PRD asked for | drift, undocumented work, abandoned intent |

Divergence between *PRD* and *observed runtime behaviour* is not a gap doc —
that is stage 6, `docs/NN-slug.md`, authored via `coding-agents-docs-guideline`.

## Naming

```
docs/gaps/NN-slug.md      # NN = zero-padded sequence, matching docs/ and docs/prd/
```

## Required sections

```markdown
# NN — <short gap title>

**Layers:** kb ↔ prd | prd ↔ code
**Status:** open | resolved
**Opened:** YYYY-MM-DD

## Observation

What each side says, with paths and line refs for both. No interpretation.

| Side | Source | Claim |
|------|--------|-------|
| A | `kb/concepts/x.md` | ... |
| B | `docs/prd/01-topic.md:42` | ... |

## Evidence

The commands run and their output. A gap with no evidence is a hunch — it belongs in
`scratchpads/`.

## Impact

Who or what breaks if this stays open. If nothing does, close it as `wontfix`.

## Resolution

Exactly one of:

- `kb/raw/` ingest + `llm-wiki ./kb/` — the knowledge was missing
- PRD edit — the intent was wrong or stale
- Code change + test — the code was wrong (route through the coding pipeline)
- GitHub issue #N — real, but not now

State which, link it, then flip **Status** to `resolved`.
```

## Lifecycle

```
sub1 gap sync  ──►  docs/gaps/NN-slug.md (open)
                          │
                          ▼
              resolution applied upstream
                          │
                          ▼
              Status: resolved  ──►  moved to docs/gaps/_archive/ (local only)
```

Rules:

1. **One gap per file.** Two divergences = two files.
2. **No open gap survives a merge to `main` without a Resolution section.** An
unresolvable gap becomes a GitHub issue and the file is closed pointing at
it.
3. **Gaps never carry fixes.** They observe; upstream stages change.
4. **Every open gap has a row below.** `docs/README.md` points here for the gap
listing — a gap file with no row is invisible to the next agent.
5. **Where a resolved gap goes — this rule is the single statement of it:**
the file moves to `docs/gaps/_archive/`, its path structure preserved, on the
local working tree only. The directory is tracked through its `.gitkeep`;
every other file under it is gitignored. Its durable record is the PR or commit
that resolved it, not the working tree: `git log --all -- docs/gaps/` recovers
any closed gap. Every other file (see `docs/README.md`) points here rather
than restating the location.
6. **`NN` is never reused.** A withdrawn gap needs no tombstone file: the rule
retires the number, and history holds the record. Check a candidate number
against the archive's history before using it:

   ```
   git log --all --diff-filter=A --name-only --format= -- docs/gaps/ \
     | grep -o '[0-9][0-9]-' | sort -u
   ```

## Open gaps

| # | Gap | Layers | Status | Opened |
|---|-----|--------|--------|--------|
| 28 | [Seven veteran rules are declared, not enforced](28-veteran-rules-unenforced.md) | prd ↔ code | open | 2026-11-26 | one row at a time: a capability lands, its PRD moves the register row from `declared:` to `test:`, and its line goes; VD-09 closed that way, so the cheapest candidates are VD-18 then VD-19 (one settlement, twice), then VD-06 — see [PRD 28](../prd/28-veteran-layer.md) |

Resolved gaps leave this directory: their files move to the local, untracked
`docs/gaps/_archive/`, path structure preserved (rule 5). The list below is the
index of closed gaps — each names its file and the PR/commit that resolved it,
and each `NN` stays retired (rule 6):

- **Archived 2026-12-11** — `27-file-size-cap-cannot-hold.md`: PRD 33
SC-swp-10 set one 40 KB policy (the script default, no CI flag) and split the
five files over it; the frozen contract examples are measured, not exempt —
their largest file is under the cap — and 20 KB was not adopted (it would split
load-bearing engine modules for a gate the real-world instance deleted). Moved
to the untracked `_archive/`, path preserved.
- **Archived 2026-12-11** — resolutions landed with PRD 32 (launchpad
realignment), files moved to the untracked `_archive/`:
`32-replay-trusts-recorded-margin.md`, `32-kb-misquotes-upstream.md`,
`32-arena-referee-unchallengeable.md`.
- **Archived 2026-09-18** — resolutions landed in PR #9, files moved to the
untracked `_archive/`: `04-corpus-counts-stale.md`,
`05-sc7-start-command-drift.md`, `05-sc8-upgrade-paths-undocumented.md`,
`05-unit-auth-id-collision.md`, `06-runbook-unverified.md`,
`06-test-mapping-ac-034-stale.md`.
- **Archived 2026-09-19** — resolution landed in the PRD-07 edit (stage 4 now
carries the CodeGraph adoption): `07-codegraph-no-prd.md`; and resolution
landed in the `kb/raw/` re-ingest (both articles re-stamped, superseded
revisions preserved in `kb/_archive/raw/articles/`, layer-2 re-synthesis a
no-op): `03-kb-raw-scratchpad-citations.md`.
- **Archived 2026-10-16** — `07-codegraph-sync-affected-untested.md`: PRD-07
SC4/SC5 claimed a tracking gap that did not exist; closed to GitHub issue #29.
- **Archived 2026-10-16 (post-merge)** — resolutions landed in PR #31
(squash-merged as `639166b`): `02-contract-claims-unenforced.md` (contract
enforcement, PRD 02 SC7–SC11), `08-mandated-skills-unresolvable.md` (vendored
skills + install sources, PRD 08 SC9–SC12), `11-examples-unreproducible.md`
(baseline replay + honest provenance, PRD 11),
`16-quality-controls-not-adopted.md` (quality controls ported, PRD 16; the
`main` ruleset verified via `gh api …/rulesets` post-merge, AC-QC-011).
- **Archived 2026-11-10** — resolution landed in PRD-24 (four waves on
`feat/autoresearch-as-a-service`; PRD-24 waves W1–W3 + the empirical record
[docs/24](../24-autoresearch-as-a-service.md)): `24-three-loops-one-name.md`
moved to the untracked `_archive/`.
Renumbered 20 → 24 on 2026-11-15 with the topic files (downstream numbering
wins).
- **Archived 2026-11-26** — resolution landed in PRD-17 (the
`autoresearch/engine/` package + the real-OSS target ex5; verified in
[docs/17](../17-autoresearch-engine.md)): `17-loop-cannot-target-real-code.md`
moved to the untracked `_archive/`, path preserved. Its `Status:` still read
`open` while its own Resolution had said closed since PRD-17 landed, so it is
archived as `resolved` (rule 5), not withdrawn.
- **Archived 2026-11-27** — resolution landed in PRD-31 (the arena reference
game under `autoresearch/contract/examples/arena/`; verified in
[docs/31](../31-cs-arena-reference-game.md), verdict `works`):
`31-game-layer-shipped-as-example.md` moved to the untracked `_archive/`, path
preserved, and archived as `resolved` (rule 5).
- **Withdrawn** — `02-contract-files-missing.md`,
`03-governance-tests-missing.md`, `04-corpus-tests-missing.md`,
`05-dual-exposure-not-implemented.md`, `06-single-topic-no-isolation.md`.
These predate this directory; their resolutions landed in PRs #3–#5, so they
were withdrawn rather than closed here. Each is a record, not an open gap —
its `NN` is not reused, and each names the file that now owns that number.
