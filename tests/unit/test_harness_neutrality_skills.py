"""Harness-neutrality guard — skills, commands and the canonical set.

Part 3 of ``test_harness_neutrality.py``: AC-HRN-010, 013 and 015..020 — the
skill-gate escape, mandated-skill resolution, the harness floor and the one
slash-command surface. Split for the 40 KB cap; tests are byte-identical.
"""
import os
import re

from _harness_support import (
    AGENTS_MD,
    README_MD,
    REPO_ROOT,
    _agents_text,
    heading_region,
    missing_harnesses,
    parse_tables,
    prose_blocks,
    readme_harness_labels,
    strip_fenced_blocks,
    unpaired_harnesses,
)

# A statement that skill gates bind every harness; the waiver; and the escape
# a harness with no skill mechanism uses. All three must meet in one prose
# block for the gate to have a documented path.
GATE_STATEMENT_RE = re.compile(
    r"skill\s+gates?\s+are\s+absolute|skill\s+resolution\s+is\s+a\s+capability"
    r"|mandated\s+skill",
    re.I,
)


GATE_WAIVER_RE = re.compile(r"never\s+waives?\s+the\s+(?:rule|gate)", re.I)


SKILL_ESCAPE_RE = re.compile(r"SKILL\.md")


def escaping_blocks(text):
    """Prose blocks that tie a skill-gate statement to the inline-`SKILL.md`
    escape: the gate, the waiver, and the escape in one place."""
    return [
        block
        for block in prose_blocks(text)
        if GATE_STATEMENT_RE.search(block)
        and GATE_WAIVER_RE.search(block)
        and SKILL_ESCAPE_RE.search(block)
    ]


def check_skill_gate_escape(text):
    """Findings for one instruction document. Empty list == conformant.

    The document must state, outside any fence, that a harness missing a
    mechanism never waives a skill gate, AND name the escape — the skill's
    `SKILL.md` pasted or inlined into the prompt. That escape is the only
    documented path to a mandated skill for a harness with neither a
    host-level skills directory nor a slash command (funnel rule 8, §1).
    """
    findings = []
    escaping = escaping_blocks(text)
    if escaping:
        return findings

    waivers = [b for b in prose_blocks(text) if GATE_WAIVER_RE.search(b)]
    if not waivers:
        findings.append(
            "no prose block states that a missing harness mechanism never "
            "waives the rule or the gate — a harness that lacks a tool has no "
            "documented obligation left"
        )
        return findings
    for block in waivers:
        if not SKILL_ESCAPE_RE.search(block):
            findings.append(
                f"the waiver {block[:70]!r} names no escape — a harness with no "
                "host-level skills directory and no slash command has no "
                "documented path to a mandated skill; name the skill's "
                "`SKILL.md` inlined into the prompt"
            )
        elif not GATE_STATEMENT_RE.search(block):
            findings.append(
                f"the waiver {block[:70]!r} names no skill gate — it does not say "
                "which skill gates stay absolute without a harness mechanism"
            )
    return findings


MANDATED_SKILLS_HEADING = "1. Mandated Skills"


MANDATED_LIST_RE = re.compile(r"Load on EVERY task:(.*?)(?:\.\s|\.$)", re.S)


BACKTICK_RE = re.compile(r"`([^`]+)`")


HTTP_SOURCE_RE = re.compile(r"https?://")


def mandated_skills(text):
    """The skill names `AGENTS.md` §1 names in its *Load on EVERY task* list.

    Read off the `### 1. Mandated Skills` region, so a skill named anywhere else
    in the file does not count, and restricted to that one sentence's backticked
    tokens: a token that is a path (`.agents/skills/`) or a file (`SKILL.md`) is
    not a skill NAME and is dropped.
    """
    region = heading_region(text, MANDATED_SKILLS_HEADING, level=3)
    assert region, f"AGENTS.md has no '### {MANDATED_SKILLS_HEADING}' heading"
    match = MANDATED_LIST_RE.search(region)
    assert match, "the mandated-skills subsection states no 'Load on EVERY task' list"
    return [
        token
        for token in BACKTICK_RE.findall(match.group(1))
        if "/" not in token and "." not in token
    ]


def readme_skill_sources(readme_text):
    """{skill name: source cell} for `README.md` § *Skills*' install table.

    Located by its `Skill` + `Source` headers, never by position, so the table
    can move or grow a column without blinding the check.
    """
    sources = {}
    for table in parse_tables(strip_fenced_blocks(readme_text)):
        headers = table["headers"]
        if not any(re.fullmatch(r"skill", h, re.I) for h in headers):
            continue
        source_col = next((h for h in headers if re.search(r"source", h, re.I)), None)
        if source_col is None:
            continue
        for row in table["rows"]:
            name = row["__label__"].strip().strip("`").strip()
            if name:
                sources[name] = row.get(source_col, "")
    return sources


def skill_resolution_findings(skills, repo_root, sources):
    """Findings for a mandated-skill list. Empty list == every skill resolves.

    A skill resolves when it is vendored — `.agents/skills/<name>/SKILL.md`
    travels with the repo — OR when a `README.md` § *Skills* row names it with an
    install-source URL. Either is reachable from a fresh clone.
    """
    findings = []
    for name in skills:
        if (repo_root / ".agents" / "skills" / name / "SKILL.md").is_file():
            continue
        if HTTP_SOURCE_RE.search(sources.get(name, "")):
            continue
        findings.append(
            f"{name!r} is mandated by AGENTS.md §1 but resolves nowhere: no "
            f".agents/skills/{name}/SKILL.md travels with the repo and README.md "
            "§ Skills carries no install-source URL for it"
        )
    return findings


AUTORESEARCH_SKILL_DIR = REPO_ROOT / ".agents" / "skills" / "autoresearch"


AUTORESEARCH_PROVENANCE_RE = re.compile(
    r"Vendored from https://github\.com/uditgoenka/autoresearch"
)


def frontmatter_fields(text):
    """Simple `key: value` pairs from a leading YAML frontmatter block."""
    lines = text.splitlines()
    assert lines and lines[0] == "---", "SKILL.md does not open with a frontmatter fence"
    closing = lines.index("---", 1)
    fields = {}
    for line in lines[1:closing]:
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip().strip('"')
    return fields


ENGINE_COMMANDS_DIR = REPO_ROOT / ".agents" / "commands"


ENGINE_COMMANDS = ("ar-init", "ar-run", "ar-status", "ar-report")


# The harnesses that read a command directory of their own. Hermes and dsh have
# no slash-command mechanism and reach the same flow through the SKILL instead.
COMMAND_HARNESS_DIRS = {
    "Claude Code": REPO_ROOT / ".claude" / "commands",
    "opencode": REPO_ROOT / ".opencode" / "commands",
}


ENGINE_CLI_RE = re.compile(r"bin/autoresearch")


SERVICE_SURFACE_RE = re.compile(r"/api/v1/runs")


ARGS_TOKEN = "$ARGUMENTS"


SKILL_ROW_RE = re.compile(r"^\|\s*`?([^`|]+?)`?\s*\|(.*)$")


def readme_skill_row(name):
    """The whole `README.md` § *Skills* table row for `name`, or None.

    The row, not one cell: "vendored, engine-backed, not a mandated gate" is a
    claim spread across the Skill, Source and Install-shape columns.
    """
    text = README_MD.read_text(encoding="utf-8")
    if name not in readme_skill_sources(text):
        return None
    for line in text.splitlines():
        match = SKILL_ROW_RE.match(line)
        if match and match.group(1).strip() == name:
            return line
    return None


def command_drift_findings(names, harness_dir, canonical_dir=ENGINE_COMMANDS_DIR):
    """Findings for one harness's command dir. Empty list == it is a live symlink."""
    findings = []
    for name in names:
        canonical = canonical_dir / f"{name}.md"
        reached = harness_dir / f"{name}.md"
        if not canonical.is_file():
            findings.append(f"{name}: {canonical} does not travel with the repo")
            continue
        if not reached.is_file():
            findings.append(f"{name}: {reached} does not resolve")
            continue
        if reached.resolve() != canonical.resolve():
            findings.append(
                f"{name}: {reached} resolves to {reached.resolve()}, not {canonical.resolve()}"
            )
            continue
        if reached.read_bytes() != canonical.read_bytes():
            findings.append(f"{name}: {reached} reads back different bytes — a forked copy")
    return findings


def test_missing_mechanism_never_waives_a_skill_gate():
    """AC-HRN-010: `AGENTS.md` states, outside any fence, that a missing
    harness mechanism never waives a skill gate, and names the escape — the
    skill's `SKILL.md` pasted/inlined into the prompt. One such statement sits
    with the mandated-skills table (§1), so a harness with neither a host-level
    skills directory nor a slash command still has a documented path to every
    mandated skill."""
    text = _agents_text()
    findings = check_skill_gate_escape(text)
    assert findings == [], "; ".join(findings)

    escaping = escaping_blocks(text)
    assert escaping, (
        "no prose block ties a skill gate to the inline-`SKILL.md` escape"
    )

    region = heading_region(text, "1. Mandated Skills", level=3)
    assert region, "AGENTS.md has no '### 1. Mandated Skills' heading"
    assert escaping_blocks(region), (
        "the mandated-skills subsection never states the inline-`SKILL.md` "
        "escape, so a harness with no host-level skills dir has no documented "
        "path to a mandated skill there"
    )


def test_skill_gate_check_reports_a_waiver_with_no_escape():
    """AC-HRN-013: negative control — a document that states a missing tool
    never waives the gate but never names the `SKILL.md` escape is reported,
    as is one that carries no waiver at all."""
    findings = check_skill_gate_escape(
        "Skill gates are absolute. A missing tool never waives the gate.\n"
    )
    assert findings, "the skill-gate check passed a waiver with no `SKILL.md` escape"
    assert any("SKILL.md" in f for f in findings), findings

    none = check_skill_gate_escape("Skill gates are absolute. Do the work.\n")
    assert none, "the skill-gate check passed a document with no waiver statement"
    assert any("never waives" in f for f in none), none

    # The fence does not rescue a waiver either: the escape must be in prose.
    fenced = check_skill_gate_escape(
        "Skill gates are absolute. A missing tool never waives the gate.\n\n"
        "```\n"
        "paste the skill's SKILL.md into the prompt\n"
        "```\n"
    )
    assert fenced, "a fenced `SKILL.md` escape satisfied the skill-gate check"

    good = (
        "**Skill resolution is a capability, not a directory.** A mandated skill "
        "resolves from wherever the harness provides it, or, last resort, the "
        "skill's `SKILL.md` inlined into the prompt. A missing tool never waives "
        "the gate.\n"
    )
    assert check_skill_gate_escape(good) == [], check_skill_gate_escape(good)


def test_every_mandated_skill_resolves_without_network_archaeology():
    """AC-HRN-015: every skill `AGENTS.md` §1 mandates resolves to a vendored
    `.agents/skills/<name>/SKILL.md` or to a `README.md` § *Skills* row carrying
    an install-source URL, so a clone can satisfy every gate. Negative control: a
    synthetic mandated skill with neither is reported."""
    text = _agents_text()
    skills = mandated_skills(text)
    assert len(skills) >= 5, (
        f"parsed only {len(skills)} mandated skill(s) out of §1: {skills} — the "
        "list parse is broken, or the section shrank to near nothing"
    )
    sources = readme_skill_sources(README_MD.read_text(encoding="utf-8"))
    assert sources, "README.md § Skills has no Skill/Source install table"
    findings = skill_resolution_findings(skills, REPO_ROOT, sources)
    assert findings == [], "; ".join(findings)

    ghost = skill_resolution_findings(["ghost-skill"], REPO_ROOT, sources)
    assert ghost, "the resolution check passed a skill that resolves nowhere"
    assert any("ghost-skill" in f for f in ghost), ghost


def test_canonical_harness_set_is_a_minimum_not_a_closed_set():
    """AC-HRN-016: the canonical four are a FLOOR. A harness named in BOTH
    `AGENTS.md` and `README.md` pairs and is accepted; the same harness with a
    README-only row is reported as drift — so adding a harness edits two
    documents, never a test regex."""
    agents_text = _agents_text()
    readme = strip_fenced_blocks(README_MD.read_text(encoding="utf-8"))
    labels = readme_harness_labels(readme)
    assert missing_harnesses(agents_text) == [], (
        "the canonical four are no longer all named — AC-HRN-016's floor is broken"
    )
    assert unpaired_harnesses(agents_text, labels) == [], (
        "the real README ↔ AGENTS.md pair already drifted (AC-HRN-004)"
    )

    # A synthetic FIFTH harness named in both documents pairs and passes.
    fifth = "Zed IDE"
    paired = unpaired_harnesses(
        agents_text + f"\n{fifth} is a bound harness in this adapter.\n",
        labels + [fifth],
    )
    assert paired == [], (
        f"a fifth harness named in both documents was reported as drift: {paired} — "
        "the canonical set is being read as a closed set"
    )

    # The same harness, README-only, is still drift.
    findings = unpaired_harnesses(agents_text, labels + [fifth])
    assert any(fifth in f for f in findings), (
        "a README-only harness row passed the pairing check"
    )


def test_gemini_cli_entry_point_symlinks_to_agents_md():
    """AC-HRN-017: the Gemini CLI entry point (`GEMINI.md`, its default context
    file) is a symlink resolving to the one canonical `AGENTS.md`, not a copy."""
    path = REPO_ROOT / "GEMINI.md"
    assert os.path.islink(path), (
        "GEMINI.md is not a symlink — Gemini CLI would read a forked copy of the "
        "doctrine instead of the file the context budget is measured on"
    )
    assert os.path.exists(path), "GEMINI.md is a dangling symlink"
    assert path.resolve() == AGENTS_MD.resolve(), (
        f"GEMINI.md resolves to {path.resolve()}, not to {AGENTS_MD}"
    )
    assert path.read_text(encoding="utf-8") == AGENTS_MD.read_text(encoding="utf-8"), (
        "GEMINI.md resolves to AGENTS.md but reads back different bytes"
    )


def test_vendored_autoresearch_skill_resolves_for_every_harness():
    """AC-HRN-018: the optional `autoresearch` skill is vendored ONCE under
    `.agents/skills/` — named, described, licensed and provenance-headed — so the
    harnesses that scan `.agents/skills` (Hermes, dsh, opencode, Codex) and the
    ones that read through `.claude/skills` all resolve the same file."""
    skill = AUTORESEARCH_SKILL_DIR / "SKILL.md"
    assert skill.is_file(), f"{skill} does not travel with the repo"
    text = skill.read_text(encoding="utf-8")

    fields = frontmatter_fields(text)
    assert fields.get("name") == "autoresearch", (
        f"frontmatter name is {fields.get('name')!r}, so a harness indexes the "
        "skill under the wrong name"
    )
    assert len(fields.get("description", "")) > 20, (
        "frontmatter carries no usable description — the skill would be invisible "
        "to a harness that lists skills by description"
    )

    assert AUTORESEARCH_PROVENANCE_RE.search(text), (
        "SKILL.md has no provenance header naming uditgoenka/autoresearch — the "
        "vendored copy has lost its upstream and commit"
    )
    assert not AUTORESEARCH_PROVENANCE_RE.search("<!-- Copied from somewhere -->"), (
        "the provenance check passes a file with no provenance"
    )

    licence = (AUTORESEARCH_SKILL_DIR / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in licence, "no MIT LICENSE travels beside the vendored skill"

    claude_side = REPO_ROOT / ".claude" / "skills" / "autoresearch" / "SKILL.md"
    assert claude_side.is_file(), (
        ".claude/skills/autoresearch/SKILL.md does not resolve — Claude Code would "
        "not see the vendored skill"
    )
    assert claude_side.resolve() == skill.resolve(), (
        f"the Claude Code path resolves to {claude_side.resolve()}, not {skill.resolve()}"
    )
    assert claude_side.read_text(encoding="utf-8") == text, (
        "the Claude Code path reads back different bytes — a forked copy exists"
    )

    sources = readme_skill_sources(README_MD.read_text(encoding="utf-8"))
    assert "autoresearch" in sources, (
        "README.md § Skills has no `autoresearch` row — an adopter cannot find the "
        "skill that is already sitting in the tree"
    )
    assert "uditgoenka/autoresearch" in sources["autoresearch"], (
        f"the README row does not name its upstream: {sources['autoresearch']!r}"
    )


def test_engine_commands_live_once_and_resolve_for_every_harness():
    """AC-HRN-019: the four `/ar-*` command files exist ONCE under
    `.agents/commands/`, each is non-empty frontmatter+body that names the engine
    binary it drives, and `.claude/commands` and `.opencode/commands` reach them
    through a symlinked directory at identical bytes."""
    for name in ENGINE_COMMANDS:
        path = ENGINE_COMMANDS_DIR / f"{name}.md"
        assert path.is_file(), f"{path.relative_to(REPO_ROOT)} does not exist"
        text = path.read_text(encoding="utf-8")
        assert text.strip(), f"{name}.md is empty — a slash command that does nothing"

        fields = frontmatter_fields(text)
        assert len(fields.get("description", "")) > 20, (
            f"{name}.md carries no usable frontmatter description — the command is "
            "invisible in a harness's command list"
        )
        assert ARGS_TOKEN in text, (
            f"{name}.md never reads {ARGS_TOKEN} — it cannot act on what the user typed"
        )
        assert ENGINE_CLI_RE.search(text), (
            f"{name}.md does not name the engine CLI it drives (`bin/autoresearch`)"
        )

    for harness, harness_dir in COMMAND_HARNESS_DIRS.items():
        assert os.path.islink(harness_dir), (
            f"{harness_dir.relative_to(REPO_ROOT)} is not a symlink — {harness} would "
            "read a forked copy of every command"
        )
        assert harness_dir.exists(), (
            f"{harness_dir.relative_to(REPO_ROOT)} is a dangling symlink -> "
            f"{os.readlink(harness_dir)}"
        )
        findings = command_drift_findings(ENGINE_COMMANDS, harness_dir)
        assert findings == [], "; ".join(findings)

    # Negative control: a command with no canonical file is reported, not skipped.
    ghost = command_drift_findings(["ar-ghost"], REPO_ROOT / ".claude" / "commands")
    assert ghost and "ar-ghost" in ghost[0], ghost


def test_autoresearch_engine_skill_resolves_and_is_named_in_readme():
    """AC-HRN-020: the `autoresearch-engine` skill — the engine binary's own
    procedure, distinct from the vendored prompt-driven `autoresearch` skill — is
    vendored once, points at `bin/autoresearch` and the service surface, resolves
    through `.claude/skills` at identical bytes, and has a README § *Skills* row."""
    skill = REPO_ROOT / ".agents" / "skills" / "autoresearch-engine" / "SKILL.md"
    assert skill.is_file(), f"{skill} does not travel with the repo"
    text = skill.read_text(encoding="utf-8")

    fields = frontmatter_fields(text)
    assert fields.get("name") == "autoresearch-engine", (
        f"frontmatter name is {fields.get('name')!r}, so a harness indexes the skill "
        "under the wrong name"
    )
    assert len(fields.get("description", "")) > 20, (
        "frontmatter carries no usable description — a harness that lists skills by "
        "description would never surface this one"
    )
    assert ENGINE_CLI_RE.search(text), (
        "SKILL.md never names `bin/autoresearch` — it does not document the binary it "
        "exists for"
    )
    assert SERVICE_SURFACE_RE.search(text), (
        "SKILL.md never names the service surface (/api/v1/runs) — an API or MCP caller "
        "would be pointed at the local binary instead of the agent allowlist"
    )

    claude_side = REPO_ROOT / ".claude" / "skills" / "autoresearch-engine" / "SKILL.md"
    assert claude_side.is_file(), (
        ".claude/skills/autoresearch-engine/SKILL.md does not resolve — Claude Code "
        "would not see the engine skill"
    )
    assert claude_side.resolve() == skill.resolve(), (
        f"the Claude Code path resolves to {claude_side.resolve()}, not {skill.resolve()}"
    )
    assert claude_side.read_text(encoding="utf-8") == text, (
        "the Claude Code path reads back different bytes — a forked copy exists"
    )

    row = readme_skill_row("autoresearch-engine")
    assert row, (
        "README.md § Skills has no `autoresearch-engine` row — an adopter cannot find "
        "the engine skill that is already sitting in the tree"
    )
    assert "vendored" in row.lower(), (
        f"the README row does not say the skill is vendored in-repo: {row!r}"
    )
    assert "engine" in row.lower(), (
        f"the README row does not say the skill is engine-backed: {row!r}"
    )
    assert re.search(r"optional|not a mandated", row, re.I), (
        f"the README row presents the skill as a mandated gate: {row!r} — it is not"
    )
