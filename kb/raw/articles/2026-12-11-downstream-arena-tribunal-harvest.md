---
source_url: https://github.com/vanilla-republic/vanilla-open-design-autoresearch
ingested: 2026-12-11
sha256: c0197297c9f7f2263bfe78698c728e143adac73568d4a7dd744562207b2f5955
source_type: code-capture
kind: article
title: "Downstream arena and tribunal harvest — a challengeable referee"
---

# Downstream arena and tribunal harvest

## Provenance

**What.** The ruling half of the mature downstream instance, read from the tree
at `vanilla-open-design-autoresearch` commit
`b91b2bb343e0bdfb6a32597bbffcc6f4d3b22e15` (2026-12-10) rather than from prose.
Files read in full or in the ranges named:

| Path (at `b91b2bb`) | Lines | What it holds |
|---|---|---|
| `vanilla-open-design-autoresearch:autoresearch/core/tribunal.py` | 1,147 | case document, edge-table lifecycle, bond, steelman, hashed protocol, review classes, appeal, close |
| `vanilla-open-design-autoresearch:autoresearch/core/chain.py` | 545 | canonical JSON, `link`, season list, Merkle root, `verify` |
| `vanilla-open-design-autoresearch:autoresearch/core/arena.py` | 11,336 | round runner: seal, play, collect, settle, land, close |
| `vanilla-open-design-autoresearch:autoresearch/engine/autoresearch/contest.py` | 1,185 | the one-party version of the same idea |
| `vanilla-open-design-autoresearch:autoresearch/core/referee.py` | 13,246 | the immutable evaluator the seats are scored on |
| `vanilla-open-design-autoresearch:autoresearch/league/` | — | 48 seasons; 107 rounds begun (104-107 in season 48, in flight) |

**What it is not.** Not a port and not the whole league. The 36 metric
definitions, the games and season history, and the dashboards are
open-design-specific and stay downstream (§ *What must not travel*).

**Labels.** `[M]` read directly in the code at the line cited; `[S]` stated by
a committed downstream doc, quoted with its number; `[I]` inference.

**Why this repo cares.** The template's arena kit (PRD 31) has seats and a
settlement but no chain and no way to contest a ruling. The downstream league
built both; the chain is its newest mechanism, added 2026-12-10 (commit
`6804229`, PR #197, `core/chain.py`). It has sealed one closed
season, season 47 (2 scoreboards; root matches that ledger's `tribunal_root`),
plus season 48's in-flight rounds 104-107 (no close record at `b91b2bb`), not
the 48 seasons the league itself has played. It has never run a tribunal case
for real. That split — a young, working chain and a tested-but-unplayed
tribunal — is exactly what a launchpad can port honestly.

## Roles

| Party | Who | Does | May not |
|---|---|---|---|
| **Seat A / Seat B** | one bounded agent process each, own git worktree (`arena/a-rNNN`, `arena/b-rNNN`), own token ledger, own wall slot | pick a leg, edit only `scope`, run the engine loop, commit candidates | see the rival's worktree; edit the referee, the profile or `protected` paths; land its own work |
| **Referee** | the evaluator, run from *this* repo with `--target-repo <worktree>` | produce the only number that can win; `guard`, `snapshot`, `aa-floor`, `drift`, `cheat` | be edited by a seat — the round hashes the evaluator surface before and after (`evaluator_tamper`) |
| **Arena** | the round/season runner | seal choices, run seats, collect, settle, land only the winner's keeps, close | score a leg itself — every number comes from the referee |
| **Tribunal** | the contestable-referee layer | hear a case against a ruling, a metric or a rule; run the pre-registered experiment; rule; seal | measure anything itself — `experiment.py` runs the measurement |

`[M]` (`core/arena.py`, `core/tribunal.py`, `core/referee.py` at `b91b2bb`).

## Record shapes, verbatim

**Scoreboard** — the unit of settlement, one per round, carrying its
predecessor's seal and the rules digest `[M]` (`round-NNN/scoreboard.json`):

```json
{"choices":{"A":{"strategy":"total_tokens","buy":0,"reason":"…"},"B":{…}},
 "floor":0.015,"next_floor":0.02,"bounty":{…},"equilibrium":{…},
 "profits":{"A":{"improvement":0.0,"metric_profit":0.0,"jackpot":false,
                 "golden_buzz":false,"comeback":1.0,"loc_bonus":0,
                 "audit_received":0,"noise":0.0,"paid":true,"penalty":-1,
                 "profit":-1.0,"reading":"measured","landed":false}},
 "guard_ok":true,"landed":{"A":false,"B":false},"merges":[],
 "provenance":{"commit":"…","referee_version":"5bd8d31572cd",
               "engine_version":"0.1.0","profile_sha256":"580c77b9…",
               "model_route":"litellm/…","cost":{"tokens":{"A":177090,"B":111060},
               "wall_seconds":1333},
               "environment":{"seat_mode":"staggered","token_budget":300000,
                              "wall_ceiling_seconds":2400}},
 "prev_sha256":"4b423d77…"}
```

`prev_sha256` inside the record is the link to the round before it;
`rules_sha256` is stamped by the same writer (`core/chain.py:157 link`)
`[M]`.

**Tribunal case** — one document per case, the protocol inside it `[M]`
(`league/tribunal/season-NN/case-NNN.json`; schema at `core/tribunal.py:203`,
`:246`):

```json
{"id":"…","season":46,"round":103,"filer":"A","respondent":"B",
 "kind":"ruling|metric|rule","target":"…","claim":"…","manipulation":"…",
 "evidence":[…],"bond":5.0,
 "state":"filed|steelmanned|registered|disproof|experimented|ruled|appealed|final",
 "history":[{"from":null,"to":"filed","actor":"A","at":"…"}],
 "protocol":{"snapshot":"<sha>","seeds":…,"rules_sha256":"…","metric":"…",
             "threshold":…,"direction":"lower","repeats":3,"original":…,
             "outcomes":{"uphold":"…","reject":"…"},
             "base":"<sha>","head":"<sha>","recorded":{"<sha>":value},
             "trees":{"worse":"<sha>","better":"<sha>"},
             "counter_experiments":[…]},
 "protocol_sha256":"…",
 "ruling":{"outcome":"uphold|reject|affirm","by":"referee","at":"…"},
 "appeal":{"by":"A","outcome":"uphold|affirm","at":"…","route":"…"},
 "closed":{"by":"…","at":"…"}}
```

`protocol_sha256` is taken over the canonical JSON of the whole protocol
*including* every appended counter-experiment (`protocol_sha256` at
`core/tribunal.py:644`, `append_counter_experiment` at `:793`), so a protocol
that changes after registration is a different protocol and the runner refuses
it (`require_registered` at `:772`) `[M]`.

**Contest anchor** — the league's check of the *engine's* docket
(`round-NNN/seat-a-contest.json`, `core/arena.py:5739 contest_anchor`) `[M]`:

```json
{"anchored_root":null,"cases":0,"docket":".autoresearch/contest",
 "docket_root":null,"pending":false,"reason":null,"verified":true}
```

The field lists are required, not closed: the validator refuses a record
missing a name and allows an extra key — `CASE_FIELDS` (13 names),
`PROTOCOL_FIELDS` (9), `RULINGS = ("uphold","reject","affirm")`,
`REVIEW_CLASSES = ("exact","noisy","judgement")`, `DEFAULT_BOND = 5`,
`CHALLENGES_PER_SEGMENT = 2`, `CHALLENGE_CAP = 3`,
`MAX_COUNTER_EXPERIMENTS = 3`, `MAX_STEELMAN_REFUSALS = 2` `[M]`.

## The lifecycle is an edge table

```python
EDGES = {
    "filed": ("steelmanned",),
    "steelmanned": ("registered",),
    "registered": ("disproof",),
    "disproof": ("experimented",),
    "experimented": ("ruled",),
    "ruled": ("appealed", "final"),
    "appealed": ("final",),
    "final": (),
}
```

`[M]` (`core/tribunal.py:73`). A skipped or backwards transition raises and
nothing is written; a case is ruled only after the experiment, so a ruling
cannot be written over a case that was never measured `[M]` (`:306`, `:869`).

**Bond to pot.** Filing costs a bond (default 5) and a challenge from the
filer's allowance; an uphold returns both, a reject or an affirm forfeits the
bond to the season pot and **never to the respondent** `[M]` (`settle_bond` at
`:546`). A referee-filed case — the automatic review of a keep that lowers the
assertion count or touches referee files — costs neither `[S]` (SC-trb-2).

**Review classes decide, and inconclusive affirms** `[M]` (`decide` at `:825`):

- `exact` → any difference from the ruled value upholds.
- `noisy` → upholds only if `|median − original| > max(noise_floor, 1.96·SE)`;
  a single read affirms.
- `judgement` → compares the rubric the ruling was graded on to the season's;
  a missing rubric on either side affirms.

> Anything inconclusive — no reads, one read of a noisy leg, no rubric on
> either side — affirms, because a case is not upheld by the absence of
> evidence. `[M]` (`core/tribunal.py:825`)

**Appeal on a different route.** One appeal per team per season; the panel
route comes from the target profile and is validated at load `[M]`
(`validate_appeal_route` at `:895`):

> `tribunal.appeal_route {route!r} is the referee's own route; an appeal to the
> same reader decides nothing` `[M]`

**Remedy and seal.** An upheld `rule` case forks the game *forward only*
(`games.json` decision `{choice: fork, case, effective_round: next}`); an
upheld `metric` case waives the mutant gate for one keep; `close_case`
(`:949`) is the no-appeal ending and records its actor. Only then is the case
sealed into the chain `[M]`.

## Chain invariants

Read from `core/chain.py` (module docstring, `:83`, `:142`, `:157`, `:245`,
`:327`, `:350`) `[M]`:

- **The seal is inside the hash.** `record_sha256` hashes the record *with* its
  own `prev_sha256` and `rules_sha256` fields included; a seal that excluded
  itself could be re-pointed after the fact without changing any other byte.
- **Canonical bytes.** Sorted keys, compact separators, UTF-8 without escaping:
  a hash depends on what the record says, not how a writer laid it out.
- **Rules over parsed data.** `rules_sha256` is taken over the *parsed*
  `metrics.json` and `games.json`, so a whitespace edit is not a rule change
  while moving one value is.
- **The numbering is the order.** `season_records` orders by the integer `seq`
  each record carries and refuses a duplicate or a gap; a file name never
  enters a hash.
- **The list is defined once.** `season_list` = the round scoreboards the close
  archived, in `seq` order, then the docket's cases in docket order. The close,
  `verify --season N` and the season page all fold that one list.
- **The tail needs a root.** Links cannot protect the last record, so the close
  folds every record into a Merkle root (`merkle_root` at `:327`) and stamps it
  into `ledger/season-NN.json`; an edited tail moves the root.
- **Verify names the break.** `verify` (`:350`) re-walks and reports the first
  broken link, so an edit, a deletion, a reorder and a truncation each fail
  with a location rather than a boolean.

## The engine contest variant (one party)

`engine/autoresearch/contest.py` applies the same lifecycle to a single seat's
keep/discard ruling, opt-in via `--contest-cases N`; absent, the module is
never imported and the event stream is byte-identical `[S]` (`docs/60` l.45).
File → steelman → register → re-measure on a clean worktree → directional
review → rule → remedy → seal. The directional review inverts the question: a
keep is only upheld if the candidate is now *worse* than the incumbent, and
fewer than two reads affirms. `pending.json` is written before the tree moves,
so a crash leaves a reported pending remedy rather than silence; and a filing
route equal to the steelman route is refused before any model call
(`same_route` at `:419`).

## Eighteen domain-neutral lessons

Each with the downstream record that proves it. Doc numbers are downstream
`docs/NN-*` at `b91b2bb`.

1. **A metric that returns 0 for an absent subject is worse than a refusal.**
   `cheaper` on a missing build context returned 0/exit 0, which a loop reads
   as a total win; the fix is exit 2 with "not configured — skipped". —
   `docs/20` l.214-218, `docs/63` l.28.
2. **Fail closed on every path, and name the profile you bound.** Five readings
   returned a number where a refusal belonged on a second repo; the fixes
   resolve `target_root()` in every branch and print the resolved profile. —
   `docs/63` l.24-58, l.192-245.
3. **A partially-run suite must refuse, not publish a time.** An OOM-killed run
   (31 `ok`, no `not ok`) scored as a fast pass; `rc != 0 and not bad` now
   refuses. — `docs/63` l.94-102.
4. **A timed-out agent takes its claim with it.** A kill at the wall killed
   stdout, so the trial recorded `hypothesis: null` and settlement refused a
   real keep; the fix is a claim file written before the first edit. — `docs/65`
   l.140-155; commit `b91b2bb` (#206).
5. **Fund the call from the wall you actually have.** A 154 s baseline plus a
   750 s call plus a 120 s reserve exceeded a 1,020 s ceiling and stopped a
   seat at iteration 0. — `docs/65` l.148-155.
6. **A metric name is not a brief.** Three legs were priced with no brief and
   too narrow a scope, so four seat-calls moved nothing. — `docs/65`
   l.156-166, l.202-217.
7. **Unknown is never zero.** Every unmeasured value is `null` with a reason:
   tokens on a killed run, an unreadable leg (`no_reading`), an unreadable
   round in the season total (`spend.unknown_rounds`). — `docs/46` l.41-51;
   `docs/58` l.122.
8. **A count needs its set.** A count gate passes a seat that fixes two items
   and breaks a third; the item diff (`appeared`/`disappeared` plus a hash of
   sorted ids) closes it. — `docs/46` l.31-36.
9. **Every attempt spends; ledgers rotate, never overwrite.** A replayed round
   reuses its ledger, so a season's cost is a lower bound; `attempt-<k>` rows
   make retries auditable. — `docs/46` l.35, l.159-161.
10. **An instrument may not fail the job it measures.** The CI record step is
    `continue-on-error`, reads `:-` defaults and has its own timeout. —
    `docs/46` l.50-51.
11. **Pre-register the claim, and separate "refuted" from "unmeasured".**
    `HYPOTHESIS: <mechanism> | PREDICT: <signed number> | FALSIFIED IF:
    <condition>`, per-trial `observed_delta` and `sign_match`. — `docs/38`
    l.9-11, l.82-95.
12. **At n=2, 1.96·SE is the wrong quantile.** With two repeats the 95 % value
    is 12.706; the same data that `z` keeps at 1.74 becomes `inconclusive` at
    11.26 under `t`. — `docs/38` l.62-67, l.85.
13. **A lease needs tri-state liveness and process-group ownership.**
    `True|False|None`, where an unreadable probe neither frees nor extends. —
    `docs/48` l.43-48, l.91-101.
14. **Declared budgets and windows must be read, not assumed.** Two crons both
    played the league because both scanned different things. — `docs/48`
    l.14-22.
15. **Seal the rules into the record.** "Which rules priced this round" had no
    answer; `rules_sha256` over the parsed metrics and games gives one. —
    `core/chain.py:10-30`.
16. **A settlement rule must be earned by landing.** One season paid +41.67 for
    a keep every cherry-pick dropped; the pot, the location bonus and the buzz
    now pay only on `landed is True`. — `core/arena.py:1254-1276`.
17. **Silence must carry a price.** A seat that produced no reading read as
    0.0; `_penalised_seat` (R43) and `_unfinished_seat` (R51) keep a crashed or
    killed seat out of the review's means, and the row is labelled `no_reading`.
    The league later made silence a metric: `silent_seats` (season 47). —
    `core/arena.py:1563`, `:1589`, `core/referee.py:11715`, `docs/59` l.87;
    `docs/57` l.268.
18. **An evaluator outside the worktree needs its own tamper guard.**
    `--protect` covers only the seat's tree; the round hashes referee, arena,
    profile and wrapper before and after and records `evaluator_tampered`. —
    PRD 22 l.141-152.

## Honest limits

- **No live tribunal case has ever been filed.** The docket directory
  `league/tribunal/` is absent from the tree at `b91b2bb`; the tribunal test
  modules (161 tests at `b91b2bb`, `AC-TRB-001..084`, 201..205) and `docs/58`'s
  verdict ("partial", "no season has run") are the whole evidence `[M]`.
  `docs/58`'s verification block counts 250 over ten files because it includes
  the two consolidation-gate modules (78 + 11); the tribunal modules alone are
  161.
- **No season ran under `rules.consolidation` / `rules.coop_pay`.** Built,
  tested, never played `[S]` (`docs/58` l.127).
- **No seat has ever filed an engine contest**, and no `--contest-cases` run
  appears in any season ledger `[S]` (`docs/60` l.124).
- **A hermetic re-measure cannot overturn a reproducible number** — the
  tribunal proves a decision rule, not a hearing `[S]` (`docs/60` l.125).
- **The local docket is advisory** against a seat that rewrites its own run
  directory; the anchor records `verified: true` about a root it recomputed,
  not about the seat's honesty `[S]` (`docs/60` § *Trust boundary*).

## The proven core, ranked

Ranked by how much of the loop each piece buys, and how strongly it is backed.

| # | Piece | Backing |
|---|---|---|
| 1 | three-file contract (`program.md` / `prepare.py` / `train.py`) | `docs/02` works, six worked examples |
| 2 | loop engine (`init/run/status/report`, `decide`, `measure`, `ledger`) | `docs/17` works on four harnesses |
| 3 | target-profile contract (metric command, direction, floor, repeats, scopes, guard) | `docs/63` across three repos |
| 4 | round record set (captains, seat runs, scoreboard, season ledger) | 48 seasons / 107 rounds begun (104-107 in flight) |
| 5 | chain (`prev_sha256`, `rules_sha256`, Merkle, `verify`) | sealed season 47 (2 scoreboards; root matches the ledger) |
| 6 | tribunal case + protocol | 161 tests, **never played** |
| 7 | engine contest layer | 59 tests, never exercised live |
| 8 | round runner (`arena.py`) | proven in play, least portable |
| 9 | fleet lease | proven live, needed only for unattended crons |
| 10 | command registry | proven, worth carrying only with a service |

**Ship / don't ship.** 1-4 are the proven core; 5 is proven on one season's
close. 6-7 are the differentiator and are honest as "mechanism, tested, never
played". 8-10 are optional infrastructure.

## What must not travel

The 36 metric definitions in `league/metrics.json`, the target profiles and
guard steps, `league/games.json` and its 48 seasons, the `docs/prd`-shaped legs
(which parse this repo's own `AC` grammar), the steward playbooks and the
dashboard/film generators are measurements of *this* repo's doctrine. A
template needs the metric *interface* and one worked example, not these.
