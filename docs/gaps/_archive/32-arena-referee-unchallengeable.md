# 32 — The arena referee cannot be challenged

**Layers:** kb ↔ prd
**Status:** resolved
**Opened:** 2026-12-11

## Observation

| Side | Source | Claim |
|------|--------|-------|
| A | downstream `autoresearch/core/tribunal.py`, `core/chain.py` | a ruling is contestable (file → steelman → hashed protocol → clean re-measure → ruling → one appeal on another route); every record seals its predecessor |
| B | `autoresearch/contract/examples/arena/` (PRD 31) | seats, settlement and a sealed captain choice; no chain over round records and no way to contest a ruling |
| B | `kb/` | no concept page for a challengeable ruling |

## Evidence

Downstream: 161 tribunal tests (`AC-TRB-001..084`), the chain sealed over
one closed season (47), no live case filed (`docs/58`, verdict
`partial`). Template:
`grep -rn tribunal autoresearch/contract` → no hits.

## Impact

An adopter's referee is final by construction: a wrong number cannot be
overturned, and a rewritten round record cannot be detected.

## Resolution

`kb/raw/` ingest + `llm-wiki ./kb/`, then code change + test — PRD 32:
`kb/raw/articles/2026-12-11-downstream-arena-tribunal-harvest.md` and
`kb/concepts/challengeable-ruling.md` (SC-lpd-2); `arena/chain.py`,
`arena/tribunal.py` and two scripted ex2 cases (SC-lpd-7..9, 12);
`tests/unit/test_arena_{chain,tribunal,contested}.py`
(`AC-LPD-020..044`).
