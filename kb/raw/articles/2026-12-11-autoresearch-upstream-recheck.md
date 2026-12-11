---
source_url: https://github.com/karpathy/autoresearch
ingested: 2026-12-11
sha256: 78fe4af7cebdce2b06c28c5b3e2af0026605bdad38f5f132cf1c35d2aa4c065f
source_type: api-recheck
kind: article
title: "Upstream re-check, 2026-12-11 — frozen, two misquotes, agenthub, #651"
---

# Upstream re-check — `karpathy/autoresearch` at 2026-12-11

## Provenance

**What.** A read-only re-check of the upstream repository through the GitHub
API on 2026-12-11 (UTC), to settle which of the template's own recorded facts
still hold and which were paraphrased into error. Nothing was written to the
upstream repo; nothing was executed from it.

```
gh api repos/karpathy/autoresearch
gh api repos/karpathy/autoresearch/commits/master
gh api 'repos/karpathy/autoresearch/commits?since=2026-10-28T00:00:00Z'
gh api repos/karpathy/autoresearch/branches
gh api repos/karpathy/autoresearch/contents/program.md
gh api repos/karpathy/autoresearch/issues/651
gh api repos/karpathy/autoresearch/pulls/570
gh api 'search/issues?q=repo:karpathy/autoresearch+type:pr'
```

**What it is not.** Not an execution of the loop, not a review of any
downstream fork, and not a reading of upstream's history before 2026-10-28 —
that is `raw/articles/2026-10-28-autoresearch-real-world-engines.md`. The
load-bearing facts below were re-read on 2026-12-11; the per-PR titles are
quoted from the same read.

**Labels.** `[M]` read from the API or from the file at the sha cited; `[S]`
stated by an upstream issue or branch file, quoted; `[I]` inference.

**Why this repo cares.** The template teaches Karpathy's loop, so a wrong
quote of the loop is a wrong template. Two of the loop's steps had drifted in
this KB. The re-check fixes the wording, records the branches and the critique
the KB never carried, and lists what upstream deliberately leaves for an
adopter to add.

## Snapshot

| Field | Value (2026-12-11) |
|---|---|
| HEAD | `228791fb499afffb54b46200aca536f79142f117`, 2026-03-26 |
| Commits on master | 36, 2026-03-06 → 2026-03-26 |
| Commits since 2026-10-28 | 0 |
| Stars / forks | 101,902 / 13,924 |
| Files at root | 10: `README.md`, `program.md`, `prepare.py`, `train.py`, `pyproject.toml`, `uv.lock`, `analysis.ipynb`, `progress.png`, `.gitignore`, `.python-version` |
| Branches | `master` (`228791fb499a`), `agenthub` (`7004de03bd05`), `exp/H100/mar8` (`6c087cb5e218`) |
| Issues | 115 total; 195 open items counting PRs |
| Pull requests | 403 total; **no PR merged after the 2026-03-26 HEAD (#342)** |
| Licence | `null` — no LICENSE file; README says MIT |
| Releases / tags | none |

`[M]` (`gh api`, read 2026-12-11). The star and fork counters move hourly; the
sha, the commit count and the file list do not.

## `program.md` at HEAD — byte-identical, and what it says

Two digests, because the distinction is the whole story of the drift:

```
$ gh api .../contents/program.md | base64 -d | sha256sum
86cf987a5c381e46eefe0d0a82765223fd766d8d7acdc2afacfbbce15ecacece  -
$ ... | base64 -d | printf '%s' "$(cat)" | sha256sum
126c9059c3622215a02eb6b52f49ae17ab4d1930d99d28b61aed1676af64c5fb  -
```

`126c9059…` is the digest recorded in
`raw/articles/autoresearch-program-md-reference.md:4` (taken with the trailing
newline stripped). The file is unchanged since that capture; a body diff shows
only the newline artefact `[M]`.

### The experiment loop, verbatim

```
94  LOOP FOREVER:
95
96  1. Look at the git state: the current branch/commit we're on
97  2. Tune `train.py` with an experimental idea by directly hacking the code.
98  3. git commit
99  4. Run the experiment: `uv run train.py > run.log 2>&1` (redirect everything — do NOT use tee or let output flood your context)
100 5. Read out the results: `grep "^val_bpb:\|^peak_vram_mb:" run.log`
101 6. If the grep output is empty, the run crashed. Run `tail -n 50 run.log` to read the Python stack trace and attempt a fix. If you can't get things to work after more than a few attempts, give up.
102 7. Record the results in the tsv (NOTE: do not commit the results.tsv file, leave it untracked by git)
103 8. If val_bpb improved (lower), you "advance" the branch, keeping the git commit
104 9. If val_bpb is equal or worse, you git reset back to where you started
```

`[M]` (`program.md:94-104`, sha `228791fb499a`).

**The two misquotes, settled.** Step 3 is a bare `git commit` — no `-am`, no
staging flags of any kind. Step 9 is "you git reset back to where you
started": the file names no `--hard`, no `HEAD~1` and no other revision
expression. Those two renderings (`git commit -am` and
`git reset --hard HEAD~1`) appear in this KB's
`raw/articles/2026-10-28-autoresearch-real-world-engines.md:38,132` as if
quoted from upstream. They are not upstream's wording: the first is a
paraphrase, the second the spelling used by downstream engines and by this
template's own examples. The mechanics are equivalent at the tip of a branch,
which is why the error survived — but an adopter reading `program.md` does not
find either string, and a correction that says upstream mandates `--hard` is
wrong.

### The rest of the contract, verbatim in the part that matters

```
68  The TSV has a header row and 5 columns:
71  commit	val_bpb	memory_gb	status	description
77  4. status: `keep`, `discard`, or `crash`
```

> **Timeout**: Each experiment should take ~5 minutes total (+ a few seconds
> for startup and eval overhead). If a run exceeds 10 minutes, kill it and
> treat it as a failure (discard and revert). `[M]` (`program.md:108`)

> **NEVER STOP**: Once the experiment loop has begun (after the initial
> setup), do NOT pause to ask the human if you should continue. … The loop runs
> until the human interrupts you, period. `[M]` (`program.md:112`)

> **Simplicity criterion**: All else being equal, simpler is better. … A
> 0.001 val_bpb improvement that adds 20 lines of hacky code? Probably not
> 0.001 val_bpb improvement from deleting code? Definitely keep.
> `[M]` (`program.md`, same sha)

Frozen-evaluator facts at HEAD (`prepare.py`, unchanged): `MAX_SEQ_LEN = 2048`,
`TIME_BUDGET = 300`, `EVAL_TOKENS = 40 * 524288`, `MAX_SHARD = 6542`,
`VAL_SHARD = MAX_SHARD`, `VOCAB_SIZE = 8192`, `def evaluate_bpb(...)` `[M]`.

## The swarm that never landed — the `agenthub` branch

Master's tree has no `docs/`, `agents/`, `swarm/`, hub client or runner. The
multi-agent work exists as an abandoned branch `[M]`:

| Branch | Sha | Content |
|---|---|---|
| `agenthub` | `7004de03bd05cde617eca0b5cfe398ac02943484` | one commit adding `program_agenthub.md` (9,223 bytes); never merged, never referenced by the README |
| `exp/H100/mar8` | `6c087cb5e218` | a personal sweep: `train.py` + `results.tsv` |

`program_agenthub.md` is a full swarm protocol against a hosted hub,
`HUB=http://autoresearchhub.com`: bearer-key registration, git-bundle push and
fetch, a leaf/frontier DAG, and a message board `[M]`. What travels if an
adopter wants it:

> **Get frontier** (leaf commits — the tips of exploration with no children
> yet): `[S]`

> 6. **Report results to the hub.** Post to `#results` in this format:
>    `commit:<7-char-hash> platform:<gpu> val_bpb:<value> vram_gb:<value> |
>    <description>` `[S]`

> **Only push improvements.** The git tree on the hub should only contain
> commits that improved val_bpb. Discards and crashes are posted to `#results`
> but never pushed. `[S]`

> The `platform` field is important because results are hardware-dependent —
> the 5-minute time budget means faster hardware gets more training steps.
> `[S]`

Two tells that the design was intended and dropped: the branch replaces the
TSV with a hub post carrying a `platform` column, and master's `.gitignore`
already lists `worktrees/`, `results/`, `queue/` and generated agent prompt
files (`CLAUDE.md`, `AGENTS.md`) `[M]`. The README only *frames* a swarm
future ("Research is now entirely the domain of autonomous swarms of AI
agents…") — origin-story prose, not a feature `[M]`.

**Read for this template:** two agents on one metric is what the arena kit
implements; a hub, a frontier DAG and a public board are not part of the
proven loop. Upstream never shipped either, so a template that claims swarm
support is ahead of its own source.

## Issue #651 — the noise gap, quantified

Opened 2026-11-01, still open, zero comments `[M]`: *"program.md should require
repeated runs per config — baseline luck bias inflates reported gains."* The
body's numbers:

> `program.md` tells the agent to KEEP a run when `val_bpb` improves and to
> `git reset` when it doesn't — but with a **fixed wall-clock training
> budget**, a single run per config measures the *machine state* at least as
> much as it measures the change. `[S]` (#651)

> The headline number looked like **−3.53%**. After re-running the *same
> commits* under the same conditions, the honest number is **−0.75% to
> −1.56%**, and the run-to-run noise (**0.012–0.031** `val_bpb`) is the same
> magnitude as the gain itself. `[S]` (#651)

> a consistent **≈0.0011–0.0017 `val_bpb` per 1% of step count** — which is
> exactly the effect size I was trying to attribute to my changes. `[S]` (#651)

**Why this is load-bearing.** The template already said, qualitatively, that
upstream keeps deltas too small to separate from run-to-run variance. #651 is
the measurement: σ up to 0.031 `val_bpb` against a claimed 1–3% gain. It is
also the public proof for three things this repo treats as requirements rather
than refinements — a repeat count, a noise floor, and a margin derived from the
spread (the template's `kb/concepts/deterministic-keep-gate.md` and
`kb/concepts/fair-competition-invariants.md` carry the conclusion).

## The flow around the repo is frozen too

No PR has merged after the 2026-03-26 HEAD (#342, the merge commit of that
HEAD); 403 PRs and 115 issues have accumulated `[M]`.
The two design-relevant PRs on the same read, both closed unmerged:

| # | Proposal | Outcome |
|---|---|---|
| #570 | a *Multi-agent setups* section in `program.md` (cuckoo abandonment, octopus loose coupling for N>1 GPUs) | closed, unmerged |
| #572 | `results.tsv` 5 → 6 columns, a new `axis` between `status` and `description` | closed, unmerged |

So the five-column TSV and the single-agent loop are not merely un-edited —
they are the version the maintainer declined to change. An adopter should treat
`program.md`'s formats as stable and its silences as design space, not as
oversights.

## Ecosystem: two curated lists, not one

The README's "Notable forks" list is unchanged and is what this KB records
(`raw/articles/autoresearch-template-research-conclusions.md`). Outside it:

| Project | Stars | Last push | What it is |
|---|---|---|---|
| `webfuse-com/awesome-autoresearch` | 2,618 | 2026-09-21 | curated index, **113 entries**, CC0 |
| `yibie/awesome-autoresearch` | 798 | 2026-12-09 | a **second, separate** curated list |

Two different lists with nearly the same name, and the count belongs to the
first one. The generalized "autoresearch for any repo / any metric" idea is a
long tail, not a leader: every standalone clone found on the same read is tiny
(≤ 18 stars); the form that has users is the harness skill, not an engine.

## Delta against this KB's recorded belief

| Upstream fact (2026-12-11) | Recorded belief (file) | Status |
|---|---|---|
| HEAD `228791fb499a`, 2026-03-26 | same pin (`…engines.md:38,57`) | same |
| `program.md` byte-identical to the 2026-09-04 capture | `sha256: 126c9059…` (`autoresearch-program-md-reference.md:4`) | same |
| loop step 3 is bare `git commit` | "`git commit -am`" (`…engines.md:38`) | **template-wrong** |
| discard is "git reset back to where you started" | "`git reset --hard HEAD~1`" (`…engines.md:38`) | **template-wrong** |
| 10 files at root, three that matter | "Deliberately three files that matter" | same |
| 101,902 ★ / 13,924 forks | "98.7k" (`…engines.md:38`) | counters moved |
| no multi-agent code; swarm only on dormant `agenthub` | no record in `kb/` | **new** |
| no PR merged after the 2026-03-26 HEAD (#342); 403 PRs / 115 issues | no record | **new** |
| #651 quantifies σ 0.012–0.031 `val_bpb` | noise noted qualitatively (`…engines.md:255`) | **new** |
| two curated lists, 113 entries on `webfuse-com` | "~153 entries … yibie" (`autoresearch-platform-forks.md:30`) | **template-wrong** |
| README notable forks = 4, unchanged | same 4 | same |
| generalized any-repo engines all ≤ 18 ★ | generalization treated as an open opportunity | **new** (no leader emerged) |

## Twelve invariants any repo can adopt

Upstream's transferable core, stripped of ML specifics:

1. **One agent-editable target.** Exactly one artifact is writable per attempt;
   scope is a file boundary, not an instruction. Data, evaluator and constants
   are off limits.
2. **Immutable evaluator with a named ground truth.** One function is the
   metric; the agent may not edit it, redefine it, or add a dependency that
   changes it.
3. **Single scalar metric, direction pinned, scale-comparable.** Direction is
   fixed once, never re-derived per run.
4. **Fixed budget per attempt.** A wall clock, excluding startup, makes
   candidates comparable and caps cost per attempt; a hard kill at 2× budget.
5. **Baseline first.** The unmodified artifact is recorded before any change, so
   every later number has an anchor.
6. **Keep/discard by git, not by opinion.** Commit each attempt; keep = advance
   the branch, discard = reset to the start. Branch per run with a date tag,
   never reused.
7. **Untracked append-only ledger.** `results.tsv` outside git so it survives
   resets; crashes are rows with a placeholder metric, not omissions.
8. **Crash policy in two branches.** Trivial (typo, missing import) → fix and
   re-run; fundamentally broken → log `crash`, move on.
9. **Never stop.** After setup, no "should I continue?" checkpoint; ~100
   experiments per night is the design point.
10. **Simplicity as tiebreak.** Equal-or-better with less code is a win; a tiny
    gain bought with ugly complexity is a loss — a judgement rule the metric
    cannot express.
11. **The instruction file is the thing you iterate on.** The human edits
    `program.md`, not the code; the loop's quality is a property of that
    document.
12. **Deliberate smallness.** No config system, no distributed training, no
    plugin surface. Every downstream success added exactly one seam and kept
    the rest.

## What upstream deliberately does not have

An adopter must add: a target/stop condition, a plateau or iteration cap, a
noise floor or repeat-run rule (#651 is the proof it matters), a correctness
guard distinct from the metric, a validated ledger, and enforcement of the
edit scope in code rather than prose. This KB's answers are
`kb/concepts/deterministic-keep-gate.md`,
`kb/concepts/loop-stop-conditions.md`,
`kb/concepts/reward-hacking-countermeasures.md` and
`kb/concepts/run-record-contract.md`.

## Limits

- Counters (stars, forks, open items) are the 2026-12-11 API read and move.
- Only #570 and #572 were opened individually; other PR outcomes are the
  aggregate "no PR merged after the 2026-03-26 HEAD (#342)".
- `program_agenthub.md`'s hub endpoint was not probed — whether it resolves is
  *not found*.
- No third-party loop was executed for this capture; ecosystem figures are
  `stargazers_count` at the same read.
