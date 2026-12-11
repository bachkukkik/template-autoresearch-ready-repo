"""Unit tier — the prose gates are opt-out. IDs: AC-SWP-050..052.

PRD 33 SC-swp-9 (#74): one `Machine gates` step ran three auditors together, so
an adopter mid-reflow who needed the 80-column audit off also lost the pyramid
gate. The step is split: the pyramid gate always runs, and the two prose audits
(`audit-chars.py`, `audit-size.py`) run unless the repository variable
`PROSE_GATES_ENABLED` is `false`. The two corpus-wide assertions in the audit
test files skip under the same switch; every synthetic audit test still runs.

Hermetic: ci.yml and ADOPTING.md are parsed as text (tests/requirements.txt
carries no YAML parser), the skip wiring is read from the audit modules' ASTs,
and one subprocess run observes the skip rather than assuming it.
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CI = REPO_ROOT / ".github" / "workflows" / "ci.yml"
ADOPTING = REPO_ROOT / "ADOPTING.md"

#: The exact condition the prose step carries: every value but 'false' runs.
PROSE_SWITCH = "vars.PROSE_GATES_ENABLED != 'false'"

#: The only two assertions that measure the real tree, so the only two that a
#: prose opt-out may skip — every synthetic audit test stays unconditional.
CORPUS_TESTS = (
    "tests/unit/test_audit_chars.py::test_chars_holds_on_real_repo",
    "tests/unit/test_audit_size.py::test_size_real_repo_is_within_adopted_cap",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _job_block(text: str, job: str) -> str:
    """The lines of one ``jobs:`` entry, up to the next 2-space key."""
    lines = text.splitlines()
    start = next(
        (i for i, line in enumerate(lines)
         if re.fullmatch(rf"  {re.escape(job)}:\s*", line)),
        None,
    )
    assert start is not None, f"ci.yml declares no `{job}:` job"
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if re.match(r"^  \S", lines[index]):
            end = index
            break
    return "\n".join(lines[start:end])


def _steps(block: str) -> list[str]:
    """One entry per ``- ...`` step of a job (the ``steps:`` header out)."""
    return re.split(r"\n      - ", block)[1:]


def _single_step(block: str, *needles: str) -> str:
    """The one step whose text contains every needle; more than one is a red."""
    hits = [step for step in _steps(block) if all(n in step for n in needles)]
    assert len(hits) == 1, (
        f"expected exactly one unit-job step running {needles}, "
        f"found {len(hits)}"
    )
    return hits[0]


def _run_tests(nodeids: tuple[str, ...], value: str):
    """Run one pytest selection with ``PROSE_GATES_ENABLED`` set to a value."""
    env = dict(os.environ)
    env.pop("PROSE_GATES_ENABLED", None)
    env["PROSE_GATES_ENABLED"] = value
    return subprocess.run(
        [sys.executable, "-m", "pytest", *nodeids, "-q", "-rs",
         "-p", "no:cacheprovider"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _skip_wiring(test_file: Path, test_name: str) -> tuple[str, str] | None:
    """``(condition, reason)`` of ``test_name``'s ``skipif``, or ``None``.

    Read from the AST, not by importing the module: a ``skipif`` condition is
    evaluated at import time, and pytest has already imported both audit
    modules by the time this runs, under whatever the ambient value was. A
    module-level constant that reads the variable is resolved to its own
    expression, so the check sees the env read either way (AC-SWP-052).
    """
    tree = ast.parse(_read(test_file))
    switches = {
        target.id: ast.unparse(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and "PROSE_GATES_ENABLED" in ast.unparse(node.value)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == test_name
    )
    for decorator in function.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        if "skipif" not in ast.unparse(decorator.func):
            continue
        condition = ast.unparse(decorator.args[0])
        condition = switches.get(condition, condition)
        if "PROSE_GATES_ENABLED" not in condition:
            continue
        reason = next(
            (ast.unparse(keyword.value) for keyword in decorator.keywords
             if keyword.arg == "reason"),
            "",
        )
        return condition, reason
    return None


def test_ac_swp_050_pyramid_gate_always_runs():
    """AC-SWP-050: the pyramid step carries no condition — it cannot opt out."""
    step = _single_step(_job_block(_read(CI), "unit"), "audit_pyramid.py")
    assert not re.search(r"^\s+if:", step, re.M), (
        "the pyramid gate step carries an `if:` — the prose opt-out must not "
        "reach the three foundations (SC-swp-9)"
    )


def test_ac_swp_050_prose_gates_run_unless_disabled():
    """AC-SWP-050: one separate step, both prose audits, the exact switch."""
    step = _single_step(
        _job_block(_read(CI), "unit"), "audit-chars.py", "audit-size.py",
    )
    conditions = re.findall(r"^\s+if:\s*(.+?)\s*$", step, re.M)
    assert conditions == [PROSE_SWITCH], (
        "the prose step must carry exactly "
        f"`if: {PROSE_SWITCH}` — found {conditions!r} (SC-swp-9)"
    )
    assert "audit-size.py" in step and "--max-kb" not in step, (
        "the prose step must run audit-size.py with no --max-kb flag: the "
        "40 KB policy IS the script default (SC-swp-10)"
    )


def test_ac_swp_051_unit_pytest_step_passes_the_switch():
    """AC-SWP-051: the corpus tests see the variable in the unit pytest step."""
    step = _single_step(_job_block(_read(CI), "unit"), "pytest tests/unit")
    assert "PROSE_GATES_ENABLED: ${{ vars.PROSE_GATES_ENABLED }}" in step, (
        "the unit pytest step does not pass PROSE_GATES_ENABLED, so the "
        "corpus assertions can never see the opt-out (SC-swp-9)"
    )


def test_ac_swp_051_adopting_names_the_switch():
    """AC-SWP-051/SC-swp-9: ADOPTING.md names the switch by the service."""
    text = _read(ADOPTING)
    assert "PROSE_GATES_ENABLED" in text, (
        "ADOPTING.md never names PROSE_GATES_ENABLED — an adopter cannot find "
        "the opt-out (SC-swp-9)"
    )
    assert "SERVICE_ENABLED" in text, "the service switch left ADOPTING.md"


def test_ac_swp_052_corpus_tests_skip_when_disabled():
    """AC-SWP-052: with the switch off, both real-tree assertions skip."""
    result = _run_tests(CORPUS_TESTS, "false")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 skipped" in result.stdout, (
        "the corpus assertions did not skip under PROSE_GATES_ENABLED=false:"
        "\n" + result.stdout
    )
    assert "PROSE_GATES_ENABLED" in result.stdout, (
        "the skip reason must name the switch:\n" + result.stdout
    )


def test_ac_swp_052_corpus_tests_are_wired_to_the_switch():
    """AC-SWP-052: both corpus tests skip on the variable, statically pinned.

    The earlier guard re-ran the corpus pair with the variable unset and
    demanded a green run — which is red on exactly the checkout the opt-out
    exists for (a tree mid-reflow), so the test defeated the switch. What
    must hold is the wiring: each corpus test carries a `skipif` that reads
    `PROSE_GATES_ENABLED` and compares it to `'false'`, so unset — the
    default — runs and `false` skips.
    """
    for nodeid in CORPUS_TESTS:
        test_file, _, test_name = nodeid.partition("::")
        wiring = _skip_wiring(REPO_ROOT / test_file, test_name)
        assert wiring is not None, (
            f"{nodeid} carries no `skipif` reading PROSE_GATES_ENABLED — the "
            "opt-out cannot reach the corpus assertion (AC-SWP-052)"
        )
        condition, reason = wiring
        assert re.search(r"""==\s*['"]false['"]""", condition), (
            f"{nodeid}'s skip condition {condition!r} is not an equality test "
            "against 'false', so any other value — including unset — must "
            "run: the switch is opt-OUT (AC-SWP-052)"
        )
        assert "PROSE_GATES_ENABLED" in reason, (
            f"{nodeid}'s skip reason {reason!r} does not name the switch, so a "
            "skipped corpus assertion is unattributable (AC-SWP-052)"
        )


def test_ac_swp_052_synthetic_audits_still_run_when_disabled():
    """AC-SWP-052: the opt-out reaches the corpus pair, never a synthetic."""
    node = ("tests/unit/test_audit_chars.py"
            "::test_chars_discriminates_and_exempts_markdown")
    result = _run_tests((node,), "false")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout, (
        "a synthetic audit test was skipped under the prose opt-out:\n"
        + result.stdout
    )
