---
title: Challengeable Ruling
created: 2026-12-11
updated: 2026-12-11
type: concept
tags: [autoresearch, research-method, data-model]
sources: [raw/articles/2026-12-11-downstream-arena-tribunal-harvest.md]
confidence: medium
---

# Challengeable Ruling

A **challengeable referee** is an evaluator whose decisions can be contested by
the party it scored, under rules fixed before the contest starts. The referee
still produces the only number that can win; what changes is that the number is
no longer final by construction. A team may file a case, the claim is
restated by the other side, an experiment is pre-registered and hashed, a
clean re-measurement decides, and one appeal is allowed on a route the referee
does not own.

The idea answers a gap that [[evaluator-legitimacy]] names but cannot close: an
evaluator is legitimate only while the evaluated party believes it. A ruling
nobody can challenge is legitimate by assertion. A ruling anybody can challenge
cheaply is noise. The mechanism below is the middle — expensive enough to
discourage a fishing expedition, bounded enough that a real defect can be
heard.

## Why a ruling needs a route out

The loop [[karpathy-autoresearch]] defines has one judge (`evaluate_bpb`), one
metric, and no appeal. That is the right default for a single seat, and it is
also the structural weakness of a two-seat game: the seat that loses a round
has no way to say the measurement was wrong. [[cs-style-arena]] gives two seats
a fair round; this page gives the loser of a round a hearing.

Three record problems make the hearing necessary, and each has a mechanical
fix:

| Problem | Fix |
|---|---|
| "Which rules priced this round?" has no answer | `rules_sha256` over the *parsed* rules, inside every record |
| A JSON file is a claim, not evidence — an edit after settlement reads like the round | `prev_sha256` inside the hashed text, plus a Merkle root at close |
| The referee's re-measure is the referee again | an appeal route that must differ from the referee's |

## The lifecycle is an edge table

A case moves through eight states in one direction `[M]`:

```
filed → steelmanned → registered → disproof → experimented → ruled
                                                        ├→ final
                                                        └→ appealed → final
```

A skipped or backwards transition is refused and nothing is written. A case is
ruled only after the experiment, so a ruling cannot be written over a case that
was never measured. The state machine is the whole safety property: it is why a
"ruling" cannot be produced by an impatient referee, and why a case file is
either a history or an error.

**Filing.** A team files one case of `kind` `ruling` (this round's number),
`metric` (the metric is rigged) or `rule` (the rule is written so the referee
cannot lose). The referee may file too — an automatic review of a keep that
lowers the assertion count or touches referee files — and that case costs no
bond and no challenge.

**Cost.** Filing costs a bond (5 by default) and one of a team's challenges
(2 per season segment, cap 3). The bond is the anti-noise device: a case that
loses is not free, and the party that pays is the one that asserted.

**Steelman.** The respondent restates the claim, and the case advances only
when the filer accepts the restatement; a refused restatement returns to the
respondent, at most twice. This is the cheapest part of the mechanism and the
one most likely to be dropped by a port — without it, the experiment measures
an argument the respondent never made.

**Protocol, fixed before any run.** Snapshot, seeds, `rules_sha256`, metric,
threshold, direction, repeats, the original (ruled) value, the two possible
outcomes, and either the base/head/recorded triple for a ruling case or the
worse/better tree pair for a metric or rule case. The referee stores
`protocol_sha256` over the canonical JSON of that whole block, including every
appended counter-experiment; a protocol that changes after registration is a
different protocol and the runner refuses it. Pre-registration is what stops
the standard from being chosen after the numbers are known.

## The three review classes

The class belongs to the **question**, not to the referee's convenience:

- `exact` — re-read de novo; any difference from the ruled value upholds.
- `noisy` — uphold only if `|median − original| > max(noise_floor, 1.96·SE)`.
  A single read of a noisy leg affirms.
- `judgement` — compare the rubric the ruling was graded on to the season's
  rubric; a missing rubric on either side affirms.

**Inconclusive affirms.** No reads, one read of a noisy leg, no rubric — all
affirm, because a case is not upheld by the absence of evidence. This is the
single most important asymmetry in the design: the mechanism's error is biased
toward leaving the ruling alone, which is what keeps a challenge from becoming
a free re-roll. It is the same bias as
[[deterministic-keep-gate]]'s "inconclusive is not a keep", pointed the other
way.

## Appeal on a different route

One appeal per team per season, decided by a panel whose route comes from the
target profile (see [[target-profile-contract]]) and which **must differ from
the referee's own route** — validated at load, before a season hears a case.
The rule is stated as a refusal: an appeal to the same reader decides nothing.
Where the first hearing asks "does the number reproduce", the appeal asks "does
a second kind of reader reach the same verdict", which is a different question
and the only one a second reading can answer.

## Money: the bond goes to the pot

A rejected or affirmed case forfeits its bond to the **season pot, never to the
respondent**. That one line kills the obvious degenerate strategy — farming
bonds by baiting the rival into challenges — and it is the same principle as
[[fair-competition-invariants]]' "a settlement rule must be earned": no party
may be paid for the other's loss without having produced a measurement.

An upheld `rule` case forks the game **forward only**, effective next round; an
upheld `metric` case waives the mutant gate for one keep; an upheld ruling is
re-measured and the round re-settled. A fork is never retroactive, so a rule
case cannot rewrite a settled season.

## The chain the ruling lives in

The tribunal is only half the mechanism; the other half makes the case file
evidence rather than a claim.

- **Every record seals its predecessor.** `prev_sha256` sits *inside* the
  hashed text, so re-pointing a record breaks its own link as well as the next
  one. Canonical JSON — sorted keys, compact separators, UTF-8 unescaped — so a
  re-indented record is the same record.
- **`rules_sha256` over parsed rules.** A whitespace edit is not a rule change;
  moving one value is.
- **The order is the record's own numbering.** Records are ordered by an
  integer `seq`, and a duplicate or a gap is refused; a file name never enters
  a hash.
- **The list is defined once.** Scoreboards then cases, in one function every
  reader calls; a root three readers define for themselves is three roots.
- **The tail needs a Merkle root.** Links cannot protect the last record, so
  the close folds the season and stamps the root into the ledger; an edited
  tail still moves it.
- **`verify` names the first break.** An edit, a deletion, a reorder and a
  truncation each fail with a location, not a boolean.

The same shapes are what [[run-record-contract]] asks of a single-seat run; the
chain is the multi-party version.

## The one-party variant

The same lifecycle applies without an opponent: an engine run can contest its
own keep/discard ruling. Opt-in (`--contest-cases N`); absent, the module is
never imported and the event stream is byte-identical. The directional review
inverts the question — a keep is upheld only if the candidate now measures
*worse* than the incumbent, and a discard only if it is better — and fewer than
two reads affirms. A pending remedy is written to disk before the tree moves,
so a crash leaves a reported pending state rather than silence, and a filing
route equal to the steelman route is refused before any model call.

## This template's port

The arena kit here (`autoresearch/contract/examples/arena/`, PRD 32) ships a
narrower shape than the downstream module `[M]`: **seven** states
(`filed → steelmanned → registered → ruled → appealed → final`, with `closed`
as the no-appeal ending) — the fork's `disproof` and `experimented` stages
fold into `ruled`, because a scripted case carries its re-measured reads in
the protocol — and **two** review classes, `exact` and `noisy`; `judgement`
is not ported. The chain detects an edit, deletion, reorder or truncation,
but a chain rebuilt and re-sealed from scratch verifies by construction:
only an external anchor (a published close digest, or the kit's rebuild from
source records in `play.py chain --check`) catches it.

## Honest limits

- **No live case has been decided anywhere in the record.** The downstream
  docket directory does not exist in the tree at the commit harvested, and its
  own verdict for the tribunal layer reads *partial*, "no season has run". The
  250-test count in `docs/58` includes the two consolidation-gate modules; the
  tribunal modules alone collect 161 at the harvested commit, and they prove
  the decision rules, not a hearing.
- **A hermetic re-measure cannot overturn a reproducible number.** If the
  referee's value reproduces exactly, the case affirms — and it should.
- **The local docket is advisory** against a seat that rewrites its own run
  directory. The anchor records a root it recomputed, not the seat's honesty.
- **A scripted case is not a live one.** The template exercises the lifecycle
  with scripted re-measurements; a live case would produce them from a clean
  checkout. What is proven is the rule set under a stated review class.
- **Cost.** A case costs a bond, a challenge, two agents' time and one
  re-measurement. That is the right price for a contested ruling and the wrong
  price for a metric that is simply noisy — which is why the noise floor and
  the repeats come first, and the tribunal second.

Related: [[cs-style-arena]] · [[evaluator-legitimacy]] ·
[[karpathy-autoresearch]] · [[fair-competition-invariants]] ·
[[deterministic-keep-gate]] · [[run-record-contract]] ·
[[target-profile-contract]]

^[raw/articles/2026-12-11-downstream-arena-tribunal-harvest.md]