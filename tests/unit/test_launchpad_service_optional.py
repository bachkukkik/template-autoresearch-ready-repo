"""Unit tier — the service is an opt-in layer. IDs: AC-LPD-050..055.

PRD 32 SC-lpd-14..17 demote the REST/MCP service from a mandatory gate to an
optional layer: the real-world path is the CLI engine plus ``program.md``, the
core tiers run without the service's dependencies, CI gates on the service only
when the repository variable ``SERVICE_ENABLED`` is ``true``, and the service's
workload allowlist is the set of PRD 22 target profiles under
``autoresearch/targets/`` rather than a hard-coded dict.

Hermetic and core-only on purpose: the module imports nothing from fastapi,
fastmcp, starlette, httpx or ``autoresearch_service``, so an adopter who never
installs the ``service`` extra still runs this file green. ``workloads.py`` is
loaded by path because the service package itself may pull the framework in.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
README = REPO_ROOT / "README.md"
AGENTS = REPO_ROOT / "AGENTS.md"
CI = REPO_ROOT / ".github" / "workflows" / "ci.yml"
REQUIREMENTS = REPO_ROOT / "tests" / "requirements.txt"
SERVICE_REQUIREMENTS = REPO_ROOT / "tests" / "requirements-service.txt"
SERVICE_PKG = REPO_ROOT / "autoresearch" / "service" / "autoresearch_service"
TARGETS = REPO_ROOT / "autoresearch" / "targets"

#: The framework and the service package: importing any of these at module level
#: in a test module makes the whole file uncollectable without the service extra.
SERVICE_IMPORT_RE = re.compile(
    r"^[ \t]*(?:from|import)[ \t]+"
    r"(fastapi|fastmcp|starlette|uvicorn|apscheduler|pydantic|httpx"
    r"|autoresearch_service)\b",
    re.M,
)
CORE_FORBIDDEN = ("fastapi", "fastmcp", "uvicorn", "apscheduler", "httpx")
SERVICE_REQUIRED = ("fastapi", "uvicorn", "fastmcp", "apscheduler", "pydantic", "httpx")

#: The service-importing test modules this repo ships. Asserted as a lower bound
#: so a regex that silently matches nothing cannot pass the scan vacuously.
EXPECTED_SERVICE_MODULES = {
    "tests/integration/test_auth.py",
    "tests/integration/test_mcp_endpoints.py",
    "tests/unit/test_auth.py",
    "tests/unit/test_job_store.py",
    "tests/unit/test_routes.py",
    "tests/unit/test_runner.py",
    "tests/unit/test_service_engine.py",
    "tests/unit/test_startup_recovery.py",
    "tests/unit/test_workspace.py",
}

#: The fields ``get_workload("contract")`` returned before PRD 32 moved the
#: specification into a target profile — the equality AC-LPD-053 asserts.
OLD_CONTRACT = {
    "name": "contract",
    "verify": "python3 -m train",
    "guard": "python3 prepare.py",
    "metric_name": "val_bpb",
    "direction": "lower",
    "scope": ("train.py",),
    "noise_floor": 0.001,
    "protect": ("prepare.py",),
    "program": "program.md",
}


# ─── helpers ────────────────────────────────────────────────────────────────


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """The body of the first markdown section whose heading contains ``heading``.

    Runs to the next heading of the same or a higher level, so a ``###`` sub-block
    belongs to the ``##`` section it sits under. Fenced code is skipped while
    looking for that next heading — a shell comment is not a markdown heading.
    """
    lines = text.splitlines()
    start = next(
        (
            index
            for index, line in enumerate(lines)
            if line.startswith("#") and heading in line
        ),
        None,
    )
    assert start is not None, f"no markdown heading contains {heading!r}"
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    body: list[str] = []
    in_fence = False
    for line in lines[start + 1:]:
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
        elif not in_fence and line.startswith("#"):
            deeper = len(line) - len(line.lstrip("#"))
            if deeper <= level:
                break
        body.append(line)
    return "\n".join(body)


def _first_fence(text: str) -> str:
    """The first fenced code block in ``text`` (fences omitted)."""
    open_at = next((i for i, line in enumerate(text.splitlines())
                    if line.strip().startswith("```")), None)
    assert open_at is not None, "no fenced code block found"
    lines = text.splitlines()
    close_at = next((i for i in range(open_at + 1, len(lines))
                     if lines[i].strip().startswith("```")), None)
    assert close_at is not None, "the first fenced block is never closed"
    return "\n".join(lines[open_at + 1:close_at])


def _fences(text: str) -> list[list[str]]:
    """Every fenced block in ``text`` as its lines (the fences omitted)."""
    blocks: list[list[str]] = []
    current: list[str] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            if current is None:
                current = []
            else:
                blocks.append(current)
                current = None
            continue
        if current is not None:
            current.append(line)
    return blocks


def _fenced_lines(text: str) -> list[str]:
    """Every line inside every fenced block in ``text`` (the fences omitted)."""
    return [line for block in _fences(text) for line in block]


def _verb_at(lines: list[str], verb: str) -> int | None:
    """Index of the first command line (not a shell comment) naming ``verb``."""
    for index, line in enumerate(lines):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        if re.search(rf"\b{verb}\b", text):
            return index
    return None


def _requirement_names(path: Path) -> list[str]:
    """Package names in a requirements file, comments and specifiers removed."""
    names = []
    for raw in _read(path).splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        names.append(re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0].lower())
    return names


def _job_block(text: str, job: str) -> str:
    """The lines of one ``jobs:`` entry, from its key to the next 2-space key."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.fullmatch(rf"  {re.escape(job)}:\s*", line)), None)
    assert start is not None, f"ci.yml declares no `{job}:` job"
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if re.match(r"^  \S", lines[index]):
            end = index
            break
    return "\n".join(lines[start:end])


def _run_script(block: str) -> str:
    """The single ``run: |`` block of a job, dedented to column 0."""
    lines = block.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == "run: |"]
    assert len(starts) == 1, f"expected one `run: |` block, found {len(starts)}"
    index = starts[0]
    indent = len(lines[index]) - len(lines[index].lstrip())
    body = []
    for line in lines[index + 1:]:
        if line.strip() and (len(line) - len(line.lstrip())) <= indent:
            break
        body.append(line)
    script = textwrap.dedent("\n".join(body)).strip()
    assert script, "the qc-gate run block is empty"
    return script


def _run_gate(script: str, *, service: str, e2e: str) -> subprocess.CompletedProcess:
    """Run the qc-gate shell logic with one result matrix (no network, no act)."""
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "RESULT_UNIT": "success",
        "RESULT_INTEGRATION": "success",
        "RESULT_E2E": e2e,
        "RESULT_SECRET_SCAN": "success",
        "RESULT_DOCTRINE": "success",
        "RESULT_ZIZMOR": "success",
        "SERVICE_ENABLED": service,
    }
    return subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )


def _load_workloads():
    """``workloads.py`` by path — no import of the service package (or fastapi)."""
    path = SERVICE_PKG / "workloads.py"
    spec = importlib.util.spec_from_file_location("_launchpad_workloads", path)
    assert spec is not None and spec.loader is not None, f"cannot load {path}"
    module = importlib.util.module_from_spec(spec)
    # Register before exec: `dataclasses` reads annotations back through
    # ``sys.modules[cls.__module__]``, so an unregistered module cannot hold one.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _write_profile(directory: Path, name: str, **changes) -> Path:
    """A copy of the bundled contract profile renamed to ``name``, plus changes."""
    data = json.loads(_read(TARGETS / "contract.json"))
    data["name"] = name
    data.update(changes)
    path = directory / f"{name}.json"
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


# ─── AC-LPD-050: the real-world path is the primary entry ───────────────────


def test_ac_lpd_050_readme_leads_with_the_cli_path():
    """AC-LPD-050: Quick Start opens with the CLI + program.md path, no compose."""
    quick_start = _section(_read(README), "Quick Start")
    first = _first_fence(quick_start)
    assert "docker compose" not in first, (
        "README § Quick Start's first code block still starts the service; the "
        "real-world path (the CLI engine + program.md) must lead and the service "
        "belongs under 'Optional: service layer' (SC-lpd-14)"
    )
    assert "Optional: service layer" in quick_start, (
        "README § Quick Start has no 'Optional: service layer' subsection "
        "(SC-lpd-14)"
    )
    heading_at = next(
        line_number
        for line_number, line in enumerate(quick_start.splitlines())
        if "Optional: service layer" in line
    )
    compose_at = next(
        (
            line_number
            for line_number, line in enumerate(quick_start.splitlines())
            if "docker compose up" in line
        ),
        None,
    )
    assert compose_at is not None, "the compose start line is gone from Quick Start"
    assert compose_at > heading_at, (
        "`docker compose up` appears before the 'Optional: service layer' heading "
        "(SC-lpd-14)"
    )


def test_ac_lpd_050_quick_start_runs_init_then_run():
    """AC-LPD-050: the primary path is a sequence that runs, not a sketch.

    Two claims, both about a Quick Start a reader can paste: the first green
    run is the proof test (one command, no service, no model), and the adopter's
    own path initialises before it runs — `status` and `run` both exit 2 without
    an `init`, so an `init` line absent (or after) its `run` is a broken guide.
    """
    quick_start = _section(_read(README), "Quick Start")
    assert "test_launchpad_proof.py" in quick_start, (
        "README § Quick Start never names tests/integration/test_launchpad_proof.py — "
        "the first green run must be the one command that proves the loop end to end"
    )
    plan = next(
        (
            block
            for block in _fences(quick_start)
            if _verb_at(block, "init") is not None and _verb_at(block, "run") is not None
        ),
        None,
    )
    assert plan is not None, (
        "README § Quick Start has no code block that both initialises and runs; "
        "`run` and `status` exit 2 with no run configured (engine cli.py)"
    )
    init_at, run_at = _verb_at(plan, "init"), _verb_at(plan, "run")
    assert init_at is not None and run_at is not None, (
        "README § Quick Start's adopter block documents no `init` or no `run`"
    )
    assert init_at < run_at, (
        "README § Quick Start runs before it initialises — the adopter's block "
        "must be `init`, then `run`, then `status`"
    )
    replay = [line for line in plan if "--agent replay" in line]
    assert all("--replay" in line for line in replay), (
        "README § Quick Start passes `--agent replay` without `--replay FILE`; "
        "the engine refuses it (cli.py: --agent replay needs --replay FILE): "
        + "; ".join(replay)
    )


def test_ac_lpd_050b_agents_verification_core_first():
    """AC-LPD-050b (AGENTS.md half): the unconditional check is the test runner.

    The section's first line is the command list — `bash tests/run.sh` must come
    before any compose step, and that line must not open with compose. Wrapped
    across lines freely, so the order is asserted on the section's text, not on
    one physical line.
    """
    section = _section(_read(AGENTS), "Verification")
    run_at = section.find("bash tests/run.sh")
    compose_at = section.find("docker compose up")
    assert run_at != -1, "AGENTS.md § Verification no longer names `bash tests/run.sh`"
    assert compose_at == -1 or run_at < compose_at, (
        "AGENTS.md § Verification runs `docker compose up` before the test runner; "
        "`bash tests/run.sh` is the unconditional check and the compose steps are "
        "conditional on the service layer (SC-lpd-14)"
    )
    first = next(line for line in section.splitlines() if line.strip()).strip()
    assert re.match(r"^After (?:a |any )?change", first), (
        "AGENTS.md § Verification must open with the 'After a change:' command "
        f"list, found {first!r} (SC-lpd-14)"
    )
    assert not re.match(r"`?docker compose", first), (
        "AGENTS.md § Verification's 'After a change:' line begins with the compose "
        "command (SC-lpd-14)"
    )


# ─── AC-LPD-051: the core tiers carry no service dependency ─────────────────


def test_ac_lpd_051_core_requirements_carry_no_service_dep():
    """AC-LPD-051: tests/requirements.txt is the core-only list; the service's
    runtime deps live in tests/requirements-service.txt."""
    core = _requirement_names(REQUIREMENTS)
    assert core, "tests/requirements.txt is empty"
    assert "pytest" in core, "tests/requirements.txt must still carry pytest"
    leaked = [name for name in core if name in CORE_FORBIDDEN]
    assert leaked == [], (
        f"tests/requirements.txt still lists the service's deps: {leaked} — the "
        "core tiers must install and run without them (SC-lpd-15)"
    )
    assert SERVICE_REQUIREMENTS.is_file(), (
        "tests/requirements-service.txt is missing — the service's runtime deps "
        "have no home (SC-lpd-15)"
    )
    service = _requirement_names(SERVICE_REQUIREMENTS)
    missing = [name for name in SERVICE_REQUIRED if name not in service]
    assert missing == [], (
        f"tests/requirements-service.txt omits {missing} (SC-lpd-15)"
    )


def test_ac_lpd_051_service_test_modules_skip_before_importing():
    """AC-LPD-051: every module touching the service deps skips at module level."""
    found = {}
    for path in sorted((REPO_ROOT / "tests").rglob("*.py")):
        text = _read(path)
        match = SERVICE_IMPORT_RE.search(text)
        if match:
            found[path.relative_to(REPO_ROOT).as_posix()] = (text, match.start())
    missing = EXPECTED_SERVICE_MODULES - set(found)
    assert not missing, (
        f"the scan found no service import in {sorted(missing)} — the regex is "
        "stale, so the importorskip check below would pass vacuously"
    )
    offenders = []
    for name, (text, import_at) in found.items():
        skip_at = text.find("importorskip")
        if skip_at == -1 or skip_at > import_at:
            offenders.append(name)
    assert offenders == [], (
        f"these modules import a service dep before `pytest.importorskip`: "
        f"{offenders} — an adopter without the `service` extra must get skips, "
        "not collection errors (SC-lpd-15)"
    )


# ─── AC-LPD-052: CI gates on the service only when it is enabled ────────────


def test_ac_lpd_052_e2e_job_is_opt_in():
    """AC-LPD-052: the e2e job runs only when SERVICE_ENABLED is true."""
    block = _job_block(_read(CI), "e2e")
    assert re.search(r"^    if: vars\.SERVICE_ENABLED == 'true'\s*$", block, re.M), (
        "the e2e job carries no `if: vars.SERVICE_ENABLED == 'true'` — a fresh "
        "adopter's CI would build the service it never installed (SC-lpd-16)"
    )


def test_ac_lpd_052_qc_gate_accepts_skipped_e2e_only_when_disabled():
    """AC-LPD-052: skipped e2e passes only while the service is off, by matrix."""
    script = _run_script(_job_block(_read(CI), "qc-gate"))
    assert "SERVICE_ENABLED" in script, (
        "the qc-gate run script never reads SERVICE_ENABLED (SC-lpd-16)"
    )
    cases = [
        ("true", "skipped", False),   # enabled but skipped is a silent green
        ("false", "skipped", True),   # the layer is off: skipped is the contract
        ("false", "failure", False),  # any other non-success still fails
        ("true", "success", True),
        ("false", "success", True),
    ]
    for service, e2e, expected in cases:
        result = _run_gate(script, service=service, e2e=e2e)
        passed = result.returncode == 0
        detail = (result.stdout + result.stderr).strip().splitlines()[-1:] or [""]
        assert passed is expected, (
            f"SERVICE_ENABLED={service}, RESULT_E2E={e2e} -> exit "
            f"{result.returncode} ({detail[0]}); expected "
            f"{'pass' if expected else 'fail'} (SC-lpd-16)"
        )


# ─── AC-LPD-053..055: workloads come from target profiles ────────────────────


def test_ac_lpd_053_bundled_contract_is_a_profile_with_the_same_fields():
    """AC-LPD-053: get_workload('contract') is unchanged, now profile-backed."""
    workload = _load_workloads().get_workload("contract")
    actual = {
        "name": workload.name,
        "verify": workload.verify,
        "guard": workload.guard,
        "metric_name": workload.metric_name,
        "direction": workload.direction,
        "scope": tuple(workload.scope),
        "noise_floor": workload.noise_floor,
        "protect": tuple(workload.protect),
        "program": workload.program,
    }
    assert actual == OLD_CONTRACT, (
        "the bundled `contract` workload no longer matches the old _SPECS entry "
        f"(SC-lpd-17): {actual}"
    )
    assert workload.source_dir.resolve() == (REPO_ROOT / "autoresearch" / "contract")
    assert (TARGETS / "contract.json").is_file(), (
        "autoresearch/targets/contract.json is the workload's declared home (SC-lpd-17)"
    )


def test_ac_lpd_054_a_path_or_unknown_name_is_refused():
    """AC-LPD-054: lookup stays a declared-name hit — never a path join.

    Names are also matched exactly: a traversal, an absolute path, a NUL byte, a
    wrong-case spelling or a padded one all miss, so no request can widen the
    allowlist by how it spells a name.
    """
    workloads = _load_workloads()
    for name in (
        "../x",
        "/tmp",
        "nope",
        None,
        "contract/../contract",
        "CONTRACT",
        " contract ",
        "contract.json",
        "a\x00b",
        "",
    ):
        with pytest.raises(ValueError):
            workloads.get_workload(name)


def test_ac_lpd_054_a_refusal_names_no_server_path(monkeypatch, tmp_path):
    """AC-LPD-054: the 400's detail is a name and a reason, never a path here.

    The REST layer renders the ``ValueError`` verbatim (``main._bad_request``),
    so a message carrying this deployment's targets directory would hand a
    caller its filesystem layout for free.
    """
    _write_profile(tmp_path, "bad-floor", noise_floor=-1)
    monkeypatch.setenv("RESEARCH_TARGETS_DIR", str(tmp_path))
    workloads = _load_workloads()
    with pytest.raises(ValueError) as exc:
        workloads.get_workload("bad-floor")
    detail = str(exc.value)
    assert "bad-floor" in detail and "noise_floor" in detail
    assert str(tmp_path) not in detail, f"the 400 detail echoes a host path: {detail}"
    assert "/tmp/" not in detail and "/app/" not in detail


def test_ac_lpd_053_an_omitted_floor_is_the_engines_default(monkeypatch, tmp_path):
    """AC-LPD-053: an absent `noise_floor` mirrors the engine, not a new number.

    ``autoresearch init`` records ``config.DEFAULT_NOISE_FLOOR`` when no floor is
    given, so the service seeds exactly that; a second constant that happened to
    agree today would drift silently tomorrow.
    """
    from autoresearch import config as engine_config

    data = json.loads(_read(TARGETS / "contract.json"))
    data["name"] = "no-floor"
    data.pop("noise_floor")
    (tmp_path / "no-floor.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("RESEARCH_TARGETS_DIR", str(tmp_path))
    workloads = _load_workloads()
    assert workloads.DEFAULT_NOISE_FLOOR == engine_config.DEFAULT_NOISE_FLOOR
    assert (
        workloads.get_workload("no-floor").noise_floor
        == engine_config.DEFAULT_NOISE_FLOOR
    )


def test_ac_lpd_055_a_dropped_profile_is_a_workload(monkeypatch, tmp_path):
    """AC-LPD-055: a profile added to the directory becomes a workload.

    Decision (documented in ``workloads.known_workloads``): the directory is the
    allowlist, so a declared file is *listed* even when its contents are invalid;
    the validator's reasons surface as a ``ValueError`` at lookup, which the REST
    layer renders as its documented 400.
    """
    shutil.copy(TARGETS / "contract.json", tmp_path / "contract.json")
    _write_profile(tmp_path, "demo", metric_name="demo_metric")
    monkeypatch.setenv("RESEARCH_TARGETS_DIR", str(tmp_path))
    workloads = _load_workloads()

    assert "demo" in workloads.known_workloads(), (
        "a profile dropped into the targets directory did not become a workload — "
        "the allowlist is not the directory (SC-lpd-17)"
    )
    demo = workloads.get_workload("demo")
    assert demo.metric_name == "demo_metric"
    assert demo.verify == OLD_CONTRACT["verify"]
    assert workloads.get_workload("contract").noise_floor == OLD_CONTRACT["noise_floor"]


def test_ac_lpd_055_an_invalid_profile_is_refused_by_name(monkeypatch, tmp_path):
    """AC-LPD-055: a half-described profile never reaches a run.

    Valid JSON that declares a name and nothing else is *listed* (it is a file
    under the targets directory) and refused at lookup, naming itself — the
    documented 400, not a startup crash.
    """
    (tmp_path / "contract.json").write_text(
        json.dumps({"name": "broken"}), encoding="utf-8"
    )
    monkeypatch.setenv("RESEARCH_TARGETS_DIR", str(tmp_path))
    workloads = _load_workloads()
    assert "broken" not in workloads.known_workloads(), (
        "a profile that declares no `commands` is a harness profile, not a workload"
    )
    with pytest.raises(ValueError, match="broken"):
        workloads.get_workload("broken")
    with pytest.raises(ValueError, match="broken"):
        workloads.get_workload("broken.json")


def test_ac_lpd_055_malformed_json_is_not_a_listed_workload(monkeypatch, tmp_path):
    """AC-LPD-055: unreadable JSON is not a profile, so it is never advertised.

    ``_is_workload_profile`` returns False on a parse failure — the service
    lists names it could read and refuses the rest, rather than advertising a
    name whose lookup could only fail.
    """
    (tmp_path / "contract.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("RESEARCH_TARGETS_DIR", str(tmp_path))
    workloads = _load_workloads()
    assert workloads.known_workloads() == ()
    with pytest.raises(ValueError, match="contract"):
        workloads.get_workload("contract")


def test_ac_lpd_055_declared_but_invalid_is_listed_then_refused(monkeypatch, tmp_path):
    """AC-LPD-055: `commands` makes it a workload; a bad key makes it a 400.

    The distinction ``known_workloads`` documents: declaring ``commands`` is what
    puts a name in the allowlist, and a profile that does so but is invalid
    elsewhere surfaces as one refusal at lookup, naming the keys at fault.
    """
    _write_profile(tmp_path, "broken", noise_floor=-1)
    monkeypatch.setenv("RESEARCH_TARGETS_DIR", str(tmp_path))
    workloads = _load_workloads()
    assert "broken" in workloads.known_workloads()
    with pytest.raises(ValueError, match="noise_floor"):
        workloads.get_workload("broken")


def test_target_schema_validates_the_optional_service_keys(monkeypatch, tmp_path):
    """AC-LPD-053..055 (schema extension): the optional keys are validated.

    PRD 22's schema cannot express the service's verify/guard commands or a
    noise floor — neither is a path — so ``target.py`` accepts them as optional
    keys and refuses a malformed value by name.
    """
    shutil.copy(TARGETS / "contract.json", tmp_path / "contract.json")
    bad_floor = json.loads(_read(TARGETS / "contract.json"))
    bad_floor.update(name="bad-floor", noise_floor=-1)
    (tmp_path / "bad-floor.json").write_text(
        json.dumps(bad_floor), encoding="utf-8"
    )
    bad_command = json.loads(_read(TARGETS / "contract.json"))
    bad_command.update(name="bad-command", commands={"bogus": "python3 x"})
    (tmp_path / "bad-command.json").write_text(
        json.dumps(bad_command), encoding="utf-8"
    )
    monkeypatch.setenv("RESEARCH_TARGETS_DIR", str(tmp_path))
    workloads = _load_workloads()
    with pytest.raises(ValueError, match="noise_floor"):
        workloads.get_workload("bad-floor")
    with pytest.raises(ValueError, match="commands"):
        workloads.get_workload("bad-command")
