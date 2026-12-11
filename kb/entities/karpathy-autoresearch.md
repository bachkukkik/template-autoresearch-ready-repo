---
title: Karpathy Autoresearch
created: 2026-09-04
updated: 2026-12-11
type: entity
tags: [autoresearch, architecture]
sources: [raw/articles/autoresearch-program-md-reference.md, raw/articles/autoresearch-template-research-conclusions.md, raw/articles/2026-09-26-autoresearch-methodology-registration.md, raw/articles/2026-12-11-autoresearch-upstream-recheck.md]
confidence: high
---

# Karpathy Autoresearch

Andrej Karpathy's reference implementation of letting an LLM agent run its own
miniature ML research program on a single GPU: *"AI agents running research on
single-GPU nanochat training automatically."*

## Key facts

- URL: https://github.com/karpathy/autoresearch · created 2026-03-06 · MIT
  (README; no LICENSE file — the API reports `license: null`) · Python
- **Frozen.** HEAD has been `228791fb499a` since 2026-03-26: 36 commits in
  total, 0 since 2026-10-28, 403 pull requests and 0 merges in the same window
  (counters and flow as of 2026-12-11: 101,902 ★ / 13,924 forks)
- Deliberately three files that matter: `prepare.py` (read-only), `train.py`
  (agent-edited), `program.md` (human-edited skill) — see
  [[autoresearch-contract]]
- Metric `val_bpb`, fixed 5-minute budget, `results.tsv` log, branch-per-run
  (`autoresearch/<tag>`), baseline first, NEVER STOP
- Repo is deliberately small/self-contained; notable forks on other platforms —
  see [[autoresearch-platform-forks]]
- Karpathy's own overnight run: ~700 autonomous changes, found bugs he'd missed
  in years of manual tuning (wrong optimizer betas, missing regularization),
  11% faster training (as quoted in the video corpus)

## The loop, in upstream's own words

The loop's step 3 is a bare `git commit`; its step 9 is the discard, worded
"git reset back to where you started" in `program.md:104` at `228791fb499a`,
byte-identical to the 2026-09-04 capture (`sha256 126c9059…`, trailing
newline stripped).

The `--hard HEAD~1` and `commit -am` spellings are not upstream's: the reset
expression belongs to downstream engines and to this template's own examples,
and the `-am` is a paraphrase of a plain commit. They are equivalent at the
tip of a branch, which is how the error survived — but a page that attributes
`--hard` to `program.md` is quoting a string that is not in the file.

## The swarm that never landed

`agenthub` (`7004de03bd05`) is a single commit adding `program_agenthub.md`
(9,223 bytes): a hub protocol with bearer-key registration, git-bundle push
and fetch, a leaf/frontier DAG, and a `#results` board whose post carries a
`platform` column. It was never merged and the README never references it;
`master` has no `docs/`, `agents/`, `swarm/` or runner.

Read: multi-agent work is design space upstream left open, not a shipped
feature. Two seats on one metric is what the template's arena kit implements —
see [[cs-style-arena]] and [[challengeable-ruling]].

## The noise gap, quantified

Issue #651 (2026-11-01, open, zero comments) re-ran the same commits under the
same conditions: a headline −3.53% becomes −0.75% to −1.56%, and the run-to-run
σ (0.012–0.031 `val_bpb`) is the same magnitude as the gain. That is the
empirical backing for a repeat count, a noise floor and a margin derived from
the spread — see [[deterministic-keep-gate]] and
[[fair-competition-invariants]].

## Relations

- Pattern basis for this template repo ([[template-agentic-ready-repo]])
- Positioned by the Badkur & Dak 2026 survey as the paradigm originator — see
  [[evaluator-legitimacy]] and [[autonomous-research-systems]]
- The video corpus puts the loop through domain adaptations — see
  [[domain-adaptation]], [[problem-selection]], [[autoresearch-video-corpus]]

The Goodhart / "always sample generated output" caveat often attributed to
upstream `program.md` is NOT upstream: the 2026-09-26 sha256 verification of
all four upstream files confirmed it was added by this template lineage's own
contract (the Caveats section). See [[methodology-registration]].

Related: [[autoresearch-contract]] · [[val-bpb-metric]] ·
[[fixed-time-budget]] · [[autoresearch-platform-forks]] ·
[[methodology-registration]] · [[challengeable-ruling]]

^[raw/articles/autoresearch-program-md-reference.md]
^[raw/articles/autoresearch-template-research-conclusions.md]
^[raw/articles/2026-12-11-autoresearch-upstream-recheck.md]
