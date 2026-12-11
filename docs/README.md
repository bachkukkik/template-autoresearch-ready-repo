# docs/ — Empirical Status Index

> Funnel stage 6 catalog (see *Document Funnel* in `AGENTS.md`). One row per
> `docs/NN-slug.md`. **Maintained via the `coding-agents-docs-guideline` skill**
> — the same skill invocation that writes or updates a doc updates its row here.
>
> Scope: this file indexes the **empirical layer only**.
> - Intent (`docs/prd/`) is indexed by [PRD.md](../PRD.md#quick-reference) — do
> not duplicate it here.
> - Gaps (`docs/gaps/`) are transient and self-listing — see
> [docs/gaps/README.md](gaps/README.md).
> - Knowledge (`kb/`) has its own llm-wiki catalog — see
> [kb/index.md](../kb/index.md).

## Status Docs

| # | Topic | Verdict | Updated | Covers | PRD | Gaps |
|---|-------|---------|---------|--------|-----|------|
| 26 | [Char-Per-Line Audit](26-char-per-line-audit.md) | works | 2026-11-16 | `scripts/audit-chars.py` (ported byte-identical from upstream `18694c5`, its doc 09), `tests/unit/test_audit_chars.py` (`AC-CHARS-001..006`), the `Prose gates` step in `.github/workflows/ci.yml`; measured 0 of 6,450 lines over 80 columns across 69 files (exit 0), 37 unbreakable link tokens (31 `kb/…` targets, 3 `docs/…` targets, 3 `README.md` URLs) that no wrap can fix; all six ACs pass, `AC-CHARS-001` pinning the 37 as a shrink-only ratchet | [26-char-per-line-audit](prd/26-char-per-line-audit.md) | — |
| 27 | [File-Size Audit](27-file-size-audit.md) | works | 2026-12-11 | `scripts/audit-size.py` (ported from upstream `18694c5`, its doc 10; the cap is the 40 KB default, which CI's `Prose gates` step runs with no flag, and `EXEMPT_PATHS` holds three doctrine classes — `kb/raw/`, `kb/log.md`, `autoresearch/uv.lock`; the frozen contract examples are measured, their largest file being under the cap), `tests/unit/test_audit_size.py` (`AC-SIZE-001..006`); the five files over 40,960 B were split in PRD 33 along their existing seams — test functions moved unchanged, except the one lease rename in AC-URC-022c, and each group's collected count was unchanged by the split — so the whole tree exits 0 with no flag | [27-file-size-audit](prd/27-file-size-audit.md) | `27-file-size-cap-cannot-hold` (archived, resolved 2026-12-11) |
| 28 | [Veteran Layer](28-veteran-layer.md) | works | 2026-11-26 | the 20-row register in [PRD 28](prd/28-veteran-layer.md) (`VD-01..VD-20`: 8 `test:`, 5 `test-partial:`, 7 `declared:`, VD-19 reclassified), `tests/unit/test_veteran_register.py` (`AC-VET-001..006`, `AC-VET-008`, `AC-VET-010` — the reservation: `01`–`49` for the template, an adopter from `50`), the VD-09 `_Verify:` payload checker in `tests/unit/test_verify_payloads.py` (`AC-VET-009`; 25 PRDs, 195 live payloads, 183 naming both a path and an id, 0 findings), the *Layer model* section in `ADOPTING.md`, and the VD-14 skipped-job guard in `scripts/local-ci.sh` proven by a stub `act` in `tests/unit/test_local_ci_guard.py` (`AC-VET-007`); the follow-up run also gave the engine a reader for a referee's `LEG` line (`AC-ENG-001b`), reconciled `ADOPTING.md` steps 2.5/3/5/6 and `README.md` with the code, and archived gap 17; the register failed on its own author while VD-03/VD-04 named a test that did not exist yet, and went green when PRD 29 landed it | [28-veteran-layer](prd/28-veteran-layer.md) | [28-veteran-rules-unenforced](gaps/28-veteran-rules-unenforced.md) |
| 29 | [Hypothesis-Driven Trial](29-hypothesis-trial.md) | works | 2026-11-26 | `autoresearch/engine/autoresearch/claim.py` (159 lines: `parse_claim`, `claim_from_transcript`, three assistant-text shapes, tool payloads ignored, U+2212/U+2013/U+2014 tolerated), `prompt.py` (`CLAIM_INSTRUCTION`, `PromptState.hypotheses`), `decide.py` (`T_QUANTILES_975`, `t_quantile`, `quantile_name`), `config.py`/`cli.py` (`--hypotheses`, `--margin-quantile {z,t}`, recorded only when non-default), `loop.py` (hypothesis object, `sign_match`, atomic `refuted.json` capped at ten distinct texts, crashes never a refutation), `report.py` (`calibration:` line); off path proved byte-identical three ways (untouched `AC-ENG-070..076`, the AC-HYP-001 golden prompt, the `decide.margin` spy in `test_eval_statistics.py` still seeing its old signature); `AC-HYP-001..009` + `AC-HYP-010..013` + `AC-HYP-201` | [29-hypothesis-trial](prd/29-hypothesis-trial.md) | — |
| 30 | [Measurement Coverage](30-measurement-coverage.md) | works | 2026-11-26 | `autoresearch/engine/autoresearch/usage.py` (the one token reader: top-level / `message` / `part` usage, `total_tokens` or input+output, `None` never `0`), `loop.py` (`Progress` clock, `cost` on keep/discard/inconclusive, `attempt` on interrupt and on exception with the phase reached, refusals and wall stops exempt by design), `ledger.py` (`attempt` event type, `ATTEMPT_PHASES`), `report.py` (`## Cost` with `keeps: k / n settled`, `keeps / 100k tokens`, `keeps / hour` and their `n/a` forms, `unsettled: N attempt(s) — the totals above are a lower bound`, empty tsv columns), `scripts/ci_metrics.py` (per-suite JUnit table, `?` on a missing time, exit 2 on a bad file); AC-MCV-005 proves a cost cannot move a verdict, delta, margin, spread or guard; `AC-MCV-001..005`, `AC-MCV-010..013`, `AC-MCV-020..024`, `AC-MCV-201` | [30-measurement-coverage](prd/30-measurement-coverage.md) | — |
| 31 | [CS-Style Arena Reference Game](31-cs-arena-reference-game.md) | works | 2026-11-27 | `autoresearch/contract/examples/arena/` (`rules.py` — pure economy, seats, settlement, equilibrium, seal; `play.py` — `replay` and `settle`, the only filesystem writer; `README.md` — rules table, live recipe, CAN/CANNOT and the nonsense list), the two presets (`PORTABLE` replayed, `LEAGUE_S38` unit-tested only), the counterparts `ex1-music-abc-cs` (loss bonus, buy, landing, void) and `ex2-iris-knn-cs` (fallback, clamp, exact tie to the opener, unreached equilibrium) replaying byte-identical to their vendored `scoreboard.json`/`scoreboard.md`, `ex3-hotpath-speedup-cs` (attack gate-rejected at exit 2 with `gate_ok: False`, audit round settled, no timing value read), `tests/unit/test_arena_rules.py` (`AC-ARN-001..019`), `tests/unit/test_arena_examples.py` (`AC-ARN-020..032`), `tests/integration/test_arena_ex3.py` (`AC-ARN-201..203`); one real defect found and fixed — `play.py:327` records the landed text, without which an audit could never fire | [31-cs-arena-reference-game](prd/31-cs-arena-reference-game.md) | `31-game-layer-shipped-as-example.md` (archived, resolved 2026-11-27) |
| 32 | [Launchpad Realignment](32-launchpad-realignment.md) | works | 2026-12-11 | kb re-grounded against upstream `karpathy/autoresearch` @ `228791fb499a` (two misquotes corrected, `agenthub` recorded) and the downstream harvest @ `b91b2bb`; `autoresearch/engine/autoresearch/ledger.py` replay re-derives margin and metric from the event's own `values` and `margin_quantile`, validates cost, fails a NaN ledger with exit 3 (closes #63); arena `chain.py` + `tribunal.py` with two scripted ex2 cases and a rebuild-from-source `chain --check`; the REST/MCP service opt-in (`SERVICE_ENABLED`, `importorskip`, workloads from `autoresearch/targets/*.json`); the proof run `tests/integration/test_launchpad_proof.py`; `AC-LPD-001..055`, `AC-LPD-201..204`, `AC-TPR-017`; tribunal never played live | [32-launchpad-realignment](prd/32-launchpad-realignment.md) | `32-replay-trusts-recorded-margin.md` (archived; three resolved 2026-12-11) |
| 33 | [Issue Sweep](33-issue-sweep.md) | works | 2026-12-11 | Dependabot docker directory; PR-Agent `v0.51.0` (supersedes #72); `TEMPLATE_PRD_NUMBERS` in `tests/unit/test_veteran_register.py` (#69); optional `program_sha256` in provenance (#71, `tests/unit/test_sweep_program_hash.py`); installed prompt + target keys and fail-closed `pre_fire_cmd` (#73, #70, `tests/unit/test_supervisor_launch.py`); `autoresearch/supervisor/lease.py` (#76); `PROSE_GATES_ENABLED` opt-out (#74); 40 KB size policy met by splitting `loop.py`, three test modules and `PRD.md`'s history (#64); `AGENTS.md` 19,493 → 16,848 chars (#75, AC-SWP-070); #77 closed on 12 downstream contest artefacts, all `cases: 0` | [33-issue-sweep](prd/33-issue-sweep.md) | — |
| 25 | [Unattended Loop Recipe](25-unattended-loop-recipe.md) | works | 2026-12-11 | PRD 21's pending record, written by PRD 33: `autoresearch/supervisor/overnight/` installed into a temporary profile root (dry-run writes nothing; install `created` then `edited`, one job), the installed launcher's `--dry-run`, and the lane lease held across two claims (second refused exit 1, stranger release refused, dead group freed); no live scheduler fire yet | [21-unattended-loop-recipe](prd/21-unattended-loop-recipe.md) | — |
| 21 | [Agent Evals](21-agent-evals.md) | works | 2026-11-16 | The engine's evaluation layer in `autoresearch/engine/autoresearch/{measure,decide,ledger,loop,cli,prompt,config}.py`: `Measurement` dispersion (`repeats`/`spread`/`honest`, derived in `__post_init__`), `standard_error_of_difference()` with `MEDIAN_CONSISTENCY = 1.2533`, `margin()` = `max(floor, 1.96 × SE)` and `decide_with_margin()` with the third `inconclusive` verdict, `DEFAULT_REPEATS = 3`, six-field `provenance` on every keep/discard (with the `--model` userinfo refusal and the opt-in `status --require-provenance` gate), replay re-checking the recorded `margin`, the salvage and wall-reservation behaviour it shares with PRD 17 (`AC-ENG-082..082e`, `083..083d`); `tests/unit/test_eval_statistics.py` (`AC-EVL-001..004`), `tests/unit/test_eval_provenance.py` (`AC-EVL-006..007`), `tests/unit/test_engine_ledger.py` (`AC-EVL-005`), `tests/integration/test_eval_loop_stats.py` (`AC-EVL-202`), `tests/unit/test_engine_loop.py` (`AC-ENG-050..059`, `082..082e`, `083..083d`), `tests/integration/test_objective_record_replay.py` (`AC-OBJ-201`, `AC-REC-201`); `scripts/legacy_grid.py` (the tracked brute force the record quotes) | [20-agent-evals](prd/20-agent-evals.md) | — |
| 24 | [Autoresearch as a Service](24-autoresearch-as-a-service.md) | works | 2026-11-10 | `autoresearch/pyproject.toml` + one `uv.lock` (one distribution: the stdlib `autoresearch` engine + `autoresearch_service` behind the `service` extra), `autoresearch/service/autoresearch_service/{policy,jobs,workloads,workspace,main}.py` (`run_start`/`run_status`/`run_report`/`run_cancel`/`doctor` dual-registered on `/api/v1/runs*` and as MCP tools at `/mcp`; `research_*` served by one engine baseline measurement of the bundled `contract` workload), the `RESEARCH_ALLOWED_AGENTS` allowlist (`replay` default, `command` refused), `.agents/commands/ar-{init,run,status,report}.md` + `.agents/skills/autoresearch-engine/SKILL.md`, `tests/unit/test_service_{layout,engine,readme}.py` (`AC-SVC-*`), `tests/unit/test_harness_neutrality.py` (`AC-HRN-019..020`) | [24-autoresearch-as-a-service](prd/24-autoresearch-as-a-service.md) | `24-three-loops-one-name.md` (archived, resolved 2026-11-10) |
| 19 | [PR-Agent Live Adoption](19-pr-agent-live-adoption.md) | works | 2026-11-04 | `.github/workflows/pr-agent.yml` (opt-in gate), repo variables/secrets (`PR_AGENT_ENABLED`, `OPENAI_BASE_URL`, `OPENAI_DEFAULT_MODEL`, `OPENAI_API_KEY`), `.pr_agent.toml` (`custom_model_max_tokens`, `fallback_models`), `tests/unit/test_pr_agent_adoption.py` (`AC-PRA-001..009`); live cycle verified on PR #40 (job green 49 s, reviewer-guide + suggestions comments) | [18-pr-agent-adoption](prd/18-pr-agent-adoption.md) | — |
| 18 | [Root Layout Refactor](18-root-layout-refactor.md) | works | 2026-11-04 | Root `contract/` + `engine/` grouped under `autoresearch/`; root `data/` folded into `service/data/`; `ops/` retired (`AC-OPS-001..010`, `tests/unit/test_ops_sync.py`, `ops-drift` job); tracked roots 14 → 11 (`AC-FUN-002`, `DOCTRINE_ROOTS`, README tree, `scripts/verify-clone.sh`) | — (layout change; intent recorded in the [PRD.md](../PRD.md) 2.3.0 changelog row) | — |
| 17 | [Autoresearch Engine](17-autoresearch-engine.md) | works | 2026-10-28 | `autoresearch/engine/` (init/run/status/report/doctor; script-owned keep/revert; verify/guard/scope/protected; noise floor; bounded stops; `--dry-run`; `--record`/replay; adapters for Hermes, Claude Code, opencode, DeepSeek Harness; `AC-ENG-*`), `autoresearch/contract/examples/ex5-real-oss-speedup/` (NLTK 3.9.1 `distance.py`, four-stage isolated guard; `AC-EXA-040..050`), `tests/unit/test_engine_*.py`, `tests/integration/test_engine_loop.py` | [17-autoresearch-engine](prd/17-autoresearch-engine.md) | `17-loop-cannot-target-real-code.md` (archived, resolved 2026-11-26) |
| 16 | [Quality Controls](16-quality-controls.md) | works | 2026-10-16 | `.github/workflows/{ci,sources-readonly}.yml` hardened (top-level `permissions: {}` + per-job `contents: read`, SHA-pinned actions, `persist-credentials: false`), the `qc-gate` aggregate + `zizmor` jobs, `SECURITY.md`, `.github/CODEOWNERS`, `.github/dependabot.yml`, `.github/pull_request_template.md`, `tests/unit/test_quality_controls.py` (`AC-QC-001..012`) | [16-quality-controls](prd/16-quality-controls.md) | `16-quality-controls-not-adopted.md` (archived) |
| 15 | [STE-style Audit](15-ste-audit.md) | works | 2026-10-03 | `scripts/audit-ste.py`, `tests/unit/test_ste_audit.py`, `docs/prd/15-ste-audit.md` | [15-ste-audit](prd/15-ste-audit.md) | — |
| 14 | [gen-env Script](14-gen-env-script.md) | works | 2026-10-03 | `scripts/gen-env.py`, `tests/unit/test_gen_env.py`, `.env.example` | [14-gen-env-script](prd/14-gen-env-script.md) | — |
| 13 | [Output-Medium Doctrine](13-output-medium-doctrine.md) | works | 2026-10-03 | `AGENTS.md` §7, `docs/prd/13-output-medium-doctrine.md`, `kb/{raw/articles,concepts}/`, `tests/unit/test_{output_medium_doctrine,agents_md_budget}.py` | [13-output-medium-doctrine](prd/13-output-medium-doctrine.md) | — |
| 12 | [Service Runtime State](12-service-runtime-state.md) | works | 2026-11-15 | `autoresearch/service/data/` (gitkeep placeholder; `service/data/*` + un-ignore rule at `.gitignore:49-50`), service-root path resolution (`_service_path`, AC-SVC-006), the `service-data:/app/data` named volume (AC-SVC-008), startup recovery (`recover_interrupted_jobs`, AC-SVC-007), the 453-workspace purge (13 MB, Sep 5–21 scan; commit `7c5613a` records only the placeholders), the retired root-`data/` declaration (`ci.yml` DOCTRINE_ROOTS + `tests/unit/test_funnel_structure.py` REQUIRED_DIRS + `README.md` tree), the test-refill hazard and TTL-sweeper upgrade path | [05-mcp-rest-service](prd/05-mcp-rest-service.md) — the service owns the root; no PRD of its own | — |
| 11 | [Worked Example Pipelines](11-worked-example-pipelines.md) | works | 2026-10-17 | `autoresearch/contract/examples/` (ex1-music-abc val_bpb −42.1%, ex2-iris-knn accuracy 0.933→1.000 higher-is-better, ex3-hotpath-speedup 8.41× under an exact-output gate with a rejected `attack:` row, **ex4-llm-repo-speedup — the one LIVE LLM run**: a live model edits a small repo, the budget binds, `--replay` runs offline), vendored `results.tsv` ledgers + verbatim git histories, `dashboard.html`, loop-mechanics calibration lessons, `tests/unit/test_examples_ex4.py` (`AC-EXA-011..030`) | [11-worked-examples](prd/11-worked-examples.md) — the example PRD; [02-autoresearch-contract](prd/02-autoresearch-contract.md) — the contract they instantiate | — |
| 10 | [Methodology Registration](10-methodology-registration.md) | works | 2026-09-26 | `kb/raw/articles/2026-09-26-autoresearch-methodology-registration.md` (deep research: karpathy upstream + a private commerce-pipeline instance), 5 new `kb/concepts/` pages + 2 updates (index 21→26), `.agents/skills/autoresearch-methodology/`, the body.strip() sha256 stamp drift (4813d98 → 80b78b2) | [04-examples-corpus](prd/04-examples-corpus.md) — extends the KB corpus | — |
| 05 | [MCP REST Service](05-mcp-rest-service.md) | works | 2026-09-18 | `autoresearch/service/`, `docker-compose.yml`, `tests/{unit,integration,e2e}`, `.github/workflows/` | [05-mcp-rest-service](prd/05-mcp-rest-service.md) | — (resolved; archived 2026-09-18) |
| 06 | [Concurrent Multi-Topic Service](06-multi-topic-concurrency.md) | works | 2026-09-18 | `autoresearch/service/autoresearch_service/{workspace,runner,main}.py`, `autoresearch/contract/` (consumed by the service), `tests/unit/test_{workspace,service_readme}.py`, `tests/integration/test_multi_topic.py`, `tests/e2e/service.bats`, `autoresearch/service/README.md` | [06-multi-topic-concurrent-service](prd/06-multi-topic-concurrent-service.md) | — (resolved; archived 2026-09-18) |
| 02 | [Autoresearch Template Contract](02-autoresearch-contract.md) | works | 2026-09-18 | `autoresearch/contract/program.md`, `autoresearch/contract/prepare.py`, `autoresearch/contract/train.py`, `results.tsv`, `tests/unit/test_{program_md,prepare_py,train_loop,val_bpb,domain_hooks}.py` | [02-autoresearch-contract](prd/02-autoresearch-contract.md) | — (resolved; archived 2026-09-18) |
| 03 | [Funnel & KB Governance](03-funnel-kb-governance.md) | works | 2026-09-18 | `AGENTS.md`, `PRD.md`, `kb/`, `docs/gaps/`, `tests/unit/test_{funnel_structure,kb_layout,gaps_lifecycle}.py`, `.github/workflows/{ci,sources-readonly}.yml` | [03-funnel-kb-governance](prd/03-funnel-kb-governance.md) | — (resolved; archived 2026-09-18) |
| 04 | [Examples Corpus](04-examples-corpus.md) | works | 2026-09-18 | `kb/raw/` (15 sources), `kb/{concepts,entities,comparisons}/` (21 pages), `tests/unit/test_{corpus_integrity,kb_synthesis}.py` | [04-examples-corpus](prd/04-examples-corpus.md) | — (resolved; archived 2026-09-18) |
| 07 | [CodeGraph Adoption](07-codegraph-adoption.md) | partial | 2026-10-17 | `AGENTS.md` (`## codegraph`), `.gitignore`'s wholesale `.codegraph/` rule (nothing under it tracked), `tests/unit/test_codegraph_adoption.py` (AC-CG-001..006), `tests/integration/test_codegraph_live.py` (AC-CG-201..202, opt-in — skips without the binary), `kb/raw/articles/codegraph-mcp-code-intelligence.md`, `kb/{concepts/agent-code-graph-search,entities/codegraph,comparisons/codegraph-vs-graphify}.md` | [07-codegraph-adoption](prd/07-codegraph-adoption.md) | — (resolved; archived 2026-09-19) |
| 08 | [Adoption Readiness](08-adoption-readiness.md) | works | 2026-11-04 | `ADOPTING.md`, `scripts/verify-clone.sh`, `tests/unit/test_{verify_clone,docs_template,harness_neutrality,funnel_structure,gaps_lifecycle,corpus_integrity}.py`, `.github/workflows/ci.yml` (`integration` junit guard, `doctrine` tracked-root coverage), `tests/conftest.py`, the 03/07 gap closures in git history; `tests/unit/test_ops_sync.py` (retired 2026-11-04), like the `ops/` home, `AC-OPS-001..010` and the `ops-drift` job | [08-adoption-readiness](prd/08-adoption-readiness.md) | — (resolved; archived 2026-09-19) |
| 09 | [AGENTS.md Context Budget](09-agents-md-context-budget.md) | partial | 2026-10-16 | `AGENTS.md` (19,482 chars / 19,774 bytes after the round-4 lifecycle restructure; 518 chars of headroom), `tests/unit/test_agents_md_{budget,lifecycle}.py` (AC-CTX-001..004, AC-LC-001..003), the instruction-entry symlinks `CLAUDE.md`, `.github/copilot-instructions.md` + `GEMINI.md`, and the recomputed guard expectations in `tests/unit/test_{harness_neutrality,codegraph_adoption}.py` | [03-funnel-kb-governance](prd/03-funnel-kb-governance.md) — the PRD that owns the `AGENTS.md` doctrine; `09` files no PRD of its own | — (no gap filed; the trim's limits are recorded in the doc's *What Fails*) |

Rows 02–06 were re-verified 2026-09-18 in one pass:
`bash tests/run.sh --with-e2e` → `RESULT: PASSED` (135 unit + 16 integration + 4
e2e at the time of writing; count of record per run) and all four local `act`
jobs (`unit`, `integration`, `secret-scan`, `doctrine`) report `Job succeeded`.
The `AC-TPL-*`/`AC-FUN-*`/`AC-EXC-*` unit tests are green (31 tests; full unit
tier 68 — see each doc's *Verification*). Row 07 was verified 2026-09-19 against
the CodeGraph CLI + MCP surfaces on this machine and re-verified 2026-10-17
(`.codegraph/` is ignored wholesale like upstream; SC4/SC5 now carry opt-in
integration tests) — see its *Verification*. Row 08 was re-verified 2026-09-19
on closure of its three recorded failures: `bash tests/run.sh` →
`RESULT: PASSED` (135 unit + 16 integration; the e2e tier needs a container)
with `bash scripts/verify-clone.sh` → `RESULT: PASSED — 34 check(s) passed`, and
the `ops-drift` job green end to end under `act` in both modes — that job was
retired 2026-11-04 with `ops/`; see its *Verification*.

Row 24 (renumbered from 20 on 2026-11-15 — downstream numbering wins) was
verified 2026-11-10 on `feat/autoresearch-as-a-service`:
`python3 -m pytest tests/unit -q` → 353 passed,
`python3 -m pytest tests/integration -q` → 26 passed,
`bash scripts/verify-clone.sh` → `RESULT: PASSED — 33 check(s) passed`,
`docker compose build` green, and one temp container exercised all four surfaces
(see its *Verification*).

Row 21 (agent evals) was verified 2026-11-16 on `docs/agent-evals-record` at
`bf33243`: `python3 -m pytest tests/unit -q` → 584 passed, `bash tests/run.sh` →
`RESULT: PASSED` (584 unit + 45 integration; e2e skipped), and every SC was
re-verified against a throwaway checkout at `--repeats 3/1` — a 2.0 improvement
recorded `inconclusive` against a 2.0057 margin, a 4.0 improvement kept with its
dispersion, provenance and null cost fields, a salvaged dead-agent keep, a
`--max-wall 2000` refusal at exit 2, the tracked `scripts/legacy_grid.py` grid
(3,584 one-repeat points, 0 keep mismatches, plus a 13,824-pair honest sweep at
0 keeps the legacy rule would have refused), and a pre-port ledger that replays
valid. See its *Verification*.

`09` is `partial`, not `works`: the file is delivered whole under the cap, but
this repo cannot preserve its contract regions byte-for-byte (the four protected
regions total 19,791 chars against a 19,500-char working budget), nothing guards
those regions byte-for-byte, the tripwire asserts the 20,000-char flat floor (a
lower host-pinned `context_file_max_chars` is invisible to it), and the
remaining headroom is 536 chars (2026-10-16 measurement; re-measure per run)
(2.7%). `09` files no `docs/prd/` PRD: the `AGENTS.md` doctrine it reports on is
owned by `03`, and the guard expectations it recomputed live in `tests/unit/`.

`01` is an intentional gap: the scaffold's CI-gate SCs are verified in `03`, and
its service SCs in `05`/`06` — see
[docs/prd/01-template-scaffold-ci.md](prd/01-template-scaffold-ci.md).

Resolved gaps leave their directory: their files move to the local, untracked
`docs/gaps/_archive/` (only `.gitkeep` is tracked) by the lifecycle stated in
[docs/gaps/README.md](gaps/README.md) (*Lifecycle* — the single statement of
it); the `Gaps` column records where one closed and the PR that resolved it.
`NN` is never reused, and history (`git log --all -- docs/gaps/`) is the record
— no tombstone file is needed.

**Verdict vocabulary** — copy the net verdict from the doc's own *Verdict*
section:

| Verdict | Meaning |
|---------|---------|
| `works` | Verified end to end; no known failures |
| `partial` | Some paths verified, some fail — *What Fails* section is non-empty |
| `broken` | Primary path fails; do not build on it until resolved |
| `stale` | Last verification predates a change to the code it covers — re-verify before citing |
| `retired` | A mechanism withdrawn by decision whose code no longer exists — read for the decision record and its replacement, not to re-verify |

**Retirement lifecycle.** A retirement KEEPS the doc and its row here — the row
is the decision record. If the mechanism is later re-instated, keep the
retirement record and add the new decision on top: the history is the point.

## Rules

1. **Every `docs/NN-*.md` has exactly one row.** A doc with no row is invisible
to the next agent; a row with no doc is a lie. Both are defects.
2. **`NN` is unique and shared across the funnel.** `docs/NN-slug.md`,
`docs/prd/NN-*.md`, and `docs/gaps/NN-*.md` reuse the same number for the
same topic, so an agent can walk intent → gap → reality by number alone.
Numbers are never reused: a retired or withdrawn `NN` is checked against
history (`git log --all -- docs/gaps/`) rather than returned to circulation;
no tombstone file is kept. **Amendment:** a
downstream-pinned stage-6 number wins when a downstream doc number for the
same topic is already canonical — `docs/21` is the agent-evals record whose
PRD is `20`, because vanilla-open-design's doc 21 is that record; `docs/20`
was free here and consistency with downstream was chosen over a gap-free
numbering run. Same precedent as `09` → PRD 03 and `12` → PRD 05, which also
carry a doc number their PRD does not.
3. **`Updated` is the last *verification* date**, not the last text edit.
Editing prose does not refresh it; re-running the verification commands does.
4. **A `stale`, `broken` or `retired` verdict is a required read** before
touching the code it covers — that is the point of this file.
5. **A PRD whose stage-6 doc is not yet written carries the pending note in
`PRD.md` only — no placeholder row here.** The index lists docs that exist; a
row for a doc that does not is the same lie as a doc with no row (rule 1).
