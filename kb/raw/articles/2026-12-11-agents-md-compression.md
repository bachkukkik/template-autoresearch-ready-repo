---
source_url: https://github.com/bachkukkik/template-autoresearch-ready-repo
ingested: 2026-12-11
sha256: 1781edfd1d44fb61ad428478d08e37fea5252a914d518e4b5fd5debe9bfa5a22
source_type: repo capture — AGENTS.md before/after #75's trim
kind: article
title: "AGENTS.md compression, 2026-12-11 — the graphify layout change and 12 homes"
---

# AGENTS.md compression, 2026-12-11 — the graphify layout change and 12 homes

## Provenance

**What.** Two readings of `AGENTS.md` on 2026-12-11, around #75's
compression-with-pointers trim: the pre-trim blob (`1f55399`, 19,494 chars /
19,788 bytes / 362 lines) and the trimmed file (16,848 chars / 17,086 bytes /
307 lines). Both measured with `len()` and `splitlines()` in Python, never a
bare `wc -m` — this host sets `LC_CTYPE=C`, under which `wc -m` counts bytes.

**What it is not.** Not a byte capture of the doctrine: the pre-trim text stays
in git (`git show HEAD:AGENTS.md`). This file records the layout facts a later
reader needs — which region moved where, and which statement a downstream KB
page was citing when the section it named changed shape.

**Why this repo cares.** `kb/comparisons/codegraph-vs-graphify.md` cited
`AGENTS.md` *graphify* as an `### graphify` subsection. That heading no longer
exists. A KB page that describes the doctrine's layout has to be re-grounded
when the layout changes, or it sends an adopter to a heading that is not there.

## The graphify layout, before and after

| Version | Shape in `AGENTS.md` | Region chars |
|---|---|---|
| before | `### graphify (optional)` — a level-3 heading with two body lines: the artifact-scope sentence and `graphify query\|path\|explain` → the comparison page | 624 in `## codegraph` |
| after | no heading: two prose lines inside `## codegraph` — "Optional non-code knowledge graph (docs, SQL, configs, PDFs): `graphify query\|path\|explain` → `kb/comparisons/codegraph-vs-graphify.md`" | 607 in `## codegraph` |

Three things changed, and only one is cosmetic:

1. **The heading is gone.** There is no `### graphify` to link or point at; the
   routing sentence lives inside `## codegraph` and cites the comparison page
   directly.
2. **"Optional" moved from the heading into the sentence.** The qualifier
   survives as the word `Optional`, so the demotion the comparison page records
   is still stated — but a reader grepping for a heading will not find it.
3. **The condition left the doctrine file.** The old page-level clause
   "conditional on `graphify-out/graph.json`" is now carried by
   `docs/prd/07-codegraph-adoption.md` (the stage-4 PRD) and by `ADOPTING.md`
   (the `graphify-out/` step and its troubleshooting row), not by `AGENTS.md`.

## The trim as a whole

| Field | Before (`1f55399`) | After | Δ |
|---|---|---|---|
| chars (`len()`) | 19,494 | 16,848 | −2,646 |
| bytes | 19,788 | 17,086 | −2,702 |
| lines | 362 | 307 | −55 |
| headroom under the 20,000-char cap | 506 | 3,152 | +2,646 |

Headroom is 15.8% of the cap — 6.3x the 500-char floor `AC-CTX-003` enforces.
The method was uniform: a rule keeps its binding sentence, loses its
explanation, and gains the path that already holds the explanation.

| Region | What moved out, and to where | Δ chars |
|---|---|---|
| Document Funnel | the 24-line ASCII funnel → `README.md` § *Document Funnel*; the stage table and all eleven rules stayed | −787 |
| Harness Adapter | three non-Hermes per-harness rows → one row; *Repo-scoped skills* / *Sub-agents* / *Plan scratch space* folded into the fallback column | −672 |
| Development Commands | the heading and its four-command fence → § 6 (pre-PR CI) and `README.md` § *Quick Start* | −365 |
| UAT `sub5` block | stated once, every clause kept | −308 |
| `## pr-agent` | install and options → PRD 18 | −158 |
| `## What This Is` | one line plus `README.md` / `ADOPTING.md` pointers | −136 |
| Standing Orders | grew: §2–3's banned list and §6's command pointer sharpened | +91 |

## What survives, checked by guards rather than by reading

- The eleven funnel rules, the D0–D4 and `sub1`–`sub5` labels and the eight
  Standing Order headings: `tests/unit/test_funnel_structure.py` and
  `tests/unit/test_agents_md_lifecycle.py` read them and pass on the trimmed
  file.
- The five `/goal` occurrences are the same five, at new lines
  `[104, 129, 134, 181, 183]` (was `[132, 163, 168, 215, 217]`); the pin in
  `tests/unit/test_harness_neutrality_fallbacks.py` (AC-HRN-011) was recomputed,
  not loosened.
- Every test that reads `AGENTS.md` passes on the trimmed file — 18 files, 109
  tests — so no assertion tied to a removed statement broke.
- `AC-SWP-070` (`tests/unit/test_agents_md_budget.py`, PRD 33 SC-swp-11) is
  new: 3,000 chars of headroom, read through the module's `_effective_budget()`
  so a host pin below 20,000 tightens the target. The profit cannot be spent
  back down to the 500-char floor without a red unit tier.

## Dangling pointer left by the trim (recorded, not fixed)

`ADOPTING.md` line 302 ends its `graphify-out/` troubleshooting row with
"`AGENTS.md` *graphify*". The heading that row addresses no longer exists; the
routing sentence is inside `## codegraph`. Recorded here because the doctrine
file is owned by the change that made the trim, and a pointer that resolves to
no heading is a defect the funnel should see, not a fact.

## Limits

- The per-region deltas are section-boundary arithmetic across the two readings.
  A region whose heading changed identity would not appear in the table; none
  did in this trim.
- What was delegated is not recorded here. That is the 12-row home proof in
  #75's PR body, which names each removed fact, its published home and the
  guard that still reads it.
