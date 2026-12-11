"""Shared parsers for the harness-neutrality guard modules.

Split out of ``test_harness_neutrality.py`` so each AC group can live in its
own module under the 40 KB cap. Pure helpers: file reads and stdlib parsing.
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


AGENTS_MD = REPO_ROOT / "AGENTS.md"


README_MD = REPO_ROOT / "README.md"


FENCE_RE = re.compile(r"```.*?```", re.S)


TABLE_SPLIT_RE = re.compile(r"(?<!\\)\|")


SEPARATOR_RE = re.compile(r":?-{2,}:?")


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


SECTION_SPLIT_RE = re.compile(r"(?m)^##\s+")


# The four harnesses this template must serve at MINIMUM — a FLOOR, not the whole
# set. Codex CLI, Cursor, Gemini CLI and Aider are bound too, and the canonical
# four stay canonical: AC-HRN-004 asserts they are named, AC-HRN-016 asserts a
# harness beyond them is accepted when both documents carry it and reported when
# only the README does. Adding a harness therefore edits two documents, never a
# regex here. The patterns tolerate the spellings the documents actually use.
HARNESS_PATTERNS = {
    "Hermes": re.compile(r"\bhermes\b", re.I),
    "Claude Code": re.compile(r"claude\W{0,2}code", re.I),
    "opencode": re.compile(r"\bopencode\b", re.I),
    "DeepSeek / OpenAI-compatible": re.compile(r"deepseek[^\n|]*openai-compatible", re.I),
}


CANONICAL_HARNESSES = tuple(HARNESS_PATTERNS)


# The binding for a harness nobody columned: a generic/fallback column or row.
GENERIC_RE = re.compile(r"generic\s+fallback|anything\s+else", re.I)


# A README harness label pairs with a name in AGENTS.md — the two documents are
# one binding, not two lists. Link syntax and parentheticals are stripped, and a
# label carrying alternatives ("DeepSeek / OpenAI-compatible") pairs on its first
# alternative.
MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")


PARENTHETICAL_RE = re.compile(r"\([^)]*\)")


def blank_fenced_blocks(text):
    """Replace every fenced block with blank lines of the same shape.

    `strip_fenced_blocks` removes the fence and everything in it, which shifts
    every following line number. A finding that names the line it came from
    needs the numbering intact, so this variant blanks the content and keeps
    the newlines.
    """
    return FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def heading_region(text, title, level=2):
    """Body of the heading whose text is `title` at `level`, up to the next
    heading of the same or a higher level. Handles any level, so a `### `
    subsection is addressable where `section()` (level 2 only) is not."""
    lines = blank_fenced_blocks(text).splitlines()
    heads = [
        (i, len(m.group(1)), m.group(2).strip())
        for i, line in enumerate(lines)
        if (m := HEADING_RE.match(line))
    ]
    for i, head_level, head_text in heads:
        if head_level != level or head_text != title:
            continue
        end = next(
            (j for j, other_level, _ in heads if j > i and other_level <= level),
            len(lines),
        )
        return "\n".join(lines[i:end])
    return None


def prose_blocks(text):
    """The blank-line-separated blocks of a document, fences blanked."""
    return [
        block.strip()
        for block in re.split(r"\n\s*\n", blank_fenced_blocks(text))
        if block.strip()
    ]


def _agents_text():
    return AGENTS_MD.read_text(encoding="utf-8")


def harness_key(label):
    """The name a README harness label must be paired with in AGENTS.md.

    Link syntax and parentheticals are dropped and a label with alternatives
    pairs on its first alternative, so `[Gemini CLI](url)`,
    `Codex CLI` and `DeepSeek / OpenAI-compatible` reduce to `Gemini CLI`,
    `Codex CLI` and `DeepSeek`.
    """
    text = MARKDOWN_LINK_RE.sub(r"\1", label)
    text = text.split("/", 1)[0]
    text = PARENTHETICAL_RE.sub(" ", text).replace("`", " ")
    return re.sub(r"\s+", " ", text).strip()

def strip_fenced_blocks(text):
    """Remove fenced code blocks so a `|` table inside a fence is invisible."""
    return FENCE_RE.sub("", text)


def section(text, title):
    """Body of the `## <title>` section, up to the next level-2 heading."""
    for part in SECTION_SPLIT_RE.split(strip_fenced_blocks(text))[1:]:
        head, _, body = part.partition("\n")
        if head.strip() == title:
            return body
    return None


def parse_tables(text):
    """Every markdown table outside a fence, as {headers, rows} dicts.

    Each row is keyed by its HEADER text (plus `__label__` for its first
    cell), so a caller resolves a cell by what the column means and never by
    where it sits. A `\\|` inside a cell does not split the row.
    """
    tables = []
    current = None
    for line in strip_fenced_blocks(text).splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            current = None
            continue
        cells = [c.strip() for c in TABLE_SPLIT_RE.split(stripped[1:-1])]
        if cells and all(SEPARATOR_RE.fullmatch(c) for c in cells):
            continue  # the |---|---| separator row
        if current is None:
            current = {"headers": cells, "rows": []}
            tables.append(current)
            continue
        row = {"__label__": cells[0]}
        for header, cell in zip(current["headers"], cells):
            row[header] = cell
        current["rows"].append(row)
    return tables


def missing_harnesses(text, required=CANONICAL_HARNESSES):
    """The canonical harnesses a piece of text never names. Empty == all named."""
    return [name for name in required if not HARNESS_PATTERNS[name].search(text)]


def readme_harness_labels(readme_text):
    """The row labels of README.md's *Harness Support* table.

    Located by the `Harness` column header, never by position, and read off the
    fence-stripped text so a table inside a ``` fence is invisible.
    """
    readme = strip_fenced_blocks(readme_text)
    tables = [
        table
        for table in parse_tables(readme)
        if any(re.fullmatch(r"harness", header, re.I) for header in table["headers"])
    ]
    assert len(tables) == 1, (
        f"expected exactly one table with a `Harness` column in README.md, "
        f"found {len(tables)}"
    )
    return [row["__label__"] for row in tables[0]["rows"]]


def unpaired_harnesses(agents_text, labels):
    """README harness labels that AGENTS.md does not also name. Empty == paired.

    The pairing is the drift guard: a harness may be ADDED — the canonical four
    are a floor, not a closed set — but it must be added to both documents. A
    generic/fallback row is not a harness name and is skipped.
    """
    findings = []
    for label in labels:
        if not label.strip() or GENERIC_RE.search(label):
            continue
        key = harness_key(label)
        if not key:
            continue
        if not re.search(r"\b" + re.escape(key) + r"\b", agents_text, re.I):
            findings.append(
                f"{label!r} carries a row in README.md's Harness Support table but "
                "AGENTS.md never names it — add the harness to AGENTS.md too (a "
                "README-only row is drift), or drop the row"
            )
    return findings
