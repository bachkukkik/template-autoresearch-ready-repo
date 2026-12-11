"""The workloads the service may execute, and where they live (PRD-24 SC2/SC4).

A workload is **bundled**: the caller names one and the service copies it into a
per-job repo. No request field is a directory, so a caller can never point the
service at host code — the allowlist is the declared target profiles under
``autoresearch/targets/`` (PRD 22), one ``<name>.json`` per name, and a name that
is not declared there is a ``ValueError`` (REST 400).

Each profile is the engine's run configuration for the bundled source tree: the
verify and guard commands, the metric, the direction, the scope the agent may
edit, the files that must not change. PRD 32 SC-lpd-17 moved that specification
out of this module and into the profile — validated by ``target.py``, the one
PRD 22 validator — so a new profile is a new workload with no code change.

Two profile keys are read here and nowhere else. ``commands`` says what this
service executes against a copied workload repo (``python3 -m train``), which is
not the CLI plan's referee-derived ``--verify``: PRD 22 derives that, and
``engine_argv`` never sees ``commands``. ``noise_floor`` is seeded only when the
profile declares it; an omitted floor is the engine's own default, not a second
opinion invented here.

A refusal is rendered verbatim as the REST 400's ``detail``, so every message
here names the workload and the reason — never a path on this server.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

#: File types copied from a workload source dir into a run repo. ``.md`` is
#: included because a workload may ship a ``program.md`` of standing
#: instructions; nothing else in a workload dir is executable code.
COPY_SUFFIXES = (".py", ".md")

#: Default bound on one verify/guard run, in seconds (the research runner's old
#: ``RESEARCH_RUN_TIMEOUT`` budget, now handed to the engine as a timeout).
DEFAULT_RUN_TIMEOUT = 30.0

#: The engine's own default (``engine/autoresearch/config.py``): a profile that
#: declares no ``noise_floor`` gets exactly what ``autoresearch init`` would
#: record, never a second number. A test pins the two together.
DEFAULT_NOISE_FLOOR = 0.01

#: Where a deployment declares its own profile set (default: beside the source).
TARGETS_ENV = "RESEARCH_TARGETS_DIR"

_TARGET_MODULE: ModuleType | None = None


def resolve_workload_dir() -> Path:
    """Locate the bundled contract source tree.

    Priority:
      1. ``$RESEARCH_WORKLOAD_DIR`` — explicit override (a custom workload).
      2. ``<autoresearch-root>/contract`` — source checkout: the engine, the
         contract and the service share one root (``autoresearch/``).
      3. ``/app/contract`` — the image's COPY of the contract, and the compose
         read-only mount, which is where it resolves when the package is
         installed instead of imported from the source tree.
    """
    env_dir = os.environ.get("RESEARCH_WORKLOAD_DIR")
    if env_dir:
        return Path(env_dir)
    here = Path(__file__).resolve()
    for candidate in (here.parents[2] / "contract", Path("/app/contract")):
        if candidate.is_dir() and (candidate / "prepare.py").is_file():
            return candidate
    return here.parents[1] / "workload"


def _package_root() -> Path:
    """The ``autoresearch/`` root the validator ships in — source tree or image.

    In a checkout the service package sits under ``autoresearch/service/``, so
    the root is two parents up; in the image the distribution is installed into
    a venv and the sources are copied to ``/app``. Same two candidates as
    ``resolve_workload_dir``, resolved by the file the validator needs.
    """
    here = Path(__file__).resolve()
    for candidate in (here.parents[2], Path("/app")):
        if (candidate / "target" / "target.py").is_file():
            return candidate
    return here.parents[2]


def _validator() -> ModuleType:
    """PRD 22's validator (``target.py``), loaded by path and cached.

    By path, not by a package import: ``target.py`` is a standalone module — its
    own CLI loads it the same way — and the service must not require the target
    tree to be an importable package.
    """
    global _TARGET_MODULE
    if _TARGET_MODULE is None:
        path = _package_root() / "target" / "target.py"
        spec = importlib.util.spec_from_file_location("_autoresearch_target", path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load the target validator from {path}")
        module = importlib.util.module_from_spec(spec)
        # Register before exec: `dataclasses` resolves a class's annotations
        # through ``sys.modules[cls.__module__]``, so an unregistered module
        # makes every ``@dataclass`` in target.py raise.
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _TARGET_MODULE = module
    return _TARGET_MODULE


def resolve_targets_dir() -> Path:
    """Locate the declared target profiles — the workload allowlist.

    Priority:
      1. ``$RESEARCH_TARGETS_DIR`` — explicit override (a deployment's own set).
      2. ``<autoresearch-root>/targets`` — the source checkout.
      3. ``/app/targets`` — the image's COPY, and the compose read-only mount.
    """
    env_dir = os.environ.get(TARGETS_ENV)
    if env_dir:
        return Path(env_dir)
    for candidate in (_package_root() / "targets", Path("/app/targets")):
        if candidate.is_dir() and any(candidate.glob("*.json")):
            return candidate
    return _package_root() / "targets"


def _public(message: object) -> str:
    """A refusal as the API may show it: names and reasons, not server paths.

    The REST layer renders a ``ValueError`` verbatim as the 400's ``detail``
    (``main._bad_request``), so a message carrying ``/app/targets/...`` would
    hand the caller this deployment's filesystem layout. Each of the service's
    roots is reduced to the role it plays; the file *name* survives.
    """
    text = str(message)
    for root, role in (
        (resolve_targets_dir(), "targets"),
        (resolve_workload_dir(), "workload"),
        (_package_root(), "autoresearch"),
    ):
        text = text.replace(str(root), role)
    return text


def run_timeout() -> float:
    """Wall-clock bound for one verify/guard run (``RESEARCH_RUN_TIMEOUT``).

    Read per call, not at import, so a test — or an operator changing the
    budget — changes the next run rather than the next process.
    """
    return float(os.environ.get("RESEARCH_RUN_TIMEOUT", DEFAULT_RUN_TIMEOUT))


@dataclass(frozen=True)
class Workload:
    """One bundled research workload and the engine config it implies."""

    name: str
    source_dir: Path
    verify: str
    metric_name: str
    direction: str
    scope: tuple[str, ...]
    guard: str | None = None
    noise_floor: float = DEFAULT_NOISE_FLOOR
    protect: tuple[str, ...] = ()
    program: str | None = None


def _is_workload_profile(path: Path, commands_key: str) -> bool:
    """A workload profile states what it runs; a harness profile derives it.

    PRD 22's ``example`` profile is a harness stub whose verify is built from a
    referee *outside* the tree — there is nothing for the service to copy and
    run. A profile that declares ``commands`` says what it executes against a
    copied workload repo, so it is a workload; one that does not is left to the
    profile CLI, which is where a harness round is planned.

    Malformed JSON is not a profile at all, so it is not listed; a file that
    declares ``commands`` and is invalid *elsewhere* is listed and refused by
    name at lookup — two failures, two paths, both documented on
    ``known_workloads``.
    """
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(profile, dict) and isinstance(profile.get(commands_key), dict)


def known_workloads() -> tuple[str, ...]:
    """The names accepted by the API (``run_start``'s ``workload``).

    The declared profiles under ``autoresearch/targets/`` are the allowlist: a
    profile becomes a workload by declaring its ``commands``, with no code
    change here.

    A profile that declares ``commands`` but is otherwise invalid is still
    *listed* — it is refused, naming the validator's reasons, when it is looked
    up — so the failure is one 400 at request time rather than a silent omission
    an operator would have to guess at. A file that is not readable JSON is not a
    profile at all: it is neither listed nor reachable, and the operator sees a
    malformed file rather than a name the API advertises and then rejects.
    """
    root = resolve_targets_dir()
    commands_key = _validator().COMMANDS_KEY
    return tuple(
        path.stem
        for path in sorted(root.glob("*.json"))
        if _is_workload_profile(path, commands_key)
    )


def _declared() -> str:
    """The allowlist as one line, or ``none`` when nothing is declared."""
    return ", ".join(known_workloads()) or "none"


def _relative(paths, resolution) -> tuple[str, ...]:
    """Target-relative paths, deduplicated in declaration order."""
    seen: list[str] = []
    for path in paths:
        rel = resolution.relative(path)
        if rel not in seen:
            seen.append(rel)
    return tuple(seen)


def get_workload(name: str) -> Workload:
    """The bundled workload called ``name``; ``ValueError`` when it is not one.

    A declared-name hit, not a path join: ``../../etc`` and ``/tmp`` miss like
    any other unknown name, so no request can name a directory. The name is
    matched exactly — ``" contract "`` is not ``contract``, as before. A profile
    that is declared but invalid is refused by name with the validator's
    reasons, and the message never carries a path on this server (``_public``).
    """
    root = resolve_targets_dir()
    if not isinstance(name, str) or not name or name != name.strip():
        raise ValueError(f"unknown workload {name!r}; bundled workloads: {_declared()}")
    validator = _validator()
    source = resolve_workload_dir()
    try:
        profile = validator.load_profile(name, targets=root)
        resolution = validator.apply_profile(
            profile, source, path=validator.profile_path(name, root)
        )
    except validator.TargetError as exc:
        raise ValueError(
            f"unknown workload {name!r}; bundled workloads: "
            f"{_declared()} ({_public(exc)})"
        ) from exc
    if not resolution.ok:
        raise ValueError(
            f"workload {name!r} is not a usable target profile — "
            + "; ".join(_public(reason) for reason in resolution.reasons())
        )
    target_paths = resolution.target_paths
    program = (
        resolution.relative(target_paths["program"])
        if target_paths["program"]
        else None
    )
    # `commands` is what this service runs; the derived values are the CLI
    # plan's, used only when a command is not declared (PRD 22 stays the source
    # of the plan, and the profile states the service's own command once).
    commands = resolution.harness.get("commands") or {}
    spec: dict = {
        "verify": commands.get("verify") or resolution.harness["verify"],
        "guard": commands.get("guard") or resolution.harness["guard_command"] or None,
        "metric_name": resolution.harness["metric_name"],
        "direction": resolution.harness["direction"],
        "scope": _relative(
            [path for paths in target_paths["scopes"].values() for path in paths],
            resolution,
        ),
        "protect": _relative(target_paths["protected"], resolution),
        "program": program,
    }
    floor = resolution.harness.get("noise_floor")
    if floor is not None:
        spec["noise_floor"] = floor
    return Workload(name=resolution.name, source_dir=source, **spec)
