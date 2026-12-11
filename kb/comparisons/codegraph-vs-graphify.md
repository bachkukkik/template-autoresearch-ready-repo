---
title: CodeGraph vs graphify
created: 2026-09-18
updated: 2026-12-11
type: comparison
tags: [decision, integration]
sources:
  - raw/articles/codegraph-mcp-code-intelligence.md
  - raw/articles/2026-12-11-agents-md-compression.md
confidence: high
---

# CodeGraph vs graphify

Why: the template needed a **primary graph search for coding agents**. graphify
was the incumbent (its command set was documented in `AGENTS.md`); [[codegraph]]
was the challenger (research of 2026-09-16, see
`raw/articles/codegraph-mcp-code-intelligence.md`).

## Comparison (2026-09-16)

| Dimension | [[codegraph]] | graphify |
|---|---|---|
| Primary surface | MCP (one tool by default — `codegraph_explore`; +7 via `CODEGRAPH_MCP_TOOLS`) + 11 installer targets | `/graphify` skill + CLI; MCP is an opt-in `[mcp]` extra (`python -m graphify.serve`) |
| Artifact scope | code (30+ languages) | code + docs + SQL schemas + PDFs |
| Index | `.codegraph/` SQLite — local, gitignored | `graphify-out/graph.json` — committable |
| Sync | native file watcher, live | `graphify update .` after changes |
| Impact analysis | callers/callees/impact/affected-tests (`--stdin`) | — |
| Edge metadata | `provenance: 'heuristic'` on synthesized edges | — |
| Framework routes | yes (Express/Next.js/Rails/FastAPI/Django/Spring/Gin/…) | — |
| Runtime | Node (bundled; engines ≥20 <25) | Python (uv/pipx, `graphifyy`) |

## Verdict (this repo)

**Coexist.** [[codegraph]] = primary agent graph search for code structure —
it is the only tool in the set that is agent-wired (installer per harness),
live (watcher), and impact-aware (affected-test tracing), which is exactly the
job coding agents do. graphify = optional knowledge graph for non-code
artifacts (docs/SQL/PDFs) and the committable-graph-file niche. The cited
research records coexistence, not replacement: they do not compete for the same
job.
Recorded in the `## codegraph` section of `AGENTS.md` as one routing sentence:
graphify is still named **optional** there, but no longer as a `### graphify`
subsection — that heading was compressed away on 2026-12-11 (#75), and the
clause that graphify is conditional on `graphify-out/graph.json` now lives in
`docs/prd/07-codegraph-adoption.md` and `ADOPTING.md`, not in the doctrine file
(`raw/articles/2026-12-11-agents-md-compression.md`).

**Caveats.** codegraph is young (repo created 2026-01-18; 46 releases) with a
single primary maintainer, and its benchmarks are vendor-run (Claude-Code arm).

## Related

- [[codegraph]] · [[agent-code-graph-search]]
