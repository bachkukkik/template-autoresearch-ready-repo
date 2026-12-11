# 32 — Launchpad Realignment

> **What this records.** PRD 32 as built: the template re-grounded against
> upstream `karpathy/autoresearch`, the downstream instance's proven core
> distilled into it (replay-validated ledger, chained round record,
> challengeable referee), and the REST/MCP service demoted to an opt-in
> layer. **Provenance:** upstream @ `228791fb499a` (re-checked 2026-12-11);
> downstream `vanilla-open-design-autoresearch` @ `b91b2bb`; knowledge
> captures `kb/raw/articles/2026-12-11-autoresearch-upstream-recheck.md` and
> `kb/raw/articles/2026-12-11-downstream-arena-tribunal-harvest.md`; intent
> [PRD 32](prd/32-launchpad-realignment.md).

## What

A template an adopter borrows on top of any repo to run autoresearch whose
loop, ledger and referee carry their own proof, with the real-world shape — a
coding agent in the repo pointed at `program.md`, driven by the engine CLI —
as the primary entry and every heavier layer opt-in.

## Why

- **Upstream froze; the kb misquoted it.** `karpathy/autoresearch` has not
  moved since 2026-03-26, but the kb rendered its loop step as
  `git commit -am` and its discard as `git reset --hard HEAD~1`; upstream says
  a bare `git commit` and "git reset back to where you started".
- **Replay trusted the recorded margin** (#63): a keep claiming `margin 0.01`
  over values implying `0.9` replayed clean. Downstream fixed it in `d6f1c22`.
- **The referee was final.** Downstream built a tribunal and a hash chain
  over round records; the template's arena kit had neither.
- **The service was the default gate**, yet neither upstream (no service) nor
  downstream (48 seasons from the host CLI) runs research through one.

## How

| Layer | Change | Files |
|---|---|---|
| kb (stages 2–3) | Two captures; karpathy entity and forks page corrected; new `challengeable-ruling` concept | `kb/raw/articles/2026-12-11-*`, `kb/entities/karpathy-autoresearch.md`, `kb/comparisons/autoresearch-platform-forks.md`, `kb/concepts/challengeable-ruling.md` |
| Engine ledger | Replay re-derives the margin with `decide.margin` from the event's own `values` and `margin_quantile`; the keep's `metric` must equal the median of its `values`; non-finite or oversized values are a named problem, never a crash; settled `cost` is validated (absent is fine) | `autoresearch/engine/autoresearch/{ledger,loop}.py` |
| Arena kit | `chain.py` (canonical JSON, `prev_sha256` inside the hash, Merkle-rooted close carrying `rules_sha256`, `verify` naming the first break, optional external anchors); `tribunal.py` (seven-state edge table, hashed protocol, `exact`/`noisy` review, inconclusive affirms, one appeal on a different route, bond to the pot, settles once); `play.py chain --check` rebuilds from source and compares byte for byte; `play.py tribunal` replays scripted cases | `autoresearch/contract/examples/arena/`, `ex2-iris-knn-cs/{chain.json,tribunal/}` |
| Service | Opt-in: core tests need `pytest` only; service modules `importorskip`; `e2e` runs when `vars.SERVICE_ENABLED == 'true'`, `qc-gate` accepts a skipped `e2e` only then; CI asserts the service deps import so this repo cannot skip silently; workloads come from `autoresearch/targets/*.json` (profiles declaring `commands`), not a hard-coded dict | `autoresearch/service/autoresearch_service/workloads.py`, `autoresearch/targets/contract.json`, `autoresearch/target/target.py`, `.github/workflows/ci.yml`, `tests/requirements{,-service}.txt` |
| Entry | `README.md` Quick Start: proof test → `init`/`doctor`/`run`/`status` in your repo → agent on `program.md`; `ADOPTING.md` § *Launchpad* lists the proven core and the optional layers with their proof; `AGENTS.md` § 4 runs `bash tests/run.sh` first, compose only with the service on | `README.md`, `ADOPTING.md`, `AGENTS.md` |

The chain detects an edit, deletion, reorder or truncation, but a chain
rebuilt and re-sealed from scratch verifies by construction; `chain --check`
closes that for a vendored example by rebuilding from `scoreboard.json` and
the case files, and `verify(expected_root=…)` takes an external anchor.

Edits to pre-existing tests are only those the change forces:
`margin_quantile` added to `test_hypothesis_claim.py`'s exact key set, and
`pytest.importorskip` at the top of the nine service test modules, plus
docstring-only updates naming `tests/requirements-service.txt` in
`tests/conftest.py`, `test_multi_topic.py` and `test_service_endpoints.py`.

## Verification

```bash
bash tests/run.sh                       # unit + integration
python3 -m pytest tests/integration/test_launchpad_proof.py -q
python3 scripts/audit_pyramid.py
python3 scripts/audit-chars.py
python3 scripts/audit-size.py --max-kb 60
python3 autoresearch/contract/examples/arena/play.py chain \
  autoresearch/contract/examples/ex2-iris-knn-cs --check
```

Observed on 2026-12-11 in the PR worktree:

| Check | Result |
|---|---|
| `tests/unit` | 816 passed (the `docs/32` link test turned green with this file) |
| `tests/integration` | 56 passed in 243 s |
| `test_launchpad_proof.py` | 4 passed in ~2.4 s — baseline 10.0, a keep with two recorded reads, `status` exit 0, a forged margin exit 3 naming `seq 2` |
| core-only venv (`tests/requirements.txt` only) | `tests/unit` 754 passed, 7 skipped (the service modules), 0 errors |
| `audit_pyramid.py` | 3 foundations green, 0 findings, ratio 6.1 % |
| `audit-chars.py` | 0 / 8,019 lines over 80 |
| `audit-size.py --max-kb 60` | 484 files within 61,440 bytes |
| `play.py chain … --check` | `7 records verify; the rebuild from source matches` |
| re-seal attack (round-1 payoff → `[999,999]`, re-linked, re-closed) | `verify()` → `None`; `chain --check` exit 1, `index 0 does not match the source record` |
| README Quick Start trial in a throwaway repo | `init` 0, `doctor` 0, `run` baseline 10 → keeps 7, 4, 1, `status` `ledger: valid` |
| upstream re-check | `gh api repos/karpathy/autoresearch/commits` → HEAD `228791fb499a`, 0 commits since 2026-10-28 |

Deferred items are filed: #74 (char/size audits optional), #75 (slim
`AGENTS.md`), #76 (port the fleet lease; PRD 21 stale), #77 (port the
engine contest layer).

## What Works

- Replay rejects a forged margin, a metric that is not its values' median,
  an unknown quantile and an invalid cost, and fails a NaN ledger with
  `ledger: INVALID` and exit 3 instead of a traceback.
- Legacy ledgers without `margin` or `values` replay exactly as before.
- Two scripted tribunal cases on ex2: case 1 upheld (re-measure overturns
  round 1's ruled value), case 2 affirmed (inconclusive); both replay byte for
  byte; the vendored scoreboards are unchanged.
- A manual mutation experiment (each guard replaced by a no-op, the suite
  re-run) kills all six tail and formula mutants (close count,
  Merkle root, `bond_settled`, `1.96 → 2.576`, `SE → stdev`, canonical JSON).
- An adopter without the service extra gets skips, not reds; a profile
  dropped into `autoresearch/targets/` becomes a service workload with no code
  change, and names like `../x`, `CONTRACT` or `a\x00b` are refused.

## What Fails

- **The tribunal has never decided a live round.** Here and downstream it is
  exercised by scripted cases only; downstream's docket is empty.
- **The chain is young downstream.** It sealed one closed season (47) plus
  season 48's in-flight rounds before being distilled here.
- **Replay is not tamper-proof.** A ledger that omits `values` and `margin`
  opts out of the re-derivation (legacy compatibility), and an author who
  forges `values` consistently is not detectable from the ledger alone.
- **Target profiles are now executable configuration.** A `commands` entry
  runs as argv in the service; the trust boundary widened.
- **`test_service_endpoints.py` binds a fixed port (18000).** Two concurrent
  runs of the suite in one host collide and fail with `URLError`.

## Resolution

- Live tribunal: file the first real case when an adopter's arena plays a
  round; until then the README and kb state the limit.
- Chain maturity: PRD 32 rates SC-lpd-7 medium confidence; revisit after more
  sealed seasons downstream.
- Replay limits: stated in `ledger.validate`'s docstring; an external anchor
  (a published ledger digest) is the remedy, out of scope here.
- Profiles: review `autoresearch/targets/*.json` like code; nothing writes
  one from a request (stated in PRD 32 SC-lpd-17 and PRD 22's amendment).
- Fixed port: run the integration tier once per host; a free-port fixture is
  a separate change.

## Verdict

Works: the template now carries upstream's real loop, downstream's proven
ledger fix and a challengeable referee whose decision rules are tested, with
the service opt-in and a two-second proof run as the adopter's first green
check — the tribunal itself remains unplayed live, and the record says so.
