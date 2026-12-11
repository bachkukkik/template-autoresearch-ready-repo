# 32 — Ledger replay trusts the recorded margin's value

**Layers:** prd ↔ code
**Status:** resolved
**Opened:** 2026-12-11

## Observation

| Side | Source | Claim |
|------|--------|-------|
| A | `docs/prd/20-agent-evals.md` | a keep must clear `max(floor, 1.96 × SE)`, re-checked on replay |
| B | `autoresearch/engine/autoresearch/ledger.py` `_margin_problem` | replay checks `delta > recorded margin` and never re-derives the margin from the event's own `values` |
| C | downstream `vanilla-open-design-autoresearch` @ `d6f1c22` | `_margin_recompute_problem` re-derives the margin; a mismatch is a violation |

## Evidence

`docs/21-agent-evals.md` § limits: "a fabricated 1.0 validates where three
repeats derive 2.0057". Issue #63 restates it. The downstream fix landed in
PR #118 of that repo.

## Impact

A ledger row can claim a smaller margin than its values imply and replay
clean — a reward-hack path past the eval layer's only gate.

## Resolution

Code change + test — PRD 32 SC-lpd-3..5: `ledger.py` re-derives the margin from
the event's own values and quantile, validates `margin_quantile` and `cost`;
`tests/unit/test_launchpad_ledger.py` (`AC-LPD-010..016`, 22 tests). Closes
#63.
