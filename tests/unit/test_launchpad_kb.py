"""PRD 32 launchpad, knowledge-base tier. IDs: AC-LPD-001..005.

The kb re-grounding is a text contract, so these tests read the pages the way a
reader would: the capture exists and names the upstream facts, the entity page
quotes upstream's own wording, the forks page stops conflating two lists, and
the harvest page and its concept page cite each other with no scratch path.
"""

import re
from pathlib import Path

KB = Path(__file__).resolve().parents[2] / "kb"
RAW_ARTICLES = KB / "raw" / "articles"

# AC-LPD-002: a line that names one of the two spellings upstream does not use
# must also carry the page's own correction marker. A bare "not" is not enough.
CORRECTION_MARKERS = ("not upstream", "paraphrase", "not in the file")
UPSTREAM_PHRASES = ("git reset back to where you started", "bare `git commit`")

# AC-LPD-004: every kb file PRD 32 added or re-grounded. A tracked kb page may
# cite a container path only as a literal example, never an operator's own.
PRD32_KB = (
    RAW_ARTICLES / "2026-12-11-autoresearch-upstream-recheck.md",
    RAW_ARTICLES / "2026-12-11-downstream-arena-tribunal-harvest.md",
    KB / "concepts" / "challengeable-ruling.md",
    KB / "entities" / "karpathy-autoresearch.md",
    KB / "comparisons" / "autoresearch-platform-forks.md",
    KB / "index.md",
    KB / "log.md",
)


def _frontmatter(path):
    """Return the frontmatter fields of a raw source as a dict."""
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(), re.S)
    assert m, f"{path}: no YAML frontmatter"
    fields = {}
    for line in m.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def _capture(word):
    """The single 2026-12-11 raw capture whose name carries `word`."""
    hits = sorted(RAW_ARTICLES.glob(f"2026-12-11-*{word}*.md"))
    assert len(hits) == 1, f"expected one 2026-12-11 *{word}* capture: {hits}"
    return hits[0]


def _assert_no_scratch_path(paths):
    """A tracked page may not cite an ephemeral scratch path (funnel rule 6)."""
    for path in paths:
        text = path.read_text()
        assert "scratchpads/" not in text, f"{path}: cites a scratch path"


def _assert_no_host_path(paths):
    """A tracked page may not leak an absolute /home or /tmp path."""
    for path in paths:
        text = path.read_text()
        for marker in ("/home/", "/tmp/"):
            assert marker not in text, f"{path}: cites an absolute {marker} path"


def test_ac_lpd_001_upstream_recheck_capture():
    """AC-LPD-001: a 2026-12-11 upstream capture pins the sha, branch, issue."""
    path = _capture("upstream")
    fields = _frontmatter(path)
    assert "karpathy/autoresearch" in fields.get("source_url", ""), (
        f"{path}: source_url does not name karpathy/autoresearch"
    )
    body = path.read_text()
    for fact in ("228791fb499a", "agenthub", "#651"):
        assert fact in body, f"{path}: does not record {fact!r}"


def test_ac_lpd_002_entity_quotes_upstream_wording():
    """AC-LPD-002: the entity quotes upstream's discard, not the misquote."""
    path = KB / "entities" / "karpathy-autoresearch.md"
    text = path.read_text()
    for phrase in UPSTREAM_PHRASES:
        assert phrase in text, (
            f"{path}: does not state upstream's own wording {phrase!r}"
        )
    for number, line in enumerate(text.splitlines(), start=1):
        if "HEAD~1" in line or "commit -am" in line:
            assert any(marker in line for marker in CORRECTION_MARKERS), (
                f"{path}:{number}: renders an upstream misquote as fact — "
                "add a correction marker on the same line"
            )


def test_ac_lpd_003_forks_page_keeps_the_two_lists_apart():
    """AC-LPD-003: the forks page attributes no 153-entry list to yibie."""
    path = KB / "comparisons" / "autoresearch-platform-forks.md"
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        assert not ("153" in line and "awesome-autoresearch" in line), (
            f"{path}:{number}: conflates the two curated lists"
        )
        if "yibie" in line:
            assert "153" not in line, (
                f"{path}:{number}: attributes the 153 count to yibie"
            )


def test_ac_lpd_004_harvest_and_concept_page():
    """AC-LPD-004: the harvest is quoted and the concept page cites it."""
    harvest = _capture("harvest")
    body = harvest.read_text()
    for key in ("prev_sha256", "protocol_sha256"):
        assert key in body, f"{harvest}: does not quote {key!r}"
    for fact in ("b91b2bb", "season 47"):
        assert fact in body, f"{harvest}: does not record {fact!r}"
    assert "chain for 48 seasons" not in body, (
        f"{harvest}: repeats the fabricated chain maturity"
    )

    concept = KB / "concepts" / "challengeable-ruling.md"
    assert concept.is_file(), "kb/concepts/challengeable-ruling.md is missing"
    text = concept.read_text()
    assert harvest.name in text, f"{concept}: does not cite {harvest.name}"
    assert "challengeable-ruling.md" in (KB / "index.md").read_text(), (
        "kb/index.md does not list the new concept page"
    )
    _assert_no_scratch_path([harvest, concept, _capture("upstream")])
    _assert_no_host_path(PRD32_KB)


def test_ac_lpd_004b_concept_counts_eight_states():
    """AC-LPD-004b: the concept names the eight states, not nine."""
    concept = KB / "concepts" / "challengeable-ruling.md"
    text = concept.read_text()
    assert "nine states" not in text, (
        f"{concept}: still counts nine states; STATES in the fork's "
        "core/tribunal.py holds eight"
    )
    assert "eight states" in text, f"{concept}: does not state eight states"
    for state in ("filed", "steelmanned", "registered", "disproof",
                  "experimented", "ruled", "appealed", "final"):
        assert state in text, f"{concept}: does not name the {state!r} state"


def test_ac_lpd_005_adopting_section_names_what_is_proven():
    """AC-LPD-005: `ADOPTING.md` carries a `## Launchpad` section naming the
    proven core, the optional layers, the honest limit on the tribunal and the
    proof test an adopter runs first."""
    path = Path(__file__).resolve().parents[2] / "ADOPTING.md"
    text = path.read_text()
    assert "## Launchpad" in text, f"{path}: has no '## Launchpad' section"
    section = text.split("## Launchpad", 1)[1].split("\n## ", 1)[0]
    for term in ("program.md", "docs/02", "docs/17", "PRD 22", "chain.py",
                 "tribunal", "SERVICE_ENABLED", "test_launchpad_proof.py"):
        assert term in section, f"{path}: the Launchpad section omits {term!r}"
