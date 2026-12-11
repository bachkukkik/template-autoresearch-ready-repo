"""Harness-neutrality guard — fallback completeness.

IDs: AC-HRN-008, 009, 011, 012, 014 (010 and 013 live in
``test_harness_neutrality_skills.py``).

Part 2 of ``test_harness_neutrality.py``: every Hermes-only mechanism the
doctrine names must sit beside its documented non-Hermes fallback. Split for
the 40 KB cap; test functions unchanged.
"""
import re

from _harness_support import (
    SEPARATOR_RE,
    TABLE_SPLIT_RE,
    _agents_text,
    blank_fenced_blocks,
)

# --- fallback completeness: behavioural document, not catalog tables --------
#
# AC-HRN-008..014 stop asserting the catalog TABLES and assert the document
# every harness actually reads. The invariant: a Hermes-only mechanism must
# never be presented as the only way to proceed — wherever `AGENTS.md` names
# one, the same context must also document the non-Hermes fallback.
#
# The pairs below are DERIVED from AGENTS.md (grep the literal mechanism, then
# the literal fallback the file states beside it), not assumed. An entry whose
# mechanism no longer occurs anywhere is itself reported (AC-HRN-009), so a
# pair this document stops supporting is dropped deliberately rather than
# passing vacuously.
HERMES_ONLY_MECHANISMS = (
    {
        "id": "goal-slash-command",
        "mechanism": re.compile(r"/goal"),
        "fallback": re.compile(r"sub[1-4]\b|phase table|prompt the phase", re.I),
        "fallback_label": "the `sub1`-`sub4` phase blocks / the phase table",
    },
    {
        "id": "hermes-plans-scratch-space",
        "mechanism": re.compile(r"~/\.hermes/plans"),
        "fallback": re.compile(r"scratchpads/"),
        "fallback_label": "`scratchpads/` (gitignored)",
    },
    {
        "id": "hermes-delegation",
        "mechanism": re.compile(r"delegate_task|\bkanban\b"),
        "fallback": re.compile(r"do the work inline|run the documented phase order inline"),
        "fallback_label": "do the work inline, in the documented phase order",
    },
    {
        "id": "hermes-codegraph-wiring",
        "mechanism": re.compile(r"\$HERMES_HOME|mcp-codegraph"),
        "fallback": re.compile(r"codegraph serve --mcp|CLI twins|no MCP", re.I),
        "fallback_label": "any MCP client (`codegraph serve --mcp`) or the CLI twins",
    },
    {
        # The Hermes-only part is the native SLASH form. The `llm-wiki` skill
        # itself is harness-neutral, so a bare mention of it is not a mechanism.
        "id": "llm-wiki-native-invocation",
        "mechanism": re.compile(r"`/llm-wiki"),
        "fallback": re.compile(r"inline[^\n]*SKILL\.md"),
        "fallback_label": "inline the skill's `SKILL.md`",
    },
)


def _is_table_row(line):
    """True when `line` is a markdown table row (not the |---|---| separator)."""
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return False
    cells = [c.strip() for c in TABLE_SPLIT_RE.split(stripped[1:-1])]
    return not (cells and all(SEPARATOR_RE.fullmatch(c) for c in cells))


def _section_spans(lines):
    """(start, end, title) for every `## ` section of an already-blanked text."""
    heads = [
        (i, line[3:].strip())
        for i, line in enumerate(lines)
        if re.match(r"^##\s+", line)
    ]
    return [
        (i, heads[n + 1][0] if n + 1 < len(heads) else len(lines), title)
        for n, (i, title) in enumerate(heads)
    ]


def mechanism_occurrences(text, mechanism):
    """Every occurrence of `mechanism` outside a fenced block, one per line.

    Each occurrence is a dict with the line number, the line, `row` (the line
    itself when it is a markdown table row, else None), `section` (the body of
    the enclosing `## ` section) and `section_title`. A command inside a fence
    is not an occurrence: a fenced block is an invocation, not a statement
    that the capability is reachable without Hermes.
    """
    lines = blank_fenced_blocks(text).splitlines()
    spans = _section_spans(lines)
    found = []
    for n, line in enumerate(lines):
        if not mechanism.search(line):
            continue
        span = next(((s, e, t) for s, e, t in spans if s <= n < e), None)
        if span is None:  # before the first `## ` heading
            first = spans[0][0] if spans else len(lines)
            body, title = "\n".join(lines[:first]), "(preamble)"
        else:
            body, title = "\n".join(lines[span[0]:span[1]]), span[2]
        found.append(
            {
                "line": n + 1,
                "text": line,
                "row": line if _is_table_row(line) else None,
                "section": body,
                "section_title": title,
            }
        )
    return found


def _searched_contexts(occurrence):
    """The contexts an occurrence's fallback may live in, most precise first."""
    contexts = []
    if occurrence["row"]:
        contexts.append(("its table row", occurrence["row"]))
    contexts.append((f"section '{occurrence['section_title']}'", occurrence["section"]))
    return contexts


def check_fallback_completeness(text, mechanisms=HERMES_ONLY_MECHANISMS):
    """Findings for one instruction document. Empty list == conformant.

    Two invariants: (1) every mechanism the table names occurs at least once
    outside a fence, so no pair is asserted against text that is not there;
    (2) every occurrence sits in a context that also documents the non-Hermes
    fallback — its own table row, or the enclosing `## ` section. Contexts are
    read off the fence-blanked text, so a fallback that exists only inside a
    ``` fence does not count.
    """
    findings = []
    for spec in mechanisms:
        occurrences = mechanism_occurrences(text, spec["mechanism"])
        if not occurrences:
            findings.append(
                f"{spec['id']}: the mechanism {spec['mechanism'].pattern!r} no "
                "longer occurs outside a fence in this document — drop the pair "
                "(or restore the text); asserting it asserts nothing"
            )
            continue
        for occurrence in occurrences:
            contexts = _searched_contexts(occurrence)
            if any(spec["fallback"].search(body) for _, body in contexts if body):
                continue
            searched = " or ".join(label for label, _ in contexts)
            findings.append(
                f"{spec['id']} at line {occurrence['line']}: "
                f"{occurrence['text'].strip()[:70]!r} — {searched} documents no "
                f"non-Hermes fallback ({spec['fallback_label']})"
            )
    return findings


def mechanism_by_id(mechanism_id):
    """The `HERMES_ONLY_MECHANISMS` entry with this id.

    A negative control runs the check against a synthetic document that carries
    one mechanism only, so it scopes the check to that mechanism — otherwise
    invariant (1) would report every pair the synthetic text legitimately lacks.
    """
    for spec in HERMES_ONLY_MECHANISMS:
        if spec["id"] == mechanism_id:
            return spec
    raise AssertionError(f"no mechanism {mechanism_id!r} in HERMES_ONLY_MECHANISMS")


GOAL_ONLY = (mechanism_by_id("goal-slash-command"),)


def test_no_hermes_mechanism_is_presented_without_a_fallback():
    """AC-HRN-008: every Hermes-only mechanism `AGENTS.md` names sits in a
    context that also documents its non-Hermes fallback — its own table row, or
    its enclosing `## ` section. Non-vacuous: each mechanism in the table has
    at least one occurrence outside a fence, and every occurrence is examined.
    """
    text = _agents_text()
    counts = {
        spec["id"]: len(mechanism_occurrences(text, spec["mechanism"]))
        for spec in HERMES_ONLY_MECHANISMS
    }
    assert counts, "HERMES_ONLY_MECHANISMS is empty — the guard asserts nothing"
    unoccurring = sorted(name for name, n in counts.items() if n == 0)
    assert unoccurring == [], (
        f"{unoccurring} match no line in AGENTS.md — the guard would pass "
        f"vacuously; occurrences examined per mechanism: {counts}"
    )

    findings = check_fallback_completeness(text)
    assert findings == [], (
        f"{len(findings)} of {sum(counts.values())} occurrence(s) lack a "
        f"documented fallback: {'; '.join(findings)}"
    )


def test_mechanism_table_is_derived_from_this_document():
    """AC-HRN-009: the mechanism table is derived, not asserted — a mechanism
    the document does not carry is REPORTED, so an unsupported pair is dropped
    deliberately instead of passing vacuously."""
    text = _agents_text()
    assert [spec["id"] for spec in HERMES_ONLY_MECHANISMS], (
        "the mechanism table is empty"
    )

    invented = (
        {
            "id": "not-in-this-document",
            "mechanism": re.compile(r"~/\.hermes/teleport"),
            "fallback": re.compile(r"scratchpads/"),
            "fallback_label": "`scratchpads/`",
        },
    )
    findings = check_fallback_completeness(text, invented)
    assert findings, "the check passed a mechanism the document does not carry"
    assert any("not-in-this-document" in finding for finding in findings), findings

    # The same call with the real table is the conformant case (AC-HRN-008).
    assert check_fallback_completeness(text) == []


def test_fallback_check_reports_a_deleted_fallback():
    """AC-HRN-011: negative control — a `/goal` mechanism whose fallback was
    deleted is reported, both in synthetic text and in the real `AGENTS.md`
    with its fallback markers blanked out."""
    real = _agents_text()
    assert check_fallback_completeness(real) == [], (
        "the real AGENTS.md already fails AC-HRN-008"
    )

    synthetic = (
        "## The `/goal` Orchestration Workflow\n\n"
        "Every substantive request is driven through the `/goal` pipeline.\n"
    )
    findings = check_fallback_completeness(synthetic, GOAL_ONLY)
    assert findings, "the fallback check passed `/goal` with no fallback anywhere"
    assert any("goal-slash-command" in f and "line 1" in f for f in findings), findings

    blanked = re.sub(
        r"sub[1-4]|phase table|prompt the phase[s]?", "REMOVED", real, flags=re.I
    )
    after = check_fallback_completeness(blanked)
    assert after, "the fallback check passed AGENTS.md with its `/goal` fallback blanked"
    reported_lines = sorted(
        int(m.group(1))
        for f in after
        if (m := re.search(r"at line (\d+)", f)) and "goal-slash-command" in f
    )
    # Recomputed for the 20k context-file trim (2026-09-21): the `/goal` cluster
    # moved up when the doctrine was compressed, so the six occurrences now sit
    # at these lines. The assertion is unchanged in intent — it still pins EVERY
    # `/goal` occurrence, so a dropped or added one fails here.
    # Recomputed again for the Lifecycle restructure (2026-10-16): the upstream
    # Lifecycle section replaced the `/goal`-only cluster, so the occurrence set
    # is now five lines (adapter row, D1 row, kickoff line, the no-/goal heading
    # and its paragraph). Same intent — every occurrence is pinned.
    # Recomputed again for the root-layout refactor (2026-11-04): two doctrine
    # lines above the `/goal` cluster were dropped, so every pinned line moved
    # up by two. Same intent — every occurrence is still pinned.
    # Recomputed again for the slash-commands adapter row (2026-11-10): the new
    # row above the cluster moved every pinned line down by one. Same intent —
    # every occurrence is still pinned.
    # Recomputed again for the 80-column prose reflow (2026-11-16): the doctrine
    # is unchanged, only re-wrapped, so every pinned line moved down. Same
    # intent — every `/goal` occurrence is still pinned.
    # Recomputed again for the compression-with-pointers trim (2026-12-11,
    # #75): every rule, binding and token was kept and the detail was delegated
    # to pointers, so the five occurrences survive and only their line numbers
    # moved up. Same intent — every `/goal` occurrence is still pinned.
    assert reported_lines == [104, 129, 134, 181, 183], (
        f"the blanked copy should report every `/goal` occurrence, got {reported_lines}"
    )


def test_fallback_check_ignores_a_fenced_fallback():
    """AC-HRN-012: negative control — a fallback that exists only inside a
    ``` fence does not satisfy the check. A fenced block is a command to run,
    not a statement that the capability is reachable without Hermes."""
    text = (
        "## The `/goal` Orchestration Workflow\n\n"
        "Every substantive request is driven through the `/goal` pipeline.\n\n"
        "```\n"
        "sub1 sub2 sub3 sub4 — the phase table\n"
        "```\n"
    )
    findings = check_fallback_completeness(text, GOAL_ONLY)
    assert findings, "a fallback inside a fence satisfied the check"
    assert any("goal-slash-command" in f for f in findings), findings

    # The same text with the fallback in prose passes, so the fence — not the
    # absence of any fallback — is what failed above.
    good = text.replace(
        "```\nsub1 sub2 sub3 sub4 — the phase table\n```\n",
        "Prompt the phase blocks in order: `sub1`-`sub4`.\n",
    )
    assert check_fallback_completeness(good, GOAL_ONLY) == [], check_fallback_completeness(
        good, GOAL_ONLY
    )


def test_fallback_check_scopes_to_the_occurrence_context():
    """AC-HRN-014: negative control — a fallback in a DIFFERENT section does
    not cover an occurrence. The context is the occurrence's own table row or
    its enclosing `## ` section, so a fallback cannot be parked out of reach."""
    text = (
        "## The `/goal` Orchestration Workflow\n\n"
        "Every substantive request is driven through the `/goal` pipeline.\n\n"
        "## Elsewhere\n\n"
        "Prompt the phase blocks `sub1`-`sub4`, or work from the phase table.\n"
    )
    findings = check_fallback_completeness(text, GOAL_ONLY)
    assert findings, "a fallback in another section covered the `/goal` occurrence"
    assert any("goal-slash-command" in f and "line 3" in f for f in findings), findings
    assert not any("Elsewhere" in f and "no non-Hermes fallback" in f for f in findings), findings

    # And a row-scoped occurrence is satisfied by its own row.
    row = (
        "| Pipeline invocation | `/goal <request>` (Hermes-only) | prompt the phases in order |\n"
    )
    assert check_fallback_completeness(row, GOAL_ONLY) == [], check_fallback_completeness(
        row, GOAL_ONLY
    )
