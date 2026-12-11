"""Git worktree salvage: the loop's only ways back to the incumbent."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import List, Sequence

from . import gitops


def _unlink(cfg, paths: Sequence[str]) -> None:
    """Delete exactly these repo-relative paths, wherever the agent left them.

    The path is used *unresolved*: a symlink aimed outside the repo resolves to
    its target, which is outside the root, so resolving first skipped the link
    and left the tree dirty forever. Only the link's own directory is resolved —
    that is the check that the path really is inside the repository.
    """
    root = Path(cfg.repo).resolve()
    for rel in paths:
        if gitops.is_state_path(rel):
            continue  # the engine's own bookkeeping is never a candidate
        link = root / rel
        try:
            link.parent.resolve().relative_to(root)
        except (OSError, ValueError):
            continue
        try:
            if os.path.islink(link) or not link.is_dir():
                os.unlink(link)
            elif link.is_dir():
                shutil.rmtree(link)
        except OSError:
            continue


def _reset(cfg, commit: str, extra_untracked: Sequence[str] = ()) -> None:
    """Return the worktree to ``commit``.

    ``git reset --hard`` restores tracked files; ``git clean -fd`` is scoped to
    the declared scopes so the operator's unrelated untracked work is never
    removed. ``extra_untracked`` covers the cases that scoping cannot: a file the
    agent *created* outside the scope in this very iteration, or an ignored file
    it created *inside* the scope (ignored files are not ``git clean``ed without
    ``-x``, which would take the operator's ignored work too).
    """
    gitops.reset_hard(cfg.repo, commit)
    gitops.clean_scopes(cfg.repo, cfg.scope)
    _unlink(cfg, extra_untracked)


def _revert(cfg, commit: str, extra_untracked: Sequence[str] = ()) -> None:
    """The loop's **only** way back to the incumbent.

    Every non-keep outcome — agent error, scope or protected violation, guard
    failure, crash, discard, interrupt — ends here. Scoping ``git clean`` alone
    is not enough: a file the agent created outside the scope (or an ignored one
    inside it) would survive and the next invocation would refuse to start on a
    dirty tree. The tree was clean when the iteration began (``require_clean``),
    so every untracked path git reports now was created by this iteration and can
    be removed by name — anywhere outside ``.autoresearch/``.
    """
    paths = list(extra_untracked) + _untracked_new(cfg, gitops.status_paths(cfg.repo))
    _reset(cfg, commit, paths)


def _sweep_artifacts(cfg, before: Sequence[str]) -> None:
    """Remove untracked files verify/guard created since ``before``.

    Only untracked paths are touched — by this point the agent's work is
    committed, and a tracked file a verify modified is a candidate change, not an
    artifact. Without this, a verify that writes ``results.json`` would be
    attributed to the agent on the next iteration and every candidate would be
    rejected as a scope violation.
    """
    seen = set(before)
    new = [p for p in gitops.status_paths(cfg.repo) if p not in seen]
    if new:
        _unlink(cfg, _untracked_new(cfg, new))


def _untracked_new(cfg, paths: Sequence[str]) -> List[str]:
    """The subset of ``paths`` that git does not track (i.e. the agent created)."""
    out: List[str] = []
    for rel in paths:
        proc = gitops.git(
            cfg.repo, "ls-files", "--error-unmatch", "--", rel, check=False, timeout=30
        )
        if proc.returncode != 0:
            out.append(rel)
    return out
