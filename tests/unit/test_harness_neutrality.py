"""Harness-neutrality guard (unit tier). IDs: AC-HRN-001..020.

Locks in the repo's own claim that this template serves Hermes, Claude Code,
opencode and a DeepSeek/OpenAI-compatible harness as equals, with no
Hermes-only assumption baked into the doctrine. Reads `AGENTS.md`'s *Harness
Adapter* — its capability table and its *Per-harness rows* table — plus
`README.md`'s *Harness Support* table, and asserts what is ACTUALLY there.

AC-HRN-001..007 assert the two catalog TABLES. AC-HRN-008..014 assert the
document's behavioural completeness instead: `AGENTS.md` is the one file every
harness reads, so it must never present a Hermes-only mechanism as the only
way to proceed. Each Hermes-only mechanism is paired with the non-Hermes
fallback its own context has to document, and a second invariant holds that a
harness missing a mechanism still has a documented path to every mandated
skill. That is the invariant the original defect — `/goal` offered as the
pipeline entry point with no fallback for the three harnesses lacking slash
commands — would have failed.

AC-HRN-015..017 close three seams. A mandated skill could be named in
`AGENTS.md` §1 and resolve nowhere (AC-HRN-015 — it must resolve to a vendored
`.agents/skills/<name>/SKILL.md` or to a README install-source row carrying an
https URL). The harness set was an exact four, so adding a README row for a
harness `AGENTS.md` did not list tripped a regex instead of reporting drift
(AC-HRN-016 — the four are a MINIMUM, and a README row must pair with an
`AGENTS.md` binding). And the Gemini CLI entry point had to be a symlink to the
one canonical file (AC-HRN-017). AC-HRN-018 vendors the optional `autoresearch`
skill once, under `.agents/skills/`, so every harness resolves the same file.

AC-HRN-019..020 extend the same rule from skills to the engine's slash-command
surface: `/ar-init`, `/ar-run`, `/ar-status`, `/ar-report` live ONCE in
`.agents/commands/` and reach Claude Code and opencode through symlinked command
directories (AC-HRN-019), and the `autoresearch-engine` skill that documents them
is vendored once and named in README § *Skills* (AC-HRN-020). A forked command
file is the expensive failure here: two harnesses would drive the engine with two
different procedures.

What this guard still cannot reach: it reads the document, not a live client.
A harness whose *behaviour* diverges from the documented binding (an opencode
that ignores `.agents/skills`, a Claude Code whose `Task` tool no longer
exists) is outside a hermetic unit test; this file only proves the document
tells every such harness what to do instead.

Hermetic: file reads and stdlib parsing. No subprocess, no network, no
harness binary. Tables are parsed by header text, never by column index, so a
rewrite that reorders a column still passes while removing a harness binding
fails.
"""

import re

from _harness_support import (
    AGENTS_MD,
    GENERIC_RE,
    HARNESS_PATTERNS,
    README_MD,
    _agents_text,
    missing_harnesses,
    parse_tables,
    readme_harness_labels,
    section,
    strip_fenced_blocks,
    unpaired_harnesses,
)

# Capability rows in the adapter's capability table.
ENTRY_FILE_ROW_RE = re.compile(r"entry\s+instruction\s+file", re.I)


REPO_SKILLS_ROW_RE = re.compile(r"repo-scoped\s+skills", re.I)


HOST_SKILLS_ROW_RE = re.compile(r"host-level\s+skills", re.I)


PIPELINE_ROW_RE = re.compile(r"pipeline\s+invocation", re.I)


# What an entry-instruction-file binding may name.
ENTRY_FILE_RE = re.compile(r"AGENTS\.md|CLAUDE\.md|copilot-instructions\.md")


# The fallback for a harness with no skill mechanism.
INLINE_SKILL_RE = re.compile(r"inline[^\n|]*SKILL\.md", re.I)


# A harness with no slash command prompts the documented phases instead.
PROMPT_PHASES_RE = re.compile(r"prompt the phase", re.I)


# Each harness's host-level skills home, where the adapter names one.
HOST_SKILL_HOMES = {
    "Hermes": "~/.hermes/skills",
    "Claude Code": "~/.claude/skills",
    "opencode": "~/.config/opencode/skills",
}


# Harnesses with no host-level skill home bind the inline fallback instead.
HARNESSES_WITHOUT_HOST_SKILLS = ("DeepSeek / OpenAI-compatible",)


def _search(pattern, text):
    """`re.search` that accepts a compiled pattern or a pattern string."""
    if hasattr(pattern, "search"):
        return pattern.search(text)
    return re.compile(pattern, re.I).search(text)


def bindings(tables, harness_pattern, capability_pattern):
    """Every cell the given tables bind to one harness for one capability.

    Tolerates both orientations the adapter uses: harness-per-COLUMN (the
    capability table) and harness-per-ROW (the *Per-harness rows* table).
    Column order is irrelevant — lookups go by header text.
    """
    found = []
    for table in tables:
        headers = table["headers"]
        # Orientation A — the harness names a COLUMN.
        harness_columns = [h for h in headers if _search(harness_pattern, h)]
        for column in harness_columns:
            for row in table["rows"]:
                if _search(capability_pattern, row["__label__"]):
                    found.append(row.get(column, ""))
        # Orientation B — the harness names a ROW.
        for row in table["rows"]:
            if not _search(harness_pattern, row["__label__"]):
                continue
            for column in headers:
                if _search(capability_pattern, column):
                    found.append(row.get(column, ""))
    return [cell for cell in found if cell]


def _adapter():
    text = AGENTS_MD.read_text(encoding="utf-8")
    adapter = section(text, "Harness Adapter")
    assert adapter, "AGENTS.md has no '## Harness Adapter' section"
    return text, adapter


def test_harness_adapter_names_all_four_harnesses():
    """AC-HRN-001: `AGENTS.md`'s Harness Adapter names all four harnesses the
    template must serve — Hermes, Claude Code, opencode and
    DeepSeek/OpenAI-compatible — plus a generic/fallback column or row."""
    _, adapter = _adapter()
    missing = missing_harnesses(adapter)
    assert missing == [], (
        f"the Harness Adapter never names: {missing} — every harness this "
        "template serves must have a binding there"
    )
    assert GENERIC_RE.search(adapter), (
        "the Harness Adapter has no generic/fallback column or row, so a harness "
        "nobody columned has no binding at all"
    )


def test_harness_adapter_binds_entry_file_and_host_skills():
    """AC-HRN-002: the adapter binds, for each of the four harnesses, the entry
    instruction file and the host-level skills capability; a harness with no
    skill mechanism is bound to the inline-`SKILL.md` fallback."""
    _, adapter = _adapter()
    tables = parse_tables(adapter)
    assert len(tables) >= 2, (
        f"parsed {len(tables)} table(s) out of the Harness Adapter — the "
        "capability table and the *Per-harness rows* table are both expected"
    )

    for name, pattern in HARNESS_PATTERNS.items():
        entries = bindings(tables, pattern, ENTRY_FILE_ROW_RE)
        assert entries, f"no entry-instruction-file binding for {name}"
        assert any(ENTRY_FILE_RE.search(cell) for cell in entries), (
            f"{name}'s entry-instruction-file binding names no known entry file: {entries}"
        )
        host = bindings(tables, pattern, HOST_SKILLS_ROW_RE)
        assert host, f"no host-level-skills binding for {name}"

    # The three harnesses with a host-level skills home name it.
    for name, home in HOST_SKILL_HOMES.items():
        host = bindings(tables, HARNESS_PATTERNS[name], HOST_SKILLS_ROW_RE)
        assert any(home in cell for cell in host), (
            f"{name}'s host-level-skills binding does not name {home}: {host}"
        )

    # The harness with no skill mechanism falls back to an inlined SKILL.md.
    inline = []
    for pattern in (GENERIC_RE.pattern, *(HARNESS_PATTERNS[n].pattern for n in HARNESSES_WITHOUT_HOST_SKILLS)):
        inline += bindings(tables, pattern, REPO_SKILLS_ROW_RE)
    assert any(INLINE_SKILL_RE.search(cell) for cell in inline), (
        "the adapter never states the inline-`SKILL.md` fallback for a harness "
        f"with no skill mechanism: {inline}"
    )


def test_no_harness_is_required_to_have_a_slash_command():
    """AC-HRN-003: the doctrine states the canonical cross-harness contract is
    the `sub1`-`sub4` phase blocks + the phase table, and that `/goal` is
    Hermes-only — no harness is required to have a slash command."""
    text, adapter = _adapter()
    paragraphs = [
        part
        for part in re.split(r"\n\s*\n", strip_fenced_blocks(text))
        if "canonical cross-harness contract" in part
    ]
    assert paragraphs, "AGENTS.md never states the canonical cross-harness contract"
    assert any("sub1" in part and "phase table" in part for part in paragraphs), (
        "the cross-harness contract sentence does not name the `sub1`-`sub4` "
        f"phase blocks and the phase table: {paragraphs}"
    )

    tables = parse_tables(adapter)
    hermes = bindings(tables, HARNESS_PATTERNS["Hermes"], PIPELINE_ROW_RE)
    assert any("/goal" in cell for cell in hermes), hermes
    assert any("hermes-only" in cell.lower() for cell in hermes), (
        f"the Harness Adapter does not mark /goal Hermes-only: {hermes}"
    )

    for name in ("Claude Code", "opencode", "DeepSeek / OpenAI-compatible"):
        cells = bindings(tables, HARNESS_PATTERNS[name], PIPELINE_ROW_RE)
        assert cells, f"no pipeline-invocation binding for {name}"
        for cell in cells:
            assert "/goal" not in cell, f"{name} is bound to the Hermes-only /goal: {cell}"
            assert PROMPT_PHASES_RE.search(cell), (
                f"{name}'s pipeline invocation neither has a slash command nor "
                f"prompts the documented phases: {cell}"
            )


def test_readme_harness_support_names_the_same_four():
    """AC-HRN-004: every harness in `README.md`'s *Harness Support* table is
    also named in `AGENTS.md`'s adapter — the canonical four are a floor, not
    a closed set, but a README-only row means the pair has drifted."""
    readme = strip_fenced_blocks(README_MD.read_text(encoding="utf-8"))
    labels = readme_harness_labels(readme)
    assert labels, "README.md's Harness Support table has no rows"
    joined = "\n".join(labels)

    missing = missing_harnesses(joined)
    assert missing == [], (
        f"README.md's Harness Support table never names: {missing} — the doc pair "
        "must name the same harnesses as the Harness Adapter"
    )
    assert GENERIC_RE.search(joined), (
        "README.md's Harness Support table has no generic/fallback row"
    )
    agents_text = _agents_text()
    unknown = unpaired_harnesses(agents_text, labels)
    assert unknown == [], (
        f"README.md names harness row(s) the Harness Adapter does not know: "
        f"{unknown} — add each to AGENTS.md too, or the pair has drifted"
    )


def test_name_scan_reports_a_removed_harness():
    """AC-HRN-005: negative control — the harness-name scan reports a harness a
    document stopped naming: a synthetic copy with opencode removed must be
    reported, and dropping the whole *Per-harness rows* table must be too."""
    _, adapter = _adapter()
    assert missing_harnesses(adapter) == [], "the real adapter already fails AC-HRN-001"

    without = re.sub(r"opencode", "vendor-x", adapter, flags=re.I)
    assert missing_harnesses(without) == ["opencode"], (
        "the name scan passed a synthetic adapter with opencode removed"
    )

    table_start = adapter.find("| Harness |")
    assert table_start > 0, "the *Per-harness rows* table header moved — update this test"
    without_table = adapter[:table_start]
    reported = missing_harnesses(without_table)
    assert "opencode" in reported and "DeepSeek / OpenAI-compatible" in reported, (
        f"the name scan passed an adapter with the per-harness table removed: {reported}"
    )


def test_binding_lookup_reports_a_removed_host_skill_binding():
    """AC-HRN-006: negative control — the capability lookup reports a harness
    whose host-level skills binding a document dropped."""
    _, adapter = _adapter()
    tables = parse_tables(adapter)
    good = bindings(tables, HARNESS_PATTERNS["opencode"], HOST_SKILLS_ROW_RE)
    assert any("~/.config/opencode/skills" in cell for cell in good), good

    stripped = adapter.replace("~/.config/opencode/skills/", "somewhere-else")
    after = bindings(parse_tables(stripped), HARNESS_PATTERNS["opencode"], HOST_SKILLS_ROW_RE)
    assert after and not any("~/.config/opencode/skills" in cell for cell in after), (
        f"the binding lookup passed a document with the host-skills home removed: {after}"
    )


def test_table_parser_is_tolerant_but_not_blind():
    """AC-HRN-007: negative control — the table parser resolves cells by header
    name (column order irrelevant) and yields no binding when the harness
    column is gone, so every lookup above can actually fail."""
    reordered = (
        "| Capability | Generic fallback | Hermes |\n"
        "|---|---|---|\n"
        "| Pipeline invocation | do it inline | `/goal` (Hermes-only) |\n"
    )
    tables = parse_tables(reordered)
    assert any("/goal" in cell for cell in bindings(tables, HARNESS_PATTERNS["Hermes"], PIPELINE_ROW_RE))
    assert any(
        "inline" in cell for cell in bindings(tables, GENERIC_RE.pattern, PIPELINE_ROW_RE)
    )

    no_harness_column = (
        "| Capability | Note |\n|---|---|\n| Pipeline invocation | prompt the phases in order |\n"
    )
    assert bindings(parse_tables(no_harness_column), HARNESS_PATTERNS["Hermes"], PIPELINE_ROW_RE) == [], (
        "the binding lookup invented a binding with no harness column or row present"
    )
