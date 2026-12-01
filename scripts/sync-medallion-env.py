#!/usr/bin/env python3
"""Sync gcp-foundation outputs into envs/<env>.compilation.json and GitHub env vars."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,29}$")
DATASET_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,1023}$")
LOCATION_RE = re.compile(r"^(?:us|eu|[a-z]+-[a-z0-9-]+)$")
POLICY_TAG_RE = re.compile(
    r"^projects/[a-z][a-z0-9-]{4,29}/locations/[a-z0-9-]+/taxonomies/[0-9]+/policyTags/[0-9]+$"
)
DATAFORM_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
DATAFORM_REPO_PATH_RE = re.compile(
    r"^projects/[a-z][a-z0-9-]{4,29}/locations/[a-z0-9-]+/repositories/[A-Za-z0-9_-]+$"
)
RELEASE_CONFIG_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
RELEASE_CONFIG_PATH_RE = re.compile(
    r"^projects/[a-z][a-z0-9-]{4,29}/locations/[a-z0-9-]+/repositories/[A-Za-z0-9_-]+/releaseConfigs/([A-Za-z0-9_-]+)$"
)
WIF_PROVIDER_RE = re.compile(
    r"^projects/[A-Za-z0-9-]+/locations/global/workloadIdentityPools/[A-Za-z0-9._-]+/providers/[A-Za-z0-9._-]+$"
)
SA_EMAIL_RE = re.compile(r"^[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
GCS_URI_RE = re.compile(r"^gs://[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]/[A-Za-z0-9._/@-]+$")
BU_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
BU_CURATED_VAR_RE = re.compile(r"^bu_[a-z][a-z0-9_]{0,31}_curated_(?:project|dataset)$")

CDC_LOOKBACK_DEFAULTS = {
    "dev": "7",
    "uat": "14",
    "prod": "30",
}


def unwrap_outputs(raw_obj: dict[str, Any]) -> dict[str, Any]:
    """Normalize Terraform output -json wrappers or flat JSON maps."""
    values: dict[str, Any] = {}
    for key, payload in raw_obj.items():
        if isinstance(payload, dict) and "value" in payload:
            if payload.get("sensitive") is True:
                continue
            val = payload.get("value")
        else:
            val = payload
        if val is not None:
            values[key] = val
    return values


def load_outputs_from_file(path: Path, label: str = "Outputs file") -> dict[str, Any]:
    """Read and parse a local Terraform outputs JSON file."""
    if not path.is_file():
        raise ValueError(f"{label} not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return unwrap_outputs(raw)


def load_outputs_from_gcs(gcs_uri: str, label: str = "outputs") -> dict[str, Any]:
    """Read Terraform outputs JSON from GCS via gcloud storage cat."""
    uri = gcs_uri.strip()
    if not GCS_URI_RE.fullmatch(uri):
        raise ValueError(f"Invalid GCS URI for {label}: {uri!r}")
    proc = subprocess.run(
        ["gcloud", "storage", "cat", uri],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"gcloud storage cat failed for {uri}: {detail}")
    raw = json.loads(proc.stdout)
    if not isinstance(raw, dict):
        raise ValueError(f"Expected a JSON object in {uri}")
    return unwrap_outputs(raw)


def validate_optional(value: str, pattern: re.Pattern[str], label: str) -> str:
    """Validate a non-empty string against pattern, returning stripped text."""
    cleaned = value.strip()
    if not cleaned:
        return ""
    if not pattern.fullmatch(cleaned):
        raise ValueError(f"Invalid {label}: {cleaned!r}")
    return cleaned


def first_str(outputs: dict[str, Any], *keys: str) -> str:
    """Return the first non-empty string value found among candidate keys."""
    for key in keys:
        val = outputs.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def parse_bool_flag(outputs: dict[str, Any], key: str, default: str) -> str:
    """Normalize optional boolean output to Dataform string 'true' or 'false'."""
    if key not in outputs:
        return default
    val = outputs[key]
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, str):
        lowered = val.strip().lower()
        if lowered in ("true", "false"):
            return lowered
    raise ValueError(f"Invalid boolean flag {key}: {val!r}")


def resolve_project_dataset_pair(
    raw_entry: Any,
    fallback_project: str,
    label: str,
) -> tuple[str, str]:
    """Extract and validate a (project_id, dataset_id) pair from dict or string."""
    project = ""
    dataset = ""

    if isinstance(raw_entry, dict):
        project = first_str(raw_entry, "project_id", "project", "database")
        dataset = first_str(raw_entry, "dataset_id", "dataset", "schema")
    elif isinstance(raw_entry, str):
        text = raw_entry.strip()
        if ":" in text:
            project, dataset = [part.strip() for part in text.split(":", 1)]
        elif "." in text:
            project, dataset = [part.strip() for part in text.split(".", 1)]
        else:
            dataset = text
            project = fallback_project.strip()
    elif raw_entry is not None:
        raise ValueError(f"Invalid {label} entry type: {type(raw_entry).__name__}")

    if not dataset and not project:
        return "", ""
    if not project or not dataset:
        raise ValueError(
            f"Incomplete {label} target: both project and dataset must be set (got project={project!r}, dataset={dataset!r})"
        )
    return (
        validate_optional(project, PROJECT_ID_RE, f"{label} project"),
        validate_optional(dataset, DATASET_ID_RE, f"{label} dataset"),
    )


def resolve_dataform_repo_path(outputs: dict[str, Any], etl_project: str, location: str) -> str:
    """Resolve full Dataform repository resource path from outputs."""
    raw_repo = first_str(outputs, "dataform_repository_id", "dataform_repository_name")
    if not raw_repo:
        return ""
    if raw_repo.startswith("projects/"):
        return validate_optional(raw_repo, DATAFORM_REPO_PATH_RE, "dataform_repository_id")
    repo_name = validate_optional(raw_repo, DATAFORM_REPO_NAME_RE, "dataform_repository_name")
    if not etl_project:
        raise ValueError("Cannot build DATAFORM_REPO_PATH without etl_compute_project_id or core_storage_project_id")
    repo_path = f"projects/{etl_project}/locations/{location}/repositories/{repo_name}"
    return validate_optional(repo_path, DATAFORM_REPO_PATH_RE, "DATAFORM_REPO_PATH")


def resolve_release_config_id(outputs: dict[str, Any], env: str) -> str:
    """Resolve short Dataform releaseConfig ID from outputs or environment default."""
    raw_release = first_str(outputs, "dataform_release_config_id", "dataform_release_config_name")
    if not raw_release:
        return f"{env}-main"
    path_match = RELEASE_CONFIG_PATH_RE.fullmatch(raw_release)
    if path_match:
        return path_match.group(1)
    return validate_optional(raw_release, RELEASE_CONFIG_ID_RE, "dataform_release_config_id")


def merge_bootstrap_outputs(
    outputs: dict[str, Any],
    bootstrap_outputs: dict[str, Any],
) -> dict[str, Any]:
    """Fill WIF provider and Dataform CI SA from 00-bootstrap only when unset."""
    merged = dict(outputs)
    if not first_str(outputs, "wif_provider_name", "gcp_wif_provider", "wif_provider"):
        boot_wif = first_str(bootstrap_outputs, "wif_provider_name")
        if boot_wif:
            merged["wif_provider_name"] = boot_wif

    ci_emails = outputs.get("ci_service_account_emails")
    existing_ci_sa = first_str(ci_emails, "dataform_ci") if isinstance(ci_emails, dict) else ""
    existing_sa = first_str(
        outputs,
        "dataform_ci_sa_email",
        "gcp_wif_service_account",
        "dataform_service_account_email",
    ) or existing_ci_sa

    if not existing_sa:
        boot_ci_emails = bootstrap_outputs.get("ci_service_account_emails")
        if boot_ci_emails is not None and not isinstance(boot_ci_emails, dict):
            raise ValueError("ci_service_account_emails in bootstrap outputs must be a JSON object")
        boot_sa = (
            first_str(boot_ci_emails, "dataform_ci")
            if isinstance(boot_ci_emails, dict)
            else ""
        ) or first_str(bootstrap_outputs, "dataform_ci_sa_email")
        if boot_sa:
            merged["dataform_ci_sa_email"] = boot_sa

    return merged


def normalize_bu_key(raw_key: str) -> str:
    """Normalize '<key>' or 'bu_<key>' to a validated lowercase BU slug."""
    cleaned = raw_key.strip()
    bu_key = cleaned[3:] if cleaned.startswith("bu_") else cleaned
    if not BU_KEY_RE.fullmatch(bu_key):
        raise ValueError(f"Invalid BU key in bu_curated_datasets: {raw_key!r}")
    return bu_key


def build_compilation_and_gh_vars(
    outputs: dict[str, Any],
    env: str,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Build validated Dataform compilation JSON and GitHub Environment variable map."""
    core_project = validate_optional(
        first_str(outputs, "core_storage_project_id", "core_project_id"),
        PROJECT_ID_RE,
        "core_storage_project_id",
    )
    if not core_project:
        raise ValueError("Missing required core_storage_project_id (or core_project_id) in foundation-outputs.json")

    bronze_project = validate_optional(
        first_str(outputs, "bronze_project_id") or core_project,
        PROJECT_ID_RE,
        "bronze_project",
    )
    silver_project = validate_optional(
        first_str(outputs, "silver_project_id") or core_project,
        PROJECT_ID_RE,
        "silver_project",
    )
    gold_project = validate_optional(
        first_str(outputs, "primary_gold_project_id", "gold_project_id"),
        PROJECT_ID_RE,
        "primary_gold_project_id",
    )
    if not gold_project:
        raise ValueError("Missing required primary_gold_project_id (or gold_project_id) in foundation-outputs.json")

    bronze_dataset = validate_optional(
        first_str(outputs, "bronze_dataset_id") or "bronze",
        DATASET_ID_RE,
        "bronze_dataset_id",
    )
    silver_dataset = validate_optional(
        first_str(outputs, "silver_dataset_id") or "silver",
        DATASET_ID_RE,
        "silver_dataset_id",
    )
    gold_dataset = validate_optional(
        first_str(outputs, "primary_gold_dataset_id", "gold_dataset_id") or "gold",
        DATASET_ID_RE,
        "primary_gold_dataset_id",
    )
    assertions_dataset = validate_optional(
        first_str(outputs, "assertions_dataset_id"),
        DATASET_ID_RE,
        "assertions_dataset_id",
    )
    location = validate_optional(
        first_str(outputs, "region", "location") or "asia-southeast1",
        LOCATION_RE,
        "region",
    )

    domain_projects = outputs.get("domain_storage_project_ids")
    domain_datasets = outputs.get("domain_gold_dataset_ids")
    if domain_projects is not None and not isinstance(domain_projects, dict):
        raise ValueError("domain_storage_project_ids must be a JSON object")
    if domain_datasets is not None and not isinstance(domain_datasets, dict):
        raise ValueError("domain_gold_dataset_ids must be a JSON object")

    retail_proj_raw = (
        first_str(domain_projects, "retail", "ret")
        if isinstance(domain_projects, dict)
        else ""
    ) or first_str(outputs, "gold_retail_project_id", "gold_ret_project_id")
    retail_ds_raw = (
        first_str(domain_datasets, "retail", "ret")
        if isinstance(domain_datasets, dict)
        else ""
    ) or first_str(outputs, "gold_retail_dataset_id", "gold_ret_dataset_id")

    gold_retail_project = validate_optional(retail_proj_raw, PROJECT_ID_RE, "gold_retail_project")
    gold_retail_dataset = validate_optional(retail_ds_raw, DATASET_ID_RE, "gold_retail_dataset")

    pii_masked = validate_optional(
        first_str(outputs, "pii_masked_policy_tag_id"),
        POLICY_TAG_RE,
        "pii_masked_policy_tag_id",
    )
    pii_restricted = validate_optional(
        first_str(outputs, "pii_restricted_policy_tag_id"),
        POLICY_TAG_RE,
        "pii_restricted_policy_tag_id",
    )
    strict_pii = env in ("uat", "prod") or (bool(pii_masked) and bool(pii_restricted))
    allow_untagged_pii = "false" if strict_pii else "true"

    ml_audit_project = validate_optional(
        first_str(outputs, "ml_ops_project_id", "ml_audit_project_id"),
        PROJECT_ID_RE,
        "ml_ops_project_id",
    )
    ml_audit_dataset_raw = first_str(outputs, "ml_audit_dataset_id")
    if not ml_audit_dataset_raw and ml_audit_project:
        ml_audit_dataset_raw = "ml_xai_audit"
    ml_audit_dataset = validate_optional(ml_audit_dataset_raw, DATASET_ID_RE, "ml_audit_dataset_id")

    shared_fallback_proj = (
        first_str(outputs, "shared_curated_project_id")
        or gold_project
        or core_project
    )
    if "shared_curated_dataset" in outputs:
        shared_curated_project, shared_curated_dataset = resolve_project_dataset_pair(
            outputs.get("shared_curated_dataset"),
            shared_fallback_proj,
            "shared_curated_dataset",
        )
    else:
        shared_curated_project = validate_optional(
            first_str(outputs, "shared_curated_project_id"),
            PROJECT_ID_RE,
            "shared_curated_project_id",
        )
        shared_curated_dataset = validate_optional(
            first_str(outputs, "shared_curated_dataset_id"),
            DATASET_ID_RE,
            "shared_curated_dataset_id",
        )

    bu_curated_datasets = outputs.get("bu_curated_datasets")
    if bu_curated_datasets is not None and not isinstance(bu_curated_datasets, dict):
        raise ValueError("bu_curated_datasets must be a JSON object")
    bu_curated_projects = outputs.get("bu_curated_project_ids")
    if bu_curated_projects is not None and not isinstance(bu_curated_projects, dict):
        raise ValueError("bu_curated_project_ids must be a JSON object")

    bu_entries: dict[str, Any] = {}
    if isinstance(bu_curated_datasets, dict):
        for raw_key, raw_entry in bu_curated_datasets.items():
            if not isinstance(raw_key, str):
                raise ValueError("bu_curated_datasets keys must be strings")
            bu_key = normalize_bu_key(raw_key)
            if bu_key not in bu_entries or (raw_key.strip() == bu_key and raw_entry is not None) or bu_entries[bu_key] is None:
                bu_entries[bu_key] = raw_entry

    def resolve_bu_curated_pair(bu_key: str, entry: Any) -> tuple[str, str]:
        fallback_proj = ""
        if isinstance(bu_curated_projects, dict):
            fallback_proj = first_str(bu_curated_projects, bu_key, f"bu_{bu_key}")
        if not fallback_proj and isinstance(domain_projects, dict):
            if bu_key == "fin":
                domain_keys: tuple[str, ...] = ("fin", "finance")
            elif bu_key in ("ret", "retail"):
                domain_keys = ("ret", "retail")
            else:
                domain_keys = (bu_key,)
            fallback_proj = first_str(domain_projects, *domain_keys)
        if not fallback_proj:
            fallback_proj = first_str(outputs, f"bu_{bu_key}_curated_project_id")

        if entry is not None:
            return resolve_project_dataset_pair(
                entry,
                fallback_proj,
                f"bu_curated_datasets.{bu_key}",
            )
        return (
            validate_optional(
                first_str(outputs, f"bu_{bu_key}_curated_project_id"),
                PROJECT_ID_RE,
                f"bu_{bu_key}_curated_project_id",
            ),
            validate_optional(
                first_str(outputs, f"bu_{bu_key}_curated_dataset_id"),
                DATASET_ID_RE,
                f"bu_{bu_key}_curated_dataset_id",
            ),
        )

    bu_fin_curated_project, bu_fin_curated_dataset = resolve_bu_curated_pair("fin", bu_entries.get("fin"))
    extra_bu_vars: dict[str, str] = {}
    for bu_key, entry in bu_entries.items():
        if bu_key == "fin":
            continue
        bu_proj, bu_ds = resolve_bu_curated_pair(bu_key, entry)
        extra_bu_vars[f"bu_{bu_key}_curated_project"] = bu_proj
        extra_bu_vars[f"bu_{bu_key}_curated_dataset"] = bu_ds

    include_stream = parse_bool_flag(outputs, "enable_pubsub_stream", "false")
    include_batch = parse_bool_flag(outputs, "enable_batch_job", "false")

    compilation_config: dict[str, Any] = {
        "defaultDatabase": silver_project,
        "defaultSchema": silver_dataset,
        "defaultLocation": location,
    }
    if assertions_dataset:
        compilation_config["assertionSchema"] = assertions_dataset

    vars_payload: dict[str, str] = {
        "bronze_project": bronze_project,
        "bronze_dataset": bronze_dataset,
        "silver_project": silver_project,
        "silver_dataset": silver_dataset,
        "gold_project": gold_project,
        "gold_dataset": gold_dataset,
        "gold_retail_project": gold_retail_project,
        "gold_retail_dataset": gold_retail_dataset,
        "shared_curated_project": shared_curated_project,
        "shared_curated_dataset": shared_curated_dataset,
        "bu_fin_curated_project": bu_fin_curated_project,
        "bu_fin_curated_dataset": bu_fin_curated_dataset,
        "pii_policy_tag": pii_masked,
        "pii_restricted_policy_tag": pii_restricted,
        "pii_masked_policy_tag": pii_masked,
        "allow_untagged_pii": allow_untagged_pii,
        "filter_cdc_deletes": "true",
        "cdc_lookback_days": CDC_LOOKBACK_DEFAULTS[env],
        "include_stream_orders": include_stream,
        "include_batch_orders": include_batch,
        "ml_audit_project": ml_audit_project,
        "ml_audit_dataset": ml_audit_dataset,
    }
    vars_payload.update(extra_bu_vars)
    compilation_config["vars"] = vars_payload

    etl_project = validate_optional(
        first_str(outputs, "etl_compute_project_id", "compute_project_id") or silver_project,
        PROJECT_ID_RE,
        "etl_compute_project_id",
    )
    wif_provider = validate_optional(
        first_str(outputs, "wif_provider_name", "gcp_wif_provider", "wif_provider"),
        WIF_PROVIDER_RE,
        "wif_provider_name",
    )
    ci_emails = outputs.get("ci_service_account_emails")
    ci_dataform_email = (
        first_str(ci_emails, "dataform_ci")
        if isinstance(ci_emails, dict)
        else ""
    )
    wif_sa = validate_optional(
        first_str(
            outputs,
            "dataform_ci_sa_email",
            "gcp_wif_service_account",
            "dataform_service_account_email",
        )
        or ci_dataform_email,
        SA_EMAIL_RE,
        "dataform_ci_sa_email",
    )
    dataform_repo_path = resolve_dataform_repo_path(outputs, etl_project, location)
    dataform_release_config = resolve_release_config_id(outputs, env)

    gh_vars = {
        "GCP_WIF_PROVIDER": wif_provider,
        "GCP_WIF_SERVICE_ACCOUNT": wif_sa,
        "DATAFORM_REPO_PATH": dataform_repo_path,
        "DATAFORM_RELEASE_CONFIG": dataform_release_config,
        "BRONZE_PROJECT": bronze_project,
        "SILVER_PROJECT": silver_project,
        "GOLD_PROJECT": gold_project,
        "PII_MASKED_POLICY_TAG": pii_masked,
        "PII_RESTRICTED_POLICY_TAG": pii_restricted,
    }
    return compilation_config, gh_vars


def write_restricted_json(out_path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically/directly with strict 0600 permissions."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, indent=2) + "\n"
    fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
    finally:
        if out_path.exists():
            os.chmod(out_path, 0o600)


def format_gh_var_commands(gh_vars: dict[str, str], env: str) -> list[str]:
    """Render shell-safe gh variable set commands for all 9 GitHub Environment vars."""
    quoted_env = shlex.quote(env)
    lines: list[str] = []
    for name, value in gh_vars.items():
        if value:
            lines.append(
                f"gh variable set {shlex.quote(name)} --env {quoted_env} --body {shlex.quote(value)}"
            )
        else:
            lines.append(f"# {name} is unset in foundation-outputs.json (skipped)")
    return lines


def sync_workflow_settings(
    settings_path: Path,
    vars_map: dict[str, Any],
    update: bool,
) -> list[str]:
    """Find or append missing bu_<key>_curated_* vars under vars: in workflow_settings.yaml."""
    bu_keys = [key for key in vars_map if BU_CURATED_VAR_RE.fullmatch(key)]
    if not settings_path.is_file():
        if update:
            raise ValueError(f"Settings file not found: {settings_path}")
        return []

    raw_text = settings_path.read_text(encoding="utf-8")
    lines = raw_text.splitlines(keepends=True)
    vars_idx: int | None = None
    for idx, line in enumerate(lines):
        if re.match(r"^vars:\s*(?:#.*)?$", line.strip()):
            vars_idx = idx
            break
    if vars_idx is None:
        raise ValueError(f"Missing 'vars:' block in {settings_path}")

    existing_keys: set[str] = set()
    indent = "  "
    saw_indent = False
    insert_after_idx = vars_idx
    for idx in range(vars_idx + 1, len(lines)):
        line = lines[idx]
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and line[:1] not in (" ", "\t"):
            break
        match = re.match(r"^([ \t]+)([A-Za-z0-9_]+)\s*:", line)
        if match:
            if not saw_indent:
                indent = match.group(1)
                saw_indent = True
            existing_keys.add(match.group(2))
            insert_after_idx = idx

    lines_to_add = [f'{indent}{key}: ""' for key in bu_keys if key not in existing_keys]
    if lines_to_add and update:
        if not lines[insert_after_idx].endswith("\n"):
            lines[insert_after_idx] += "\n"
        new_lines = [f"{entry}\n" for entry in lines_to_add]
        updated_lines = lines[: insert_after_idx + 1] + new_lines + lines[insert_after_idx + 1 :]
        settings_path.write_text("".join(updated_lines), encoding="utf-8")

    return lines_to_add


GITHUB_OUTPUT_KEYS = (
    ("dataform_repo_path", "DATAFORM_REPO_PATH"),
    ("dataform_release_config", "DATAFORM_RELEASE_CONFIG"),
    ("bronze_project", "BRONZE_PROJECT"),
    ("silver_project", "SILVER_PROJECT"),
    ("gold_project", "GOLD_PROJECT"),
    ("pii_masked_policy_tag", "PII_MASKED_POLICY_TAG"),
    ("pii_restricted_policy_tag", "PII_RESTRICTED_POLICY_TAG"),
)


def append_github_output(gh_vars: dict[str, str], output_path: Path) -> None:
    """Append runtime outputs as key=value lines to $GITHUB_OUTPUT."""
    lines: list[str] = []
    for out_key, gh_key in GITHUB_OUTPUT_KEYS:
        val = gh_vars.get(gh_key, "")
        if "\n" in val or "\r" in val:
            raise ValueError(f"Newline not allowed in GitHub output {out_key}")
        lines.append(f"{out_key}={val}\n")
    with open(output_path, "a", encoding="utf-8") as handle:
        handle.writelines(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate Dataform envs/<env>.compilation.json and GitHub env var commands from foundation-outputs.json."
    )
    parser.add_argument(
        "--env",
        required=True,
        choices=("dev", "uat", "prod"),
        help="Target lifecycle environment.",
    )
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--outputs-file",
        type=Path,
        help="Path to local foundation-outputs.json.",
    )
    source_group.add_argument(
        "--from-gcs",
        help="GCS URI to foundation-outputs.json (e.g. gs://bucket/prod/foundation-outputs.json).",
    )
    bootstrap_group = parser.add_mutually_exclusive_group(required=False)
    bootstrap_group.add_argument(
        "--bootstrap-outputs-file",
        type=Path,
        help="Path to local 00-bootstrap-outputs.json for WIF provider and Dataform CI SA.",
    )
    bootstrap_group.add_argument(
        "--bootstrap-from-gcs",
        help="GCS URI to 00-bootstrap-outputs.json (e.g. gs://bucket/shared/00-bootstrap-outputs.json).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output compilation JSON path (defaults to envs/<env>.compilation.json).",
    )
    parser.add_argument(
        "--print-gh-vars",
        action="store_true",
        help="Print ready-to-run gh variable set commands for all 9 GitHub Environment variables.",
    )
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="Validate and optionally print GitHub commands without writing the compilation file.",
    )
    parser.add_argument(
        "--update-settings",
        action="store_true",
        help="Append missing bu_<key>_curated_project/dataset declarations under vars: in workflow_settings.yaml.",
    )
    parser.add_argument(
        "--github-output",
        action="store_true",
        help="Append runtime output key=value lines to $GITHUB_OUTPUT (implies no file write).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.github_output and not os.environ.get("GITHUB_OUTPUT", "").strip():
            raise ValueError("GITHUB_OUTPUT environment variable is required with --github-output")

        if args.outputs_file is not None:
            outputs = load_outputs_from_file(args.outputs_file, label="Foundation outputs file")
        else:
            outputs = load_outputs_from_gcs(args.from_gcs, label="foundation outputs")

        if args.bootstrap_outputs_file is not None:
            bootstrap_outputs = load_outputs_from_file(
                args.bootstrap_outputs_file,
                label="Bootstrap outputs file",
            )
            outputs = merge_bootstrap_outputs(outputs, bootstrap_outputs)
        elif args.bootstrap_from_gcs is not None:
            bootstrap_outputs = load_outputs_from_gcs(
                args.bootstrap_from_gcs,
                label="bootstrap outputs",
            )
            outputs = merge_bootstrap_outputs(outputs, bootstrap_outputs)

        compilation_config, gh_vars = build_compilation_and_gh_vars(outputs, args.env)
        should_write = not args.no_write and not args.github_output
        added_settings = (
            []
            if args.github_output
            else sync_workflow_settings(
                Path("workflow_settings.yaml"),
                compilation_config["vars"],
                update=args.update_settings,
            )
        )
    except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.github_output:
        append_github_output(gh_vars, Path(os.environ["GITHUB_OUTPUT"].strip()))

    if should_write:
        out_path = args.out if args.out is not None else Path("envs") / f"{args.env}.compilation.json"
        write_restricted_json(out_path, compilation_config)
        print(f"Wrote {out_path} (mode 0600)", file=sys.stderr)

    if added_settings:
        if args.update_settings:
            print(
                f"Updated workflow_settings.yaml with {len(added_settings)} BU var(s)",
                file=sys.stderr,
            )
        else:
            print(
                "Add these missing BU vars under vars: in workflow_settings.yaml (or pass --update-settings):",
                file=sys.stderr,
            )
            for line in added_settings:
                print(line, file=sys.stderr)

    if args.print_gh_vars:
        for line in format_gh_var_commands(gh_vars, args.env):
            print(line)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
