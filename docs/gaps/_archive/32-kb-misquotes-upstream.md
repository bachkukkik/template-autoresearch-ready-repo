# 32 — kb misquotes upstream autoresearch

**Layers:** kb ↔ prd
**Status:** resolved
**Opened:** 2026-12-11

## Observation

| Side | Source | Claim |
|------|--------|-------|
| A | `kb/raw/articles/2026-10-28-autoresearch-real-world-engines.md` | upstream loop step 3 is `git commit -am`; discard is `git reset --hard HEAD~1` |
| B | upstream `karpathy/autoresearch` `program.md` @ `228791fb499a` | step 3 is a bare `git commit`; discard is "git reset back to where you started" |
| A | `kb/comparisons/autoresearch-platform-forks.md:30` | a curated list "with ~153 entries lives at github.com/yibie/awesome-autoresearch" |
| B | upstream ecosystem, 2026-12-11 | two lists: `webfuse-com` (113 entries) and `yibie` — count and slug conflated |
| A | `kb/` (grep `agenthub`) | no record of upstream's swarm work |
| B | upstream branch `agenthub` @ `7004de03bd` | `program_agenthub.md`, a hub protocol; never merged |

## Evidence

`gh api repos/karpathy/autoresearch/contents/program.md` at HEAD; the commit
list since 2026-10-28 is empty; `--hard HEAD~1` is the `agenthub` branch's
wording, not master's.

## Impact

PRD 02 and every example cite the kb as "what upstream does"; an adopter
reading the kb learns a destructive reset upstream never prescribed.

## Resolution

`kb/raw/` ingest + `llm-wiki ./kb/` — PRD 32 SC-lpd-1:
`kb/raw/articles/2026-12-11-autoresearch-upstream-recheck.md`, the karpathy
entity and forks comparison pages corrected;
`tests/unit/test_launchpad_kb.py` (`AC-LPD-001..003`).
