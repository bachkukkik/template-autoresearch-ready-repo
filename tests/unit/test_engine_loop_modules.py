"""The split loop modules — standalone imports and the re-export surface.

``loop`` was split into ``loop_core``, ``loop_git``, ``loop_budget``,
``loop_hypothesis`` and ``loop_resume`` so each file stays under the 40 KB
cap. Every name they define is re-exported by ``loop``, so this module is
the evidence for both halves of that contract: each half imports on its own
(no cycle back through the driver), and every shared name is the same object
rather than a copy. The pure helpers are then exercised directly, because a
module reached only through ``loop`` can rot unnoticed.
"""
import ast
import importlib
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ENGINE = Path(__file__).resolve().parents[2] / "autoresearch" / "engine"
# autoresearch/engine/ is not installed; the tests put it on sys.path themselves
# so `python3 -m pytest` works from the repo root with no install step.
sys.path.insert(0, str(ENGINE))

from autoresearch import loop as loop_mod

SPLIT = (
    "loop_core",
    "loop_git",
    "loop_budget",
    "loop_hypothesis",
    "loop_resume",
)


def _defined_names(module):
    """The names a module defines at top level: defs, classes and bindings.

    Imports are deliberately excluded: ``from . import gitops`` binds a name
    that belongs to another module, and the identity check is about what this
    module *owns*.
    """
    tree = ast.parse((ENGINE / "autoresearch" / f"{module}.py").read_text(
        encoding="utf-8"))
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target,
                                                            ast.Name):
            names.add(node.target.id)
    return names


def test_each_split_module_imports_without_loop():
    """AC-ENG-084: each split module imports in a fresh interpreter.

    ``loop`` imports all five, so an import of ``loop`` proves nothing about
    any one of them: a cycle from a helper back through the driver would be
    hidden by the driver already being in ``sys.modules``. Importing each
    module alone is the import graph the split claims to have.
    """
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ENGINE)
    for module in SPLIT:
        proc = subprocess.run(
            [sys.executable, "-c", f"import autoresearch.{module}"],
            capture_output=True, text=True, timeout=60, env=env,
        )
        assert proc.returncode == 0, f"{module}: {proc.stderr}"


def test_split_modules_reexport_identical_objects():
    """AC-ENG-085: every name a split module shares with ``loop`` is the same
    object, and each module shares at least one.

    A re-export that rebinds — a wrapper, a copied constant, a re-declared
    dataclass — would let ``loop``'s surface drift from the module the tests
    import, so identity is the assertion, not equality. The names come from
    the module's own source so a newly added helper cannot be missed.
    """
    for module in SPLIT:
        imported = importlib.import_module(f"autoresearch.{module}")
        shared = [name for name in sorted(_defined_names(module))
                  if hasattr(loop_mod, name)]
        assert shared, f"{module} shares no name with loop"
        for name in shared:
            assert getattr(loop_mod, name) is getattr(imported, name), (
                f"{module}.{name} is not the object loop re-exports"
            )


def test_loop_core_caps_a_log_tail_and_replays_the_ledger():
    """AC-ENG-086: ``_cap`` keeps the last N chars, and ``State.from_events``
    rebuilds the incumbent from baseline and keep events.

    The tail, not the head: an agent that prints a megabyte must not grow the
    ledger by a megabyte, and the lines that explain a death are the last ones.
    The replay rule is the same one a resumed run depends on.
    """
    assert loop_mod._cap("abcdef", limit=4) == "cdef"
    assert loop_mod._cap("abc", limit=4) == "abc"
    assert loop_mod._cap(None) == ""

    state = loop_mod.State.from_events([
        {"type": "baseline", "metric": 10.0, "commit": "a" * 40},
        {"type": "trial", "iteration": 1, "outcome": "discard"},
        {"type": "trial", "iteration": 2, "outcome": "keep",
         "metric": 7.5, "commit": "b" * 40},
    ])
    assert state.baseline["metric"] == 10.0
    assert state.incumbent == {"metric": 7.5, "commit": "b" * 40,
                               "values": []}
    assert state.next_iteration == 3


def test_loop_git_unlink_drops_candidates_but_not_state(tmp_path):
    """AC-ENG-087: ``_unlink`` deletes exactly the named candidates and never
    the engine's own state directory.

    ``.autoresearch/`` is the loop's bookkeeping, so a status path under it is
    not an agent edit and must survive every revert; a directory candidate is
    removed whole.
    """
    (tmp_path / "keep.txt").write_text("operator work\n", encoding="utf-8")
    (tmp_path / "drop.txt").write_text("agent work\n", encoding="utf-8")
    (tmp_path / "dir").mkdir()
    (tmp_path / "dir" / "nested.txt").write_text("x\n", encoding="utf-8")
    state = tmp_path / ".autoresearch"
    state.mkdir()
    (state / "run.json").write_text("{}\n", encoding="utf-8")

    cfg = SimpleNamespace(repo=str(tmp_path))
    loop_mod._unlink(
        cfg, ["drop.txt", "dir", ".autoresearch/run.json"])

    assert not (tmp_path / "drop.txt").exists()
    assert not (tmp_path / "dir").exists()
    assert (tmp_path / "keep.txt").exists()
    assert (state / "run.json").exists()


def test_loop_hypothesis_scores_the_sign_of_a_measured_movement():
    """AC-ENG-088: ``_signed_delta`` orients the movement and ``_sign_match``
    scores it, with no score for a zero or an unmeasured side.

    A prediction of zero, or a movement of zero, has no sign to agree with;
    an unknown direction is not guessed at.
    """
    assert loop_mod._signed_delta(8.0, 10.0, "lower") == 2.0
    assert loop_mod._signed_delta(8.0, 10.0, "higher") == -2.0
    assert loop_mod._signed_delta(None, 10.0, "lower") is None
    assert loop_mod._signed_delta(8.0, 10.0, "sideways") is None

    assert loop_mod._sign_match(1.5, 2.0) is True
    assert loop_mod._sign_match(-1.5, 2.0) is False
    assert loop_mod._sign_match(0, 2.0) is None
    assert loop_mod._sign_match(1.5, 0.0) is None
