# template-autoresearch-ready-repo

> Template for **autonomous research** (Karpathy-style autoresearch: one
> human-edited `program.md`, one agent-edited artifact, one immutable evaluator,
> fixed time budget, keep/discard loop) built on the
> [bachkukkik/template-agentic-ready-repo](https://github.com/bachkukkik/template-agentic-ready-repo)
> doctrine — document funnel, harness adapter, PRD→SC→test→CI.

> **Adopting this for your own project?** [`ADOPTING.md`](ADOPTING.md) is the
> onboarding guide — clone → verify → keep/replace/delete → wire your harness.
> `AGENTS.md` stays the canonical rule set it points back at.

## Document Funnel

Every piece of writing in this repo has exactly one home. Writing flows one
direction only — full rules in
[AGENTS.md](AGENTS.md#document-funnel-mandatory--every-harness-every-agent).

```
user prompt (any harness)
   ▼
scratchpads/          playground, notes, memos          gitignored, deletable
   ▼
kb/raw/               immutable sources, any format     add-only, never edited
   ▼  llm-wiki ./kb/
kb/                   confirmed knowledge               written ONLY by llm-wiki
   ▼
PRD.md + docs/prd/    intent, grounded in kb/           pm skills
   ▼
docs/gaps/            kb ↔ prd, prd ↔ code divergence   transient, must resolve
   ▼
docs/NN-slug.md       what actually works / fails       coding-agents-docs-guideline ONLY
   ▼
GitHub issues         everything else
```

A new `.md` that fits none of these stages is a defect — file an issue instead.
`kb/` follows the [`llm-wiki` spec](.agents/skills/llm-wiki/SKILL.md) strictly —
the stage-3 gate travels with the repo, vendored (MIT) from
[`NousResearch/hermes-agent`](https://github.com/NousResearch/hermes-agent/blob/main/skills/research/llm-wiki/SKILL.md);
unused KB material is archived to `kb/_archive/`, never deleted. The add-only
rule for `kb/raw/` is enforced in CI by
[`sources-readonly.yml`](.github/workflows/sources-readonly.yml), not just by
instruction.

## Knowledge Base — what is in `kb/` now

Each `kb/raw/` file names its sources in its frontmatter. A 2026-09-04
deep-research run on the autoresearch pattern seeded the corpus; later ingests
were added since (the dated record is `kb/log.md`). Today `kb/raw/` holds 32
sources — 12 transcripts and 20 articles; `papers/` and `assets/` ship empty.

| Layer | Content |
|-------|---------|
| `kb/raw/transcripts/` | 12 YouTube transcripts — tutorial, domain adaptations (music, D&D, code), local-LLM bake-off, Claude Code integration, skill self-improvement, playlist series, and the 2026-11-11 `all-code-is-slop-except-mine` talk |
| `kb/raw/articles/` | 20 articles — upstream `program.md` (verbatim), the research conclusions, the code-capture series (target profile, objective and run records, command registry, process scan, veteran decisions) and the output-medium / Karpathy-guidelines sources |
| `kb/concepts/`, `kb/entities/`, `kb/comparisons/` | synthesized pages — [[autoresearch-contract]], [[val-bpb-metric]], [[fixed-time-budget]], [[evaluator-legitimacy]], [[document-funnel-doctrine]], [[domain-adaptation]], [[problem-selection]], [[skill-self-improvement]], [[karpathy-autoresearch]], [[template-agentic-ready-repo]], plus the ecosystem/platform/agent comparisons |

Query the KB via `kb/index.md`; run `llm-wiki ./kb/` after any `kb/raw/` change.

## Quick Start

Research runs **in the repo**, the way upstream runs it: a coding agent edits
the one file in scope, `program.md` is the standing instruction it is pointed
at, and the evaluator decides keep/discard. No service and no container sit in
that path — below the loop, the service is an optional layer (see
*Optional: service layer*).

### 1. Prove the clone

```bash
# Clone (the harness entry points are symlinks — see ADOPTING.md step 1)
git clone <repo-url>
cd template-autoresearch-ready-repo
git config core.symlinks true

# Read-only health check — one PASS/FAIL line per check
bash scripts/verify-clone.sh

# The first green run, in one command: a throwaway repo is initialised, run
# and kept; its ledger replays clean; a forged margin is refused. No service.
python3 -m pytest tests/integration/test_launchpad_proof.py
```

### 2. Drive your own repo

Run these **inside your repo**, with git initialised: the engine resolves the
git toplevel and measures that checkout. You supply three pieces — a metric
command that prints one `METRIC <name>=<value>` line, a guard that exits 0 when
a candidate may win, and the path(s) the agent may edit.

```bash
# This template's engine wrapper. `--help` on any verb lists its real flags.
ENGINE="$HOME/template-autoresearch-ready-repo/autoresearch/engine/bin/autoresearch"

# Initialise once: what is measured, what gates it, what may change.
"$ENGINE" init \
  --verify 'python3 score.py' --guard 'python3 guard.py' \
  --metric-name value --direction lower --scope src

"$ENGINE" doctor                      # the harness binaries a round may seat
"$ENGINE" run --agent claude --max-iterations 3
"$ENGINE" status                      # re-derives every keep; exit 0 is clean
```

`--agent` names the seat: `claude`, `opencode`, `hermes`, `dsh`, `command`
(any CLI, via `--agent-cmd '<cmd> {repo}'`) or `replay` (a fixed JSONL take,
via `--replay records.jsonl` — no model, no network). Every path token your
verify or guard names is protected, so a round cannot win by editing its own
scorer: here `score.py` and `guard.py` are untouchable, `src/` is the scope.

### 3. Point your agent at `program.md`

`program.md` is the human-edited half of the loop: what the artifact is, what
the metric means, what a candidate may not do. Hand it to your coding agent as
the standing instruction for one round; the agent proposes, the evaluator
scores, and the ledger records both decisions.

### Repo gates and tooling

```bash
# Run tests (unit + integration — the core tiers need no service deps;
# --with-e2e adds the container tier, which needs the service layer running)
bash tests/run.sh

# Local CI (pre-PR) — the command and its safety rules have ONE home: AGENTS.md §6.
# Never `act push` unqualified on a host running this compose project live.
bash scripts/local-ci.sh                 # the five pre-PR jobs, one act run per job
bash scripts/local-ci.sh unit doctrine   # a named subset; `e2e` is refused on purpose

# Graph search for coding agents (optional but recommended) — see AGENTS.md §codegraph
npm i -g @colbymchenry/codegraph
codegraph install   # wires your agent's MCP config (hermes/opencode/claude/... auto-detected)
codegraph init      # one-time per clone: builds .codegraph/ (gitignored)

# Regenerate .env from .env.example (comments preserved) — see docs/14-gen-env-script.md
python3 scripts/gen-env.py --fresh      # byte-identical copy for a new deployment
python3 scripts/gen-env.py --update     # .env.new carrying this deployment's values

# STE-style prose audit (the output-medium doctrine's rung-1 gate) — docs/15-ste-audit.md
python3 scripts/audit-ste.py            # default: docs/*.md + README.md, 80% threshold

# Potato-pyramid gate (3 deterministic foundations) — PRD 16, AC-PYR-001..007
python3 scripts/audit_pyramid.py        # codebase constraints + comment budget + test linkage
```

### Optional: service layer

The REST + streamable-HTTP MCP service (`autoresearch/service/`, PRD 05/06/24)
is an **opt-in layer** over the engine — nothing above needs it. Install its
dependencies (`pip install -r tests/requirements-service.txt`, or
`uv sync --extra service` in `autoresearch/`), then start it:

```bash
docker compose up -d
```

The service's tests `importorskip` those deps, so a core-only install gets
skips, not reds. CI gates on it only when the repository variable
`SERVICE_ENABLED=true` is set (Settings → Variables) — this repo sets it, a
fresh adopter's starts off. Runbook: `autoresearch/service/README.md`.

### Gates — pyramid, then prose

```bash
python3 scripts/audit_pyramid.py   # 3 deterministic foundations
python3 scripts/audit-chars.py     # 80 columns, strict
python3 scripts/audit-size.py      # 40 KB per file — the script default
```

CI runs the same three as two steps: `Pyramid gate` (always) and `Prose gates`
(both prose audits), so a wrap-able line or an over-cap file fails the job
without waiting on pytest.

`audit-chars.py` measures prose in `docs/`, `README.md` and `AGENTS.md`, and
exits 1 on any line over 80 characters; `--advisory` prints the same report and
exits 0 — a staged-adoption aid, never a CI setting.

`audit-size.py` caps each tracked file at 40 KB (40,960 bytes) — the script's
default, which CI runs with no flag. Three classes are exempt by policy, not
size — `kb/raw/` (append-or-archive), `kb/log.md` (append-only) and
`autoresearch/uv.lock` (generated); the frozen contract examples are measured,
since their largest file is under the cap. → `docs/prd/27-file-size-audit.md`

Both prose audits are opt-out: set the repository variable
`PROSE_GATES_ENABLED=false` (Settings → Variables) and CI skips them while the
pyramid gate and every synthetic audit test still run.

## Repo Commands — one catalog, one way in

Every user-facing command is declared once in
[`autoresearch/commands/registry.py`](autoresearch/commands/registry.py) — a
name, a one-line help, a typed argument schema, what it costs and the argv that
reaches the real tool — and the CLI, its `--help` and the catalog are generated
from those declarations:

```bash
./autoresearch/bin/autoresearch commands list            # the catalog: surfaces, cost flags, help
./autoresearch/bin/autoresearch commands describe engine run
./autoresearch/bin/autoresearch engine status --help     # generated from the schema
./autoresearch/bin/autoresearch engine run --agent replay \
  --replay .autoresearch/replay.jsonl --max-iterations 3
./autoresearch/bin/autoresearch engine doctor            # the engine's own CLI, passed through
```

Four groups: `engine`
(init/run/status/report/doctor/objective-validate/objective-resolve), `target`
(profile/import), `supervisor` (render/install/status/pause/resume) and
`commands` (list/describe). `autoresearch engine <args…>` is the engine's CLI
unchanged, for anything the declared verbs do not cover.

A command that mutates state, executes the target's code or reads the host is
**CLI/agent only**: this cycle generates no REST or MCP surface, and the catalog
states the cost rather than implying a reachability. A target is a declared
profile name, never a path. The rule behind the catalog — *every request is a
repo command* — is `AGENTS.md` standing order 8, the procedure is
[`.agents/skills/repo-commands/SKILL.md`](.agents/skills/repo-commands/SKILL.md),
and an entry point with no command fails `tests/unit/test_commands_rule.py`.
Intent: [docs/prd/23-command-registry.md](docs/prd/23-command-registry.md).

## PR-Agent (optional but dormant) — see AGENTS.md §pr-agent

[PR-Agent](https://github.com/The-PR-Agent/pr-agent) (MIT) is an AI reviewer
that posts `/review`, `/describe` and `/improve` comments on a PR. It is **off
until you opt in**: set the repository variable `PR_AGENT_ENABLED=true` and the
secret `OPENAI_API_KEY`; optionally set the variables `OPENAI_BASE_URL` (any
OpenAI-compatible endpoint — LiteLLM gateway, cloud API, local vLLM) and
`OPENAI_DEFAULT_MODEL`. The same names live in `.env.example`, so a locally
filled `.env` lets the CLI (`pip install "pr-agent[github]"`) review your branch
before the PR. Per-repo tuning is `.pr_agent.toml`; intent and success criteria
are in [docs/prd/18-pr-agent-adoption.md](docs/prd/18-pr-agent-adoption.md).
Fork PRs receive no secrets on `pull_request`, so the reviewer does not run on
forks.

## Repository Structure

```
.
├── AGENTS.md              # Agent instructions (read first) — CANONICAL
├── ADOPTING.md            # How to adopt this template for a new project
├── CLAUDE.md              # symlink → AGENTS.md
├── GEMINI.md              # symlink → AGENTS.md (Gemini CLI's default context file)
├── .gitattributes         # Merge drivers + line-ending policy (graphify; see AGENTS.md)
├── autoresearch/           # Autoresearch loop — CANONICAL, one pyproject + one uv.lock
│   ├── pyproject.toml     # one distribution: `autoresearch` (engine) + `autoresearch_service`
│   ├── uv.lock            # one lock for both packages
│   ├── bin/               # `autoresearch` — the one command surface: `<group> <verb>` (PRD-23)
│   ├── commands/          # the registry: every command declared once — help, schema, cost, argv (PRD-23)
│   ├── contract/          # the contract: program.md / prepare.py / train.py + examples/
│   ├── engine/            # generic harness-pluggable loop engine (PRD-17)
│   ├── objective/         # the tracked objective record: legs, weights, rotation (PRD-22)
│   ├── supervisor/        # the unattended-loop recipe: installer, guards, one scheduler binding (PRD-21)
│   ├── target/            # target-profile contract: relativity split + evaluator guard (PRD-22)
│   ├── targets/           # declared target profiles, one `<name>.json` each (PRD-22)
│   └── service/           # OPTIONAL REST + streamable-HTTP MCP service (PRD-05/06)
│       └── data/          # Service runtime state — gitignored except .gitkeep
│                          #   (jobs.db + per-job workspaces/ are created at runtime)
├── .agents/               # Repo-scoped agent assets — CANONICAL
│   ├── skills/            # Skills pinned here: root-cause, llm-wiki, coding-agents-docs-guideline, autoresearch, autoresearch-engine, repo-commands
│   └── commands/          # /ar-init, /ar-run, /ar-status, /ar-report — the engine's slash commands
├── .claude/               # skills, plugins, commands → symlinks into ../.agents/
│   └── agents/            # investigator.md — root-cause gate as a sub-agent
├── .opencode/             # opencode's command dir — commands → symlink into ../.agents/commands
├── PRD.md                 # Master PRD → topic PRDs in docs/prd/
├── README.md              # This file
├── .env.example           # Environment variable template
├── .gitignore             # Standard ignores for agentic repos
├── .credentials/          # Key files the runtime reads from disk — gitignored
│                          #   `.credentials/example.json.example` ships in a fresh clone
├── docker-compose.yml     # Service orchestration — builds from ./autoresearch
├── kb/                    # Knowledge base — llm-wiki layout, populated
│   ├── SCHEMA.md          # KB domain + conventions + tag taxonomy
│   ├── index.md           # Page catalog (llm-wiki-maintained)
│   ├── log.md             # Append-only action record
│   ├── raw/               # Immutable sources: articles/ transcripts/ assets/
│   ├── concepts/          # Autoresearch contract, metrics, budgets, doctrine…
│   ├── entities/          # karpathy-autoresearch, template-agentic-ready-repo
│   ├── comparisons/       # Systems landscape, platform forks, LLM controllers
│   ├── queries/           # Filed query results
│   └── _archive/          # Superseded material (never deleted)
├── docs/                  # Three doc layers — intent, gaps, verified reality
├── scripts/               # Repo helpers: verify-clone.sh, gen-env.py, audit-ste.py, audit_pyramid.py, legacy_grid.py, local-ci.sh
├── tests/                 # Three-tier test suite — each tier has a runner AND a CI job
├── scratchpads/           # Agent scratch space (gitignored)
└── .github/
    ├── copilot-instructions.md  # symlink → ../AGENTS.md
    └── workflows/         # ci.yml + sources-readonly.yml
```

### Three things named `autoresearch`

The name appears three times for three different things. Nothing is renamed —
this table is the map.

| Path | What it is | How you run it |
|---|---|---|
| `autoresearch/` | The research folder: `contract/`, `engine/`, `objective/`, `supervisor/`, `target/`, `targets/`, `commands/`, `service/`. Stdlib logic plus one image. | read it, or call the command CLI |
| `autoresearch/bin/autoresearch` | **The command CLI** — every user-facing command as `autoresearch <group> <verb>` (PRD 23), loaded from the one registry by absolute path. | `autoresearch/bin/autoresearch commands list` |
| `autoresearch/engine/autoresearch` | **The loop engine's Python package** (PRD 17), imported as `autoresearch`; `autoresearch/engine/bin/autoresearch` is **the research-loop runner** — `init` → `run` → `status` → `report`. | `autoresearch/engine/bin/autoresearch --help`; see `autoresearch/engine/README.md` § *Commands* |
| `autoresearch/service/` | The **optional** network layer: FastAPI REST + MCP over the engine (PRD 05/06/24), its own extra and base image. Nothing in the loop needs it. | `docker compose up -d --build` — see *Optional: service layer* |

The package name is why the wrappers look odd: the engine's package is itself
called `autoresearch`, so a bare `import autoresearch` from a checkout can
resolve to the wrong one in either direction. Both wrappers therefore run
`python3 -P` (which keeps the cwd off `sys.path`), and the command CLI loads
`commands/registry.py` by absolute path under a private module name — a name no
package can shadow.

## Harness Support

`AGENTS.md` is the one instruction file. Every harness reads it — natively,
through a symlinked entry point, or (Aider) through an explicit `--read`; only
Gemini CLI insists on its own filename, which `GEMINI.md` supplies as a symlink.
Adding a harness never forks the content. The pipeline is harness-neutral: every
harness runs the `sub1`–`sub4` phase blocks by prompting them in order
(`AGENTS.md` § *Lifecycle — Zero to Deployment*, *Running the pipeline without
`/goal`*); `/goal` is a Hermes-only convenience and **"go through sub1-4"** is
valid everywhere.

| Harness | Entry point | Skills | Run the `sub1`–`sub4` phases |
|---|---|---|---|
| [Hermes](https://hermes-agent.nousresearch.com/docs) | `AGENTS.md` (native) | `~/.hermes/skills/` or `.agents/skills/` | `/goal <request>`, else prompt the phase blocks |
| Claude Code | `CLAUDE.md` → `AGENTS.md` | `.claude/skills` → `.agents/skills` | prompt the phase blocks in order |
| [opencode](https://opencode.ai/docs/skills/) | `AGENTS.md` (native) | `.agents/skills` honoured natively | prompt the phase blocks in order |
| Copilot | `.github/copilot-instructions.md` → `AGENTS.md` | vendor dir → `.agents/skills` | prompt the phase blocks in order |
| [Codex CLI](https://developers.openai.com/codex/skills) | `AGENTS.md` (native) | `.agents/skills` honoured natively | prompt the phase blocks in order |
| [Cursor](https://cursor.com/docs/skills) | `AGENTS.md` (native); `.cursor/rules` | `.agents/skills` / `.cursor/skills` | prompt the phase blocks in order |
| [Gemini CLI](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/gemini-md.md) | `GEMINI.md` → `AGENTS.md` (its default context file; `contextFileName` configurable) | `.agents/skills` honoured natively; `.gemini/skills` | prompt the phase blocks in order |
| [Aider](https://aider.chat/docs/usage/conventions.html) | `aider --read AGENTS.md` (or `.aider.conf.yml` `read:`) | none — inline the skill's `SKILL.md` | prompt the phase blocks in order |
| DeepSeek / OpenAI-compatible | read `AGENTS.md` manually | vendor into `.agents/skills/`, or inline `SKILL.md` | prompt the phase blocks in order |
| Anything else | read `AGENTS.md` directly | paste `SKILL.md` into the prompt | prompt the phase blocks in order |

No harness needs a vendor entry file or config of its own beyond the entry
points above. `AGENTS.md`'s *Harness Adapter*, including its *Per-harness rows*
table, is the authoritative binding; `ADOPTING.md` step 4 is the short version.

**No-deploy adopters** — a clone that ships no service has no redeploy step, so
`sub4` is *clean `main` + green* `bash tests/run.sh --with-e2e` (never a
redeploy cycle).

## Skills

Skills resolve wherever the harness provides them — a host-level skills dir, the
repo-scoped `.agents/skills/`, or, last resort, the skill's `SKILL.md` inlined
into the prompt (a missing tool never waives a gate; `AGENTS.md` §1). Three of
the mandated skills **travel with the repo**; every other one has an install
source below. Install from a neutral cwd (`cd /tmp`), never from inside this
repo, so auto-detecting installers do not pollute the working tree.

| Skill | Source | Install shape |
|-------|--------|---------------|
| `llm-wiki` | **vendored** at [`.agents/skills/llm-wiki/SKILL.md`](.agents/skills/llm-wiki/SKILL.md); upstream [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent/blob/main/skills/research/llm-wiki/SKILL.md) (MIT, LICENSE travels with it) | Already present. Funnel stage-3 gate — **the only writer of `kb/` layer-2 pages**; invoke as `llm-wiki ./kb/` so it does not default to `~/wiki` |
| `coding-agents-docs-guideline` | **vendored** at [`.agents/skills/coding-agents-docs-guideline/SKILL.md`](.agents/skills/coding-agents-docs-guideline/SKILL.md); upstream [bachkukkik/coding-agents-docs-guideline](https://github.com/bachkukkik/coding-agents-docs-guideline) | Already present (SKILL.md + `examples/`). Funnel stage-6 gate — required to author or edit any `docs/NN-slug.md` |
| `root-cause` | **vendored** at [`.agents/skills/root-cause/SKILL.md`](.agents/skills/root-cause/SKILL.md) | Already present. Gates every "why does X fail / what does X require" answer; [`.claude/agents/investigator.md`](.claude/agents/investigator.md) is its Claude Code binding (other harnesses run it inline) |
| `autoresearch` | **vendored** at [`.agents/skills/autoresearch/SKILL.md`](.agents/skills/autoresearch/SKILL.md); upstream [uditgoenka/autoresearch](https://github.com/uditgoenka/autoresearch) (MIT, LICENSE travels with it) | Already present — optional, not a mandated gate. Goal-directed modify → verify → keep/discard loop with subcommands (`plan`, `debug`, `fix`, `security`, `ship`, …). Discovered from `.agents/skills` by Hermes (trust the repo once), dsh, opencode and Codex; Claude Code via `.claude/skills`. Run logs `autoresearch/<sub>-<stamp>/` are gitignored |
| `autoresearch-engine` | **vendored** at [`.agents/skills/autoresearch-engine/SKILL.md`](.agents/skills/autoresearch-engine/SKILL.md) — repo-native, no upstream | Already present — optional, **not a mandated gate**. The `bin/autoresearch` engine's own procedure: `init` → `run` → `status` → `report`, where the *script* commits, guards, verifies and reverts. Slash commands `/ar-init`, `/ar-run`, `/ar-status`, `/ar-report` live once in [`.agents/commands/`](.agents/commands/) and resolve for Claude Code (`.claude/commands`) and opencode (`.opencode/commands`); Hermes and dsh reach the same flow through this skill |
| `repo-commands` | **vendored** at [`.agents/skills/repo-commands/SKILL.md`](.agents/skills/repo-commands/SKILL.md) — repo-native, no upstream | Already present — optional, **not a mandate**. The `AGENTS.md` standing-order-8 procedure: read `autoresearch commands list`, `describe` the command, run it on your surface; if nothing fits, add the registry entry plus its test, by PR, before the work. Reachable as `.claude/skills/repo-commands/`; a harness with no skill mechanism reads the same file |
| `opencode-plan-build-orchestrator` | https://github.com/bachkukkik/opencode-plan-build-orchestrator | Plain skill — clone the whole repo (SKILL.md + `agents/` + `references/`) |
| `karpathy-guidelines` | https://github.com/multica-ai/andrej-karpathy-skills/blob/main/skills/karpathy-guidelines/SKILL.md | Plain skill — a single `SKILL.md`. **Not vendored** (the upstream carries no licence file): a copy is captured at [`kb/raw/articles/karpathy-guidelines-skill.md`](kb/raw/articles/karpathy-guidelines-skill.md) |
| `security-best-practices` | https://github.com/openai/skills/tree/main/skills/.curated/security-best-practices | Plain skill — sparse-checkout `skills/.curated/security-best-practices` (SKILL.md + `references/`, `LICENSE.txt`). Python / JS-TS / Go only. Not vendored (large) |
| `webapp-testing` | https://github.com/anthropics/skills/tree/main/skills/webapp-testing | Plain skill — sparse-checkout `skills/webapp-testing` (SKILL.md + `scripts/`, `examples/`, `LICENSE.txt`). Playwright-based. Not vendored |
| `yeet` | https://github.com/openai/skills/tree/main/skills/.curated/yeet | Plain skill — sparse-checkout `skills/.curated/yeet` (SKILL.md + `agents/`, `assets/`, `LICENSE.txt`). Needs `gh` authenticated. Not vendored |
| `simple-english` | https://github.com/AminBlg/SimpleEnglish | §7 rung 1 — STE-style controlled English. Hermes ships it host-level (`creative/simple-english`) |
| `diagrams` | [Karpathy's output-medium post](https://x.com/karpathy/status/2105819303471976479) | §7 rung 2 — DOT/Mermaid → SVG via a deterministic renderer, verified by parsing |
| `render-verify` | [Karpathy's output-medium post](https://x.com/karpathy/status/2105819303471976479) | §7 glue — render → parse verification, never by looking |
| `explainer-video` | [Karpathy's output-medium post](https://x.com/karpathy/status/2105819303471976479) | §7 rung 4 — HTML → MP4 via HyperFrames; needs `/dev/shm` ≥ 256 MB |
| `pm` | https://github.com/phuryn/pm-skills | **Caveat** — a Claude Code plugin bundle (`.claude-plugin/marketplace.json` + `commands/`), not a plain `SKILL.md` skill; install through that mechanism or lift the `commands/*.md` you need (`write-prd`, `test-scenarios`, `triage-requests`, …) by hand |
| `correct` | https://github.com/cursor/plugins/tree/main/pstack/skills/correct (MIT) | Plain skill — a single `SKILL.md`. Correction → deterministic-check loop (pyramid layer 1) |
| `cli-for-agents` | https://github.com/cursor/plugins/tree/main/cli-for-agent/skills/cli-for-agents (MIT) | Plain skill — a single `SKILL.md`. Agent-friendly CLI design (pyramid layer 1) |
| `principle-type-system-discipline` | https://github.com/cursor/plugins/tree/main/pstack/skills/principle-type-system-discipline (MIT) | Plain skill — a single `SKILL.md`. Types constrain an agent by construction (layers 1–2) |
| `no-comments` | https://github.com/cursor/plugins/tree/main/pstack/skills/no-comments (MIT) | Plain skill — `SKILL.md` + `references/comment-sicko.md` persona. Comment suppression (layer 2) |
| `blast-radius` | https://github.com/cursor/plugins/tree/main/pstack/skills/blast-radius (MIT) | Plain skill — a single `SKILL.md`. Prove safety by running the code, not by asserting it (layers 2–3) |
| `create-verification-skill` | https://github.com/cursor/plugins/tree/main/pstack/skills/create-verification-skill (MIT) | Plain skill — `SKILL.md` + `references/feature-map-example/`. Runtime verification + feature map (layer 3) |
| `maintain-verification-skill` | https://github.com/cursor/plugins/tree/main/pstack/skills/maintain-verification-skill (MIT) | Plain skill — a single `SKILL.md`. Keeps a verification skill honest as the code moves (layer 3) |
| `create-formal-verification-skill` | https://github.com/cursor/plugins/tree/main/pstack/skills/create-formal-verification-skill (MIT) | Plain skill — a single `SKILL.md`. TLA+/formal verification skill authoring (layer 3) |
| `maintain-formal-verification-skill` | https://github.com/cursor/plugins/tree/main/pstack/skills/maintain-formal-verification-skill (MIT) | Plain skill — a single `SKILL.md`. Keeps a formal spec in step with the code (layer 3) |

The `/goal` phase → skill mapping:

| Phase | Skill | Output |
|-------|-------|--------|
| Knowledge synthesis (stage 3) | `llm-wiki` on `./kb/` | `kb/` pages + `index.md` + `log.md` |
| PRD / triage / success criteria / verification policy | `pm` — `create-prd`, `identify-assumptions-*`, `test-scenarios` | `PRD.md` + `docs/prd/NN-*.md` |
| Codebase & resource investigation | `karpathy-guidelines` | Gap report → `docs/gaps/NN-*.md` |
| Root-cause / requirement questions | `root-cause` (Claude Code: `investigator`) | Cited answer, or "not found" |
| Empirical doc authoring (planned vs working) | `coding-agents-docs-guideline` | `docs/NN-slug.md` |
| Task delegation | the harness's delegation mechanism (adapter table) | Scoped sub-agent tasks |
| All coding | `opencode-plan-build-orchestrator` | plan → build → verify |

The output-medium doctrine (`AGENTS.md` §7) adds the consumer-side skills:
`simple-english` (rung 2), `diagrams` (rung 3), `render-verify`, and
`explainer-video` (rung 5).

The nine `potato-pyramid` rows above are ported from
[cursor/plugins](https://github.com/cursor/plugins) (MIT, Lauren "poteto" Tan's
`pstack` + `cli-for-agent`) and adapted to harness-neutral conventions: `Task`
sub-agents become the harness's delegation mechanism (`AGENTS.md` § *Harness
Adapter*), `.cursor/skills/` paths become `.agents/skills/`, and frontmatter
carries `license: MIT` + `source:`. Together they carry the three deterministic
foundations of the inverse pyramid (codebase → static analysis → verification);
`scripts/audit_pyramid.py` is the machine gate for the same three layers and
runs in the unit tier (`AC-PYR-001..007`,
[PRD 16](docs/prd/16-quality-controls.md)).

## Status

- [x] Skeleton doctrine (funnel, harness adapter, CI gates)
- [x] `kb/` built: raw sources ingested + layer-2 pages synthesized (2026-09-04)
- [x] PRD topics 01–08, 11, 13–16 (docs/prd/) — scaffold, autoresearch contract,
funnel governance, examples corpus, service, codegraph, adoption readiness,
worked examples, output medium, gen-env, STE audit, quality controls
- [x] Autoresearch contract implemented (`program.md` / `prepare.py` /
`train.py` + `AC-TPL-*` tests)
- [x] Governance + corpus integrity tests (`AC-FUN-*`, `AC-EXC-*`) — unit tier
green (count of record: run `bash tests/run.sh`)
- [x] One-command onboarding — `ADOPTING.md` + `scripts/verify-clone.sh`
(read-only clone health check). Funnel stage 7 is GitHub issues: there is no
examples stage
- [x] Output-medium doctrine — `AGENTS.md` §7 (prose → controlled English →
diagram → HTML → explainer video) + `kb/` grounding + `AC-OM-*` / `AC-CTX-*`
tripwires
- [x] `scripts/gen-env.py` (`--fresh` byte copy / `--update` value-carry, no
clobber) + `AC-GEN-001..005`
- [x] `scripts/audit-ste.py` (the "80% to ASD-STE100" prose gate) +
`AC-STE-001..003`; repo docs measured at 99.0% within-limit (1544/1559,
2026-10-16)
- [x] `scripts/audit_pyramid.py` (the potato-pyramid 3-foundations gate:
codebase constraints, comment budget, test linkage) + `AC-PYR-001..007` — runs
in the unit tier, PRD 16
- [x] PRD 17 Autoresearch Engine — `autoresearch/engine/` (init / run / status /
report / doctor, script-owned keep/revert) + the real-OSS target ex5
(`AC-ENG-*`)
- [x] PRD 18 optional PR-Agent adoption — `.github/workflows/pr-agent.yml`,
opt-in via `PR_AGENT_ENABLED` + the conventional `OPENAI_*` names
(`AC-PRA-001..009`)
- [x] PRD 20 Agent Evals — `measure.py` / `decide.py`: the margin, the
`inconclusive` verdict, six-field provenance (`AC-EVL-*`)
- [x] PRD 21 Unattended Loop Recipe — `autoresearch/supervisor/` (recipe,
idempotent installer, guard ladder, one scheduler binding; `AC-URC-*`)
- [x] PRD 22 Target Profile — `autoresearch/targets/` profiles + the `target/`
contract, the objective and the run record (`AC-TPR-*`, `AC-OBJ-*`,
`AC-REC-*`)
- [x] PRD 23 Command Registry — `autoresearch/commands/registry.py`: one
declaration per command, catalog and `--help` generated (`AC-CMD-*`)
- [x] PRD 24 AutoResearch as a Service — one `autoresearch/` distribution
(engine + contract + service), REST/MCP re-founded on the engine (`AC-SVC-*`)
- [x] PRD 26 Char-Per-Line Audit — `scripts/audit-chars.py`: the strict
80-column gate with its shrink-only unbreakable ratchet (`AC-CHARS-001..006`)
- [x] PRD 27 File-Size Audit — `scripts/audit-size.py`: the 40 KB default, run
in CI with no flag, and `EXEMPT_PATHS` for the three unshrinkable classes
(`AC-SIZE-001..006`)
- [x] PRD 28 Veteran Layer — the 20-row register in `docs/prd/28-veteran-layer.md`
and the *Layer model* in `ADOPTING.md` (`AC-VET-*`)
- [x] PRD 29 Hypothesis-Driven Trial — opt-in `--hypotheses` and
`--margin-quantile {z,t}`; the off path stays byte-identical (`AC-HYP-*`)
- [x] PRD 30 Measurement Coverage — cost beside score, `attempt` events,
`scripts/ci_metrics.py`; no cost can move a verdict (`AC-MCV-*`)
