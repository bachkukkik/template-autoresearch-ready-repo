"""Unit tier — the small, evidence-backed fixes of the issue sweep (PRD 33).

IDs: AC-SWP-001, AC-SWP-002, AC-SWP-010, AC-SWP-011 — the dependabot path, the
PR-Agent 0.51.0 pin with its tuning file, and the adopter numbering band (#69).

Hermetic: tracked-file reads, one `shutil.copytree` into `tmp_path` and the
stdlib only — no subprocess, no network, no service import.
"""
import re
import shutil
from pathlib import Path

from test_veteran_register import (
    TEMPLATE_PRD_NUMBERS,
    check_numbering_policy,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPENDABOT = REPO_ROOT / ".github" / "dependabot.yml"
PR_AGENT_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "pr-agent.yml"
PR_AGENT_TOML = REPO_ROOT / ".pr_agent.toml"
ADOPTING = REPO_ROOT / "ADOPTING.md"
PRD_DIR = REPO_ROOT / "docs" / "prd"

PR_AGENT_VERSION = "v0.51.0"
# PR-Agent 0.51.0 release notes: "/improve now runs /review … most
# [pr_code_suggestions] settings are ignored" — the whole section is dead
# weight at this pin, so the tuning file must not carry it. Keyed by section
# name to the release-note clause that retired it.
IGNORED_SECTIONS = {
    "pr_code_suggestions":
        "0.51.0's /improve runs /review, so its settings are ignored",
}


#: The keys PR-Agent v0.51.0's `pr_agent/settings/configuration.toml`
#: defines, for the sections this repo tunes. Vendored, not fetched: a unit
#: test never touches the network, and the list changes only when the pin
#: does. A knob — commented or live — outside its section is a setting the
#: pinned release ignores, which is how `suggestions_score_threshold` survived
#: as documentation for a release that dropped it.
PINNED_KEYS = {
    "config": frozenset({
        "add_user_to_requests", "additional_reasoning_effort_models",
        "ai_timeout", "allow_dynamic_context", "bot_display_name",
        "bot_user_indicators", "branch_issue_regex",
        "claude_adaptive_thinking_models_override",
        "claude_extended_thinking_models_override", "cli_mode",
        "custom_comment_footer", "custom_model_max_tokens",
        "custom_reasoning_model", "description_issue_regex",
        "disable_auto_feedback", "duplicate_prompt_examples",
        "enable_ai_metadata", "enable_auto_approval",
        "enable_claude_adaptive_thinking",
        "enable_claude_extended_thinking", "enable_per_directory_settings",
        "extended_thinking_budget_tokens",
        "extended_thinking_max_output_tokens", "extra_config_url",
        "extract_issue_from_branch", "fallback_models", "git_provider",
        "global_settings_repo", "http_request_timeout",
        "ignore_language_framework", "ignore_pr_authors",
        "ignore_pr_labels", "ignore_pr_source_branches",
        "ignore_pr_target_branches", "ignore_pr_title",
        "ignore_repositories", "image_input_token_allowance",
        "include_pr_labels", "is_auto_command", "large_patch_policy",
        "log_level", "max_commits_tokens", "max_description_tokens",
        "max_extra_lines_before_dynamic_context", "max_model_tokens",
        "max_output_tokens", "max_webhook_request_body_bytes", "model",
        "model_token_count_estimate_factor", "no_temperature_models",
        "num_retries", "output_relevant_configurations", "output_run_cost",
        "output_run_details", "patch_extension_skip_types",
        "patch_extra_lines_after", "patch_extra_lines_before",
        "per_directory_settings_max_files",
        "per_directory_settings_max_tree_pages",
        "persistent_inline_comments", "propagate_command_errors",
        "publish_output", "publish_output_progress", "reaction_on_failure",
        "reaction_on_start", "reaction_on_success", "reasoning_effort",
        "repo_context_expand_imports", "repo_context_files",
        "repo_context_from_default_branch", "repo_context_max_glob_matches",
        "repo_context_max_lines", "repo_context_max_sibling_files",
        "repo_context_sibling_namespaces", "repo_context_sibling_repos",
        "response_language", "restricted_mode",
        "retry_same_model_on_length", "retry_same_model_on_timeout",
        "secret_provider", "seed", "skip_keys", "skip_unchanged_diff",
        "system_instructions", "temperature", "use_extra_bad_extensions",
        "use_global_settings_file", "use_group_settings_file",
        "use_repo_settings_file", "verbosity_level",
    }),
    "pr_reviewer": frozenset({
        "enable_help_text", "enable_intro_text", "enable_large_pr_chunking",
        "enable_review_coverage_footer", "enable_review_labels_effort",
        "enable_review_labels_security", "enable_risk_checks",
        "extra_instructions", "extra_risky_shapes", "final_update_message",
        "inline_key_issues", "max_changed_lines", "max_commits_per_review",
        "max_number_of_calls", "max_previous_findings_chars",
        "min_finding_confidence", "minimal_commits_for_incremental_review",
        "minimal_minutes_for_incremental_review", "num_max_findings",
        "per_commit_review", "persistent_comment",
        "persistent_finding_state", "publish_error_details",
        "publish_merge_recommendation_status",
        "publish_output_no_suggestions", "publish_review_failure_comment",
        "require_all_thresholds_for_incremental_review",
        "require_artifact_findings", "require_can_be_split_review",
        "require_estimate_contribution_time_cost",
        "require_estimate_effort_to_review", "require_failure_modes",
        "require_merge_recommendation", "require_priority_files",
        "require_risk_assessment", "require_score_review",
        "require_security_review", "require_tests_review",
        "require_ticket_analysis_review", "require_todo_scan",
        "review_heading", "sensitive_paths",
        "show_previous_findings_summary", "structural_reach_input_file",
    }),
    "pr_description": frozenset({
        "add_original_user_description", "async_ai_calls",
        "collapsible_file_list", "collapsible_file_list_threshold",
        "enable_help_comment", "enable_help_text",
        "enable_large_pr_handling", "enable_pr_description",
        "enable_pr_diagram", "enable_pr_type",
        "enable_semantic_files_types", "extra_instructions",
        "file_table_collapsible_open_by_default", "final_update_message",
        "generate_ai_title", "include_generated_by_header", "max_ai_calls",
        "pr_diagram_direction", "pr_diagram_direction_threshold",
        "publish_description_as_comment",
        "publish_description_as_comment_persistent", "publish_labels",
        "use_description_markers",
    }),
}

def _read(path):
    assert path.is_file(), f"{path.relative_to(REPO_ROOT)} is missing"
    return path.read_text(encoding="utf-8")


def _updates(text):
    """`[(ecosystem, directory)]` from dependabot.yml, parsed as text.

    One `- package-ecosystem:` line opens an entry and the `directory:` line
    that follows belongs to it. Text, not YAML: the file has three fixed keys
    per entry, and the stdlib must be enough (AC-SWP-001).
    """
    entries = []
    for line in text.splitlines():
        ecosystem = re.match(r"\s*-?\s*package-ecosystem:\s*(\S+)", line)
        if ecosystem:
            entries.append([ecosystem.group(1), None])
            continue
        directory = re.match(r"\s*directory:\s*(\S+)", line)
        if directory and entries:
            entries[-1][1] = directory.group(1)
    return [tuple(entry) for entry in entries]


def test_ac_swp_001_every_docker_entry_names_a_directory_with_a_dockerfile():
    """AC-SWP-001: the docker entry names `/autoresearch/service` (where the
    Dockerfile is), and every docker entry's directory holds a `Dockerfile` —
    a directory without one makes every dependabot run fail."""
    entries = _updates(_read(DEPENDABOT))
    assert entries, "dependabot.yml declares no update entries"
    docker = [directory for ecosystem, directory in entries
              if ecosystem == "docker"]
    assert docker, "dependabot.yml declares no docker entry (AC-QC-006)"
    assert "/autoresearch/service" in docker, (
        f"the docker entry must scan /autoresearch/service — the only "
        f"directory holding the service Dockerfile — got {docker} "
        "(AC-SWP-001)"
    )
    missing = [
        directory for directory in docker
        if not (REPO_ROOT / directory.lstrip("/") / "Dockerfile").is_file()
    ]
    assert not missing, (
        f"docker director{'y' if len(missing) == 1 else 'ies'} with no "
        f"Dockerfile: {missing}. Dependabot runs against the directory named "
        "here, so a docker entry pointing at a tree without one fails every "
        "scheduled run (AC-SWP-001)"
    )


def _toml_knobs(text):
    """`[(section, key)]` for every `key = value` line, commented or live.

    A commented knob is documentation an adopter uncomments, so a name the
    pinned release does not define is a trap that never runs in CI. The key
    starts with a letter, which keeps a prose comment carrying an arithmetic
    aside (`# 32000 = this gateway's window`) out of the scan (AC-SWP-002).
    """
    section = None
    knobs = []
    for line in text.splitlines():
        header = re.match(r"^\s*\[([^\]]+)\]", line)
        if header:
            section = header.group(1).strip()
            continue
        key = re.match(r"^#?\s*([a-z][a-z0-9_]*)\s*=", line)
        if key and section:
            knobs.append((section, key.group(1)))
    return knobs


def test_ac_swp_002_no_section_the_pinned_release_ignores():
    """AC-SWP-002: `.pr_agent.toml` carries no section the pinned release
    ignores, no knob the pinned release does not define, names the release's
    new token default, and the workflow's pin comment says `v0.51.0`."""
    text = _read(PR_AGENT_TOML)
    sections = re.findall(r"^\[([^\]]+)\]\s*$", text, re.M)
    dead = sorted(set(sections) & set(IGNORED_SECTIONS))
    assert not dead, (
        f"section(s) {dead} are ignored by PR-Agent {PR_AGENT_VERSION} "
        f"({'; '.join(IGNORED_SECTIONS[s] for s in dead)}). Move the knob to "
        "the section that replaced it, or drop the section with a comment "
        "naming the release that retired it (AC-SWP-002)"
    )
    unknown = set()
    for section, key in _toml_knobs(text):
        if section not in PINNED_KEYS:
            unknown.add(f"[{section}]")
        elif key not in PINNED_KEYS[section]:
            unknown.add(f"[{section}] {key}")
    assert not unknown, (
        f".pr_agent.toml sets knob(s) {sorted(unknown)} that PR-Agent "
        f"{PR_AGENT_VERSION} does not define in that section. A commented knob "
        "is documentation an adopter will uncomment, so a retired name is a "
        "setting that silently does nothing — use the key the pinned release "
        "defines, or drop the line (AC-SWP-002)"
    )
    assert "256000" in text, (
        f".pr_agent.toml must state PR-Agent {PR_AGENT_VERSION}'s new "
        "default (max_model_tokens 256000, was 32000) beside the reason this "
        "repo pins a smaller gateway window (AC-SWP-002)"
    )
    workflow = _read(PR_AGENT_WORKFLOW)
    uses = [line for line in workflow.splitlines() if "uses:" in line]
    assert len(uses) == 1, f"expected one `uses:` line, got {uses}"
    assert re.search(rf"#\s*{PR_AGENT_VERSION}\s*$", uses[0]), (
        f"the action's pin comment must name {PR_AGENT_VERSION} so the bump "
        f"is readable: {uses[0].strip()!r} (AC-SWP-002)"
    )


def _prd_copy(tmp_path):
    """A throwaway copy of `docs/prd`, so an adopter's file never touches
    this tree."""
    copy = tmp_path / "prd"
    shutil.copytree(PRD_DIR, copy)
    return copy


def test_ac_swp_010_an_adopter_prd_above_fifty_is_allowed(tmp_path):
    """AC-SWP-010 (#69): on an inherited checkout that also holds an
    adopter's `50-adopter-thing.md`, the numbering check reports nothing —
    the reservation binds the template's own numbers, not the adopter's."""
    copy = _prd_copy(tmp_path)
    (copy / "50-adopter-thing.md").write_text("# adopter\n", encoding="utf-8")
    findings = check_numbering_policy(
        ADOPTING.read_text(encoding="utf-8"), prd_dir=copy
    )
    assert findings == [], (
        f"an adopter file numbered 50 must not be a finding: {findings}. #69: "
        "the check used to scan every file on disk, so an adopter's first PRD "
        "was red by construction (AC-SWP-010)"
    )


def test_ac_swp_011_a_template_number_in_the_adopter_band_fails(tmp_path):
    """AC-SWP-011 (#69): the guard still bites — a template PRD renumbered to
    `50`, a template-owned number declared at `50`, and a file squatting the
    reserved `01`-`49` band are each reported."""
    copy = _prd_copy(tmp_path)
    moved = sorted(copy.glob("32-*.md"))[0]
    moved.rename(copy / f"50-{moved.name[3:]}")
    renumbered = check_numbering_policy(
        ADOPTING.read_text(encoding="utf-8"), prd_dir=copy
    )
    assert any("32" in finding for finding in renumbered), (
        f"a template PRD moved from 32 to 50 must be reported: {renumbered} "
        "(AC-SWP-011)"
    )

    declared = check_numbering_policy(
        ADOPTING.read_text(encoding="utf-8"), prd_dir=copy,
        own=TEMPLATE_PRD_NUMBERS + (50,),
    )
    assert any("50" in finding and "at or above" in finding
               for finding in declared), (
        f"a template-owned number at 50 is the template squatting the "
        f"adopter band and must be reported: {declared} (AC-SWP-011)"
    )

    squat = copy / "34-adopter-in-the-reserved-band.md"
    squat.write_text("# mine\n", encoding="utf-8")
    findings = check_numbering_policy(
        ADOPTING.read_text(encoding="utf-8"), prd_dir=copy
    )
    assert any("34" in finding for finding in findings), (
        f"a file numbered inside the reserved 01-49 band that the template "
        f"does not own must be reported: {findings} (AC-SWP-011)"
    )
