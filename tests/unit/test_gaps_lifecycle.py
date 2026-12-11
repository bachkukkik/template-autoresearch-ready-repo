"""Gap lifecycle governance tests. ID: AC-FUN-021."""
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GAPS_DIR = REPO_ROOT / "docs" / "gaps"
ARCHIVE_DIR = GAPS_DIR / "_archive"
GITIGNORE = REPO_ROOT / ".gitignore"

# A gap file is `NN-slug.md`; docs/gaps/README.md carries no NN and is excluded.
GAP_FILE_RE = re.compile(r"^\d{2}.*\.md$")
STATUS_RE = re.compile(r"^\*\*Status:\*\* (\w+)\s*$", re.M)

# The contract docs/gaps/README.md fixes for a gap file, and the sections of
# README.md this check depends on (funnel rule 7; docs/gaps/README.md is the
# single statement of the lifecycle).
REQUIRED_GAP_SECTIONS = ("## Observation", "## Evidence", "## Impact", "## Resolution")
REQUIRED_README_SECTIONS = (
    "## Naming",
    "## Required sections",
    "## Lifecycle",
    "## Open gaps",
)
VALID_STATUSES = ("open", "resolved", "withdrawn")

# Closed gaps are local-only: `.gitkeep` is the one tracked file, and these two
# rules keep the rest out of git (docs/gaps/README.md rule 5).
ARCHIVE_TRACKED = "docs/gaps/_archive/.gitkeep"
ARCHIVE_IGNORE_RULES = (
    "docs/gaps/_archive/*",
    "!docs/gaps/_archive/.gitkeep",
)


def _gap_files(directory):
    """Sorted `NN-*.md` files directly in `directory`."""
    return sorted(p for p in directory.glob("*.md") if GAP_FILE_RE.match(p.name))


def _status(text):
    """The gap's `**Status:**` value, or None when the line is absent."""
    match = STATUS_RE.search(text)
    return match.group(1) if match else None


def _tracked_archive_files():
    """Every path git tracks under docs/gaps/_archive/, repo-relative."""
    proc = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", "docs/gaps/_archive"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"git ls-files failed (exit {proc.returncode}): {proc.stderr.strip()}"
    )
    return sorted(name for name in proc.stdout.split("\0") if name)


def test_gap_lifecycle():
    """AC-FUN-021: the gap machinery is present and real; every LIVE gap file
    carries the required sections and a Resolution; an open gap is listed in
    docs/gaps/README.md. A closed gap is local-only: exactly `.gitkeep` is
    tracked under docs/gaps/_archive/, whose contents `.gitignore` excludes."""
    readme = GAPS_DIR / "README.md"
    assert readme.is_file(), "docs/gaps/README.md is missing"
    readme_text = readme.read_text(encoding="utf-8")
    for section in REQUIRED_README_SECTIONS:
        assert section in readme_text, (
            f"docs/gaps/README.md lost its '{section}' section — the gap "
            "lifecycle contract (AGENTS.md funnel rule 7) is unenforced"
        )

    # The archive is the local home of every closed gap; only the placeholder
    # that keeps its directory in a fresh clone may enter git.
    assert (ARCHIVE_DIR / ".gitkeep").is_file(), (
        "docs/gaps/_archive/.gitkeep is missing — a fresh clone loses the "
        "archive directory"
    )
    tracked = _tracked_archive_files()
    assert tracked == [ARCHIVE_TRACKED], (
        "docs/gaps/_archive/ must track exactly .gitkeep, found: "
        f"{tracked} — a closed gap's record is its resolving PR, not the file"
    )

    ignore_rules = GITIGNORE.read_text(encoding="utf-8").splitlines()
    for rule in ARCHIVE_IGNORE_RULES:
        assert rule in [line.strip() for line in ignore_rules], (
            f".gitignore lost '{rule}' — a closed gap would re-enter git"
        )

    # Live gaps — legitimately zero today; the loop still runs, and still bites,
    # the moment one exists.
    for gap in _gap_files(GAPS_DIR):
        text = gap.read_text(encoding="utf-8")
        for section in REQUIRED_GAP_SECTIONS:
            assert section in text, f"{gap.name} is missing its '{section}' section"
        status = _status(text)
        assert status, f"{gap.name} carries no '**Status:**' line"
        assert status in VALID_STATUSES, (
            f"{gap.name} has Status '{status}' — expected one of {VALID_STATUSES}"
        )
        if status == "open":
            assert gap.name in readme_text, (
                f"open gap {gap.name} is not listed in docs/gaps/README.md"
            )
