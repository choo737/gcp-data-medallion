"""Hermetic integrity tests for the gcp-data-medallion Dataform repository."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suite_doc_contract

REPO_ROOT = Path(__file__).resolve().parent.parent
THIS_FILE = Path(__file__).resolve()

REQUIRED_VARS = (
    "bronze_project",
    "bronze_dataset",
    "silver_project",
    "silver_dataset",
    "gold_project",
    "gold_dataset",
    "gold_retail_project",
    "gold_retail_dataset",
    "shared_curated_project",
    "shared_curated_dataset",
    "bu_fin_curated_project",
    "bu_fin_curated_dataset",
    "pii_policy_tag",
    "pii_restricted_policy_tag",
    "pii_masked_policy_tag",
    "allow_untagged_pii",
    "filter_cdc_deletes",
    "cdc_lookback_days",
    "include_stream_orders",
    "include_batch_orders",
    "ml_audit_project",
    "ml_audit_dataset",
)

REQUIRED_FILES = (
    "workflow_settings.yaml",
    "LICENSE",
    ".gitignore",
    "CODEOWNERS",
    "Makefile",
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "QUESTIONNAIRE.md",
    "assets/cloud-city-medallion.webp",
    "docs/01-architecture-and-sqlx-reference.md",
    "docs/02-enterprise-operationalization-guide.md",
    ".github/workflows/ci.yml",
    ".github/workflows/dataform-dryrun.yml",
    ".github/workflows/dataform-promote.yml",
    "envs/dev.compilation.json.example",
    "envs/uat.compilation.json.example",
    "envs/prod.compilation.json.example",
    "includes/audit_columns.js",
    "includes/policy_tags.js",
    "includes/scd_type2.js",
    "includes/cdc_helpers.js",
    "includes/ml_helpers.js",
    "includes/bu_helpers.js",
    "scripts/sync-medallion-env.py",
    "scripts/ci/promotion-guard.sh",
    "quality/silver_orders_quality.yaml",
    ".agents/skills/add-medallion-model/SKILL.md",
    ".agents/skills/setup-data-medallion/SKILL.md",
    ".agents/skills/split-domain-mesh/SKILL.md",
    "definitions/01_bronze/pos_orders_cdc.sqlx",
    "definitions/01_bronze/pos_orders_stream_cdc.sqlx",
    "definitions/01_bronze/pos_orders_batch_cdc.sqlx",
    "definitions/01_bronze/crm_customers_cdc.sqlx",
    "definitions/01_bronze/ml_xai_audit_ledger.sqlx",
    "definitions/02_silver/fct_orders.sqlx",
    "definitions/02_silver/assert_fct_orders_quality.sqlx",
    "definitions/02_silver/dim_customers.sqlx",
    "definitions/02_silver/ml_customer_features.sqlx",
    "definitions/02_silver/vw_ml_customer_features_online.sqlx",
    "definitions/02_silver/assert_ml_customer_features_quality.sqlx",
    "definitions/02_silver/assert_xai_shap_additivity.sqlx",
    "definitions/03_gold/finance/mart_daily_revenue.sqlx",
    "definitions/03_gold/retail/mart_store_performance.sqlx",
    "definitions/03_gold/mlops/mart_xai_shap_drift.sqlx",
    "definitions/04_consumption/shared/v_company_kpi.sqlx",
    "definitions/04_consumption/fin/v_fin_revenue.sqlx",
)

MARKDOWN_DOC_FILES = (
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "QUESTIONNAIRE.md",
    "SECURITY.md",
    "docs/01-architecture-and-sqlx-reference.md",
    "docs/02-enterprise-operationalization-guide.md",
    ".agents/skills/add-medallion-model/SKILL.md",
    ".agents/skills/setup-data-medallion/SKILL.md",
    ".agents/skills/split-domain-mesh/SKILL.md",
)

CANONICAL_README_H2_SECTIONS = tuple(suite_doc_contract.CANONICAL_README_H2_SECTIONS)

# SHA-256 digests of forbidden customer and internal tokens so plaintext stays out of the repo.
FORBIDDEN_TOKEN_SHA256 = {
    "28a6c9ad99acc2abeef4831da37cf37001345f05fa7327562ee4a9b167019b04",
    "bf2e17a1a6bc6728a531b1f29fc3e9344836b4ee2dbc4826d52e7fad1ab903b4",
    "a1ff4908fbe5168909d20652cd786c91f25e62668cb7704e00b76b48bbd77061",
    "39c55727348dc27b1dfcca0c18ef5b993b5c5d05c35e84dda10667ffbf4901dd",
    "b39879ae27ef3ea552c5b1ef0d2e27d31e1e86fd9000f8e790efac1d4d66993b",
    "f7bed5a9de858cf4a466529421cb2394beafac86339684ef34b831877a0ae5d9",
    "cfb193f5ee1e7027fe5cfaaac3069069112470cd1de7dde83c109cfadd078f5a",
    "7ce3b7e784772b32867cef471271a3ddf571d4197f8e0a948d9106fa8470b2fe",
    "d43e610ed1d8b1bdf2fc1d636d5db802e331d6c3e8467e65f26b1ed874f5ad55",
    "05bc6fa1ff0770f5de13c86f1d27418c938adea2dac09bf99680e8c31bf89c1c",
    "8d2d5be141e37e13f3eaa4a427c1c998eb2f3f9d66d22bb85322e4f5e1cc65f5",
    "ff395a42edbe5317b427b2d700de5be8c6452880ba9a46f66391de6907b887b2",
    "bcaeb7aaf13db3381e1c0c07ca7d7c9e0b58bb1a77aa177c420d9ddc1f42b72f",
    "eadba710424a7ccf76ee3a5b175ea916c5095c23e0c9eb73cd06e0bd391a88de",
    "ea3b268fa7164cf31bb5a5b7d5a70a1da3411e7d2bb36734dca05bd4d97e611d",
    "fc3fcf326138c3a556919d0e9e38100c7f3d8ead8a6a2f2b80af0bb3bc3e7ad7",
    "d4d98d8e8d9d1caf68c53b512ffa9add380e62dde5437cf9a3dec954b87e4bd1",
    "8aabce2e29396d5ce7e7ff8a0c76829c638938d3dd86642dfa8d4f7850492673",
    "159bc6a26ae434afaf52019da41182f185220ad04d4a330e4cd42c631f58adf8",
    "49abed4953748a8a9a8295f28fe864af4ce0d856e0fa9f69ee1a4463cb246239",
    "13ed7955a8035437bf820cb1d940b7c222b86030834d0aecf9333acfa50735b4",
    "4e41237f5f263ce5dc9566a6ba831e3b732297c006415ec51c16b440d4e7c962",
    "b0b70f066e82230c9ae95610a7aeec44a28f8cf4c6d2edb1e4e231027055469f",
    "d599e93c589788ef7cf53ec1c648cc1c64244ce66b8d1785aa5b7293a8d97a68",
    "42db212c2a8ab6fe26978fadcba7c6f3c8c9ae7a81a7af34930ca174fede649b",
    "4c77cac1139b0f6d8f1811079c7e14daf82696b71a8804722e9fc44a509c1fc4",
    "188e6a694d69c6728ad7ea2ba5b5553dda27478b1bc2e4bb7cc50850280742bd",
    "c4c86be45204a944b7d1ffe6d5adec4f8bdfb7784b45b6c24d78f6e3ed9bccca",
    "133937e4fbee1a2cc88b809af2ff3ff8a964a8f4c6cd5996af6d49b10c50d203",
    "9df5c2af39fc3666ac0676a762ef08a86c0f0f7451976f7d290e329b07a5241e",
}
FORBIDDEN_TOKEN_LENGTHS = (6, 9, 12, 17)

FORBIDDEN_REGEXES = (
    (re.compile(r"@google\.com\b", re.IGNORECASE), "corporate email domain"),
    (re.compile(r"\.c\.googlers\.com\b", re.IGNORECASE), "corp hostname"),
    (re.compile(r"(?<![0-9a-fA-F])\d{12}(?![0-9a-fA-F])"), "12-digit GCP org or folder ID"),
    (re.compile(r"\b[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}\b"), "GCP billing account ID"),
)

# BEGIN_AI_BLACKLIST
AI_BLACKLIST = (
    "delve",
    "navigate",
    "foster",
    "champion",
    "streamline",
    "elevate",
    "harness",
    "orchestrate",
    "illuminate",
    "transcend",
    "demystify",
    "embrace",
    "unlock",
    "tapestry",
    "testament",
    "beacon",
    "realm",
    "landscape",
    "paradigm",
    "synergy",
    "facet",
    "nuance",
    "cornerstone",
    "journey",
    "blueprint",
    "paramount",
    "multifaceted",
    "vibrant",
    "pivotal",
    "holistic",
    "crucial",
    "comprehensive",
    "meticulous",
    "dynamic",
    "profound",
    "intricate",
    "furthermore",
    "moreover",
    "in conclusion",
    "at its core",
    "it is worth noting",
    "importantly",
    "in summary",
    "ultimately",
)
# END_AI_BLACKLIST

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "\u200d"
    "\ufe0f"
    "]"
)

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".pytest_cache"}
BINARY_EXTENSIONS = {".webp", ".gif", ".png", ".jpg", ".jpeg"}


def iter_repo_files():
    """Yield all tracked or working text files inside the repository."""
    for path in sorted(REPO_ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(REPO_ROOT).parts):
            continue
        if path.suffix.lower() in BINARY_EXTENSIONS:
            continue
        yield path


def parse_workflow_settings(yaml_text):
    """Parse top-level scalar settings and nested vars map using Python stdlib."""
    top_level = {}
    vars_map = {}
    in_vars = False

    for raw_line in yaml_text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0:
            in_vars = False
            if ":" not in stripped:
                raise AssertionError(f"Invalid YAML line in workflow_settings.yaml: {raw_line}")
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip()
            if key == "vars" and val == "":
                in_vars = True
                continue
            top_level[key] = _unquote_yaml(val)
        elif in_vars and indent >= 2:
            if ":" not in stripped:
                raise AssertionError(f"Invalid vars entry in workflow_settings.yaml: {raw_line}")
            key, val = stripped.split(":", 1)
            vars_map[key.strip()] = _unquote_yaml(val.strip())
        else:
            raise AssertionError(f"Unsupported YAML nesting in workflow_settings.yaml: {raw_line}")

    top_level["vars"] = vars_map
    return top_level


def _unquote_yaml(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def extract_config_block(sqlx_text, file_label):
    """Extract the config { ... } block while respecting strings and comments."""
    match = re.search(r"(?<![A-Za-z0-9_])config\s*\{", sqlx_text)
    if not match:
        raise AssertionError(f"{file_label}: missing config {{ ... }} block.")

    open_brace_idx = sqlx_text.index("{", match.start())
    depth = 0
    idx = open_brace_idx
    n = len(sqlx_text)
    in_quote = None
    in_line_comment = False
    in_block_comment = False

    while idx < n:
        ch = sqlx_text[idx]
        nxt = sqlx_text[idx + 1] if idx + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            idx += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                idx += 2
                continue
            idx += 1
            continue

        if in_quote:
            if ch == "\\" and idx + 1 < n:
                idx += 2
                continue
            if ch == in_quote:
                in_quote = None
            idx += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            idx += 2
            continue
        if ch == "-" and nxt == "-":
            in_line_comment = True
            idx += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            idx += 2
            continue
        if ch in ("'", '"', "`"):
            in_quote = ch
            idx += 1
            continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return sqlx_text[open_brace_idx + 1 : idx]
        idx += 1

    raise AssertionError(f"{file_label}: unbalanced braces in config {{ ... }} block.")


def strip_comments(text):
    """Remove SQL and JS comments from text without altering quoted strings."""
    out = []
    idx = 0
    n = len(text)
    in_quote = None

    while idx < n:
        ch = text[idx]
        nxt = text[idx + 1] if idx + 1 < n else ""

        if in_quote:
            out.append(ch)
            if ch == "\\" and idx + 1 < n:
                out.append(nxt)
                idx += 2
                continue
            if ch == in_quote:
                in_quote = None
            idx += 1
            continue

        if ch == "/" and nxt == "/":
            idx += 2
            while idx < n and text[idx] != "\n":
                idx += 1
            continue
        if ch == "-" and nxt == "-":
            idx += 2
            while idx < n and text[idx] != "\n":
                idx += 1
            continue
        if ch == "/" and nxt == "*":
            idx += 2
            while idx + 1 < n and not (text[idx] == "*" and text[idx + 1] == "/"):
                idx += 1
            idx += 2
            continue
        if ch in ("'", '"', "`"):
            in_quote = ch
        out.append(ch)
        idx += 1

    return "".join(out)


def extract_markdown_prose_lines(markdown_text):
    """Extract prose lines from markdown, excluding frontmatter, code blocks, tables, and headings."""
    lines = markdown_text.splitlines()
    prose = []
    in_code = False
    idx = 0

    if lines and lines[0].strip() == "---":
        idx = 1
        while idx < len(lines) and lines[idx].strip() != "---":
            idx += 1
        idx += 1

    while idx < len(lines):
        line = lines[idx].strip()
        idx += 1
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line:
            continue
        if line.startswith("#") or line.startswith("|") or line.startswith("> [!") or line.startswith(("<picture", "</picture", "<source", "<img", "![")):
            continue
        if line.startswith(">"):
            line = line.lstrip("> ").strip()
            if not line:
                continue
        if line.startswith("**") and line.endswith("**"):
            continue
        line = re.sub(r"^(?:[-*]|\d+\.)\s+", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        prose.append(line)

    return prose


def run_node_script(script, label):
    """Execute a Node.js verification script inside REPO_ROOT and assert zero exit code."""
    node_bin = shutil.which("node")
    if node_bin is None:
        raise AssertionError("node CLI must be installed to execute JS helper tests.")
    proc = subprocess.run(
        [node_bin, "-e", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"{label} failed:\n{proc.stderr or proc.stdout}")
    return proc.stdout


class MedallionIntegrityTest(unittest.TestCase):
    """Validate Dataform config, SQLX medallion contracts, CI/CD, docs, and hygiene."""

    def test_required_repository_files_exist(self):
        for rel_path in REQUIRED_FILES:
            self.assertTrue(
                (REPO_ROOT / rel_path).is_file(),
                f"Missing required repository file: {rel_path}",
            )

    def test_root_configs_and_contract_vars(self):
        workflow_path = REPO_ROOT / "workflow_settings.yaml"
        package_path = REPO_ROOT / "package.json"

        workflow = parse_workflow_settings(workflow_path.read_text(encoding="utf-8"))
        for key in (
            "defaultProject",
            "defaultLocation",
            "defaultDataset",
            "defaultAssertionDataset",
            "dataformCoreVersion",
        ):
            self.assertIn(key, workflow, f"Missing {key} in workflow_settings.yaml.")
            self.assertTrue(workflow[key], f"Empty {key} in workflow_settings.yaml.")

        self.assertEqual(workflow["dataformCoreVersion"], "3.1.5")
        self.assertFalse(
            package_path.exists(),
            "package.json must not exist when dataformCoreVersion is defined in workflow_settings.yaml.",
        )

        vars_map = workflow["vars"]
        for var_name in REQUIRED_VARS:
            self.assertIn(var_name, vars_map, f"Missing contract var '{var_name}'.")
        self.assertEqual(vars_map["bronze_project"], "your-bronze-project-id")
        self.assertEqual(vars_map["bronze_dataset"], "bronze")
        self.assertEqual(vars_map["silver_dataset"], "silver")
        self.assertEqual(vars_map["gold_dataset"], "gold")
        self.assertEqual(vars_map["shared_curated_project"], "")
        self.assertEqual(vars_map["shared_curated_dataset"], "")
        self.assertEqual(vars_map["bu_fin_curated_project"], "")
        self.assertEqual(vars_map["bu_fin_curated_dataset"], "")
        self.assertEqual(vars_map["pii_policy_tag"], "")
        self.assertEqual(vars_map["pii_restricted_policy_tag"], "")
        self.assertEqual(vars_map["pii_masked_policy_tag"], "")
        self.assertEqual(vars_map["allow_untagged_pii"], "true")
        self.assertEqual(vars_map["filter_cdc_deletes"], "true")
        self.assertEqual(vars_map["cdc_lookback_days"], "30")
        self.assertEqual(vars_map["include_stream_orders"], "false")
        self.assertEqual(vars_map["include_batch_orders"], "false")
        self.assertEqual(vars_map["ml_audit_project"], "example-ml-ops")
        self.assertEqual(vars_map["ml_audit_dataset"], "ml_xai_audit")

    def test_includes_helpers_present(self):
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "node CLI must be installed to syntax-check includes/*.js.")

        expected_exports = {
            "includes/audit_columns.js": ("ingestedAtSql", "recordHashSql"),
            "includes/policy_tags.js": (
                "allowUntaggedPii",
                "piiRestrictedPolicyTag",
                "piiMaskedPolicyTag",
                "piiPolicyTag",
                "piiColumnConfig",
            ),
            "includes/scd_type2.js": (
                "scd2PreviousHashSql",
                "scd2WindowColumnsSql",
                "buildScd2Query",
            ),
            "includes/cdc_helpers.js": (
                "filterCdcDeletes",
                "activeCdcFilter",
                "parseLookbackDays",
                "lookbackDays",
                "deduplicateCdc",
            ),
            "includes/ml_helpers.js": (
                "hasMlAuditLedger",
            ),
            "includes/bu_helpers.js": (
                "isConfigured",
                "resolveBuTarget",
            ),
        }
        for rel_path, symbols in expected_exports.items():
            full_path = REPO_ROOT / rel_path
            self.assertTrue(full_path.is_file(), f"Missing helper file: {rel_path}")
            content = full_path.read_text(encoding="utf-8")
            for symbol in symbols:
                self.assertIn(symbol, content, f"{rel_path} must define {symbol}.")
            proc = subprocess.run(
                [node_bin, "--check", str(full_path)],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"node --check failed for {rel_path}: {proc.stderr or proc.stdout}",
            )

        for helper_path in (
            "includes/cdc_helpers.js",
            "includes/scd_type2.js",
            "includes/audit_columns.js",
        ):
            helper_text = (REPO_ROOT / helper_path).read_text(encoding="utf-8")
            self.assertIn("/^[A-Za-z_][A-Za-z0-9_]*$/", helper_text)

    def test_cdc_helpers_runtime_behavior(self):
        script = """
const assert = require("assert");
const cdc = require("./includes/cdc_helpers");

global.dataform = { projectConfig: { vars: {} } };
assert.strictEqual(cdc.filterCdcDeletes(), true);
assert.strictEqual(cdc.lookbackDays(), 30);
assert.strictEqual(cdc.activeCdcFilter(), "COALESCE(_metadata_deleted, FALSE) = FALSE");
assert.strictEqual(cdc.activeCdcFilter(""), "COALESCE(_metadata_deleted, FALSE) = FALSE");
assert.strictEqual(cdc.activeCdcFilter("src"), "COALESCE(src._metadata_deleted, FALSE) = FALSE");

global.dataform = { projectConfig: { vars: { filter_cdc_deletes: "true", cdc_lookback_days: "14" } } };
assert.strictEqual(cdc.filterCdcDeletes(), true);
assert.strictEqual(cdc.lookbackDays(), 14);
assert.strictEqual(cdc.activeCdcFilter("orders"), "COALESCE(orders._metadata_deleted, FALSE) = FALSE");

assert.strictEqual(cdc.parseLookbackDays("1"), 1);
assert.strictEqual(cdc.parseLookbackDays("30"), 30);
assert.strictEqual(cdc.parseLookbackDays("3650"), 3650);
assert.strictEqual(cdc.parseLookbackDays(7), 7);

for (const badDays of ["0", "-1", "3651", "9999", "07", "30; DROP TABLE x", "30 DAY", "", null, undefined, {}, []]) {
  assert.throws(() => cdc.parseLookbackDays(badDays), /cdc_lookback_days/);
}
global.dataform = { projectConfig: { vars: { cdc_lookback_days: "30 OR 1=1" } } };
assert.throws(() => cdc.lookbackDays(), /cdc_lookback_days/);

for (const badAlias of ["src; DROP TABLE x", "1bad", "a.b", " ", "src--comment"]) {
  assert.throws(() => cdc.activeCdcFilter(badAlias), /Invalid SQL table alias/);
}
assert.throws(() => cdc.activeCdcFilter(123), /must be a string/);

global.dataform = { projectConfig: { vars: { filter_cdc_deletes: "true" } } };
const dedupSql = cdc.deduplicateCdc(["order_id"], ["_ingested_at", "_cdc_sequence_num"]);
assert(dedupSql.includes("PARTITION BY order_id"));
assert(dedupSql.includes("ORDER BY _ingested_at DESC, _cdc_sequence_num DESC, COALESCE(_metadata_deleted, FALSE) DESC"));
assert.throws(() => cdc.deduplicateCdc(["order_id; DROP TABLE x"]), /Invalid SQL keyColumn/);
assert.throws(() => cdc.deduplicateCdc(["order_id"], ["_ingested_at DESC; --"]), /Invalid SQL orderColumn/);

for (const offValue of ["false", "FALSE", false]) {
  global.dataform = { projectConfig: { vars: { filter_cdc_deletes: offValue } } };
  assert.strictEqual(cdc.filterCdcDeletes(), false);
  assert.strictEqual(cdc.activeCdcFilter(), "TRUE");
  assert.strictEqual(cdc.activeCdcFilter("src"), "TRUE");
  const dedupNoDelete = cdc.deduplicateCdc("order_id");
  assert.strictEqual(dedupNoDelete.includes("_metadata_deleted"), false);
  assert.throws(() => cdc.activeCdcFilter("src; DROP TABLE x"), /Invalid SQL table alias/);
}
"""
        run_node_script(script, "cdc_helpers runtime check")

    def test_policy_tags_runtime_behavior(self):
        script = """
const assert = require("assert");
const policyTags = require("./includes/policy_tags");

const restrictedTag = "projects/example-gov/locations/asia-southeast1/taxonomies/1001/policyTags/2002";
const maskedTag = "projects/example-gov/locations/asia-southeast1/taxonomies/1001/policyTags/2001";
const legacyTag = "projects/example-gov/locations/asia-southeast1/taxonomies/1001/policyTags/2000";

assert.deepStrictEqual(
  policyTags.piiRestrictedPolicyTag({
    pii_restricted_policy_tag: restrictedTag,
    pii_masked_policy_tag: maskedTag,
    allow_untagged_pii: "false"
  }),
  [restrictedTag]
);
assert.deepStrictEqual(
  policyTags.piiMaskedPolicyTag({
    pii_restricted_policy_tag: restrictedTag,
    pii_masked_policy_tag: maskedTag,
    allow_untagged_pii: "false"
  }),
  [maskedTag]
);
assert.deepStrictEqual(
  policyTags.piiPolicyTag({
    pii_restricted_policy_tag: restrictedTag,
    pii_masked_policy_tag: maskedTag,
    allow_untagged_pii: "false"
  }),
  [maskedTag]
);

// Fallback to legacy pii_policy_tag when tier-specific variables are unset.
assert.deepStrictEqual(
  policyTags.piiRestrictedPolicyTag({ pii_policy_tag: legacyTag, allow_untagged_pii: "false" }),
  [legacyTag]
);
assert.deepStrictEqual(
  policyTags.piiMaskedPolicyTag({ pii_policy_tag: legacyTag, allow_untagged_pii: "false" }),
  [legacyTag]
);

// Empty allowed when allow_untagged_pii is true.
assert.deepStrictEqual(
  policyTags.piiRestrictedPolicyTag({ pii_restricted_policy_tag: "", allow_untagged_pii: "true" }),
  []
);
assert.deepStrictEqual(
  policyTags.piiMaskedPolicyTag({ pii_masked_policy_tag: "", allow_untagged_pii: "true" }),
  []
);

// Must throw when empty and allow_untagged_pii is false, including partial tier tags.
assert.throws(
  () => policyTags.piiRestrictedPolicyTag({ pii_restricted_policy_tag: "", pii_policy_tag: "", allow_untagged_pii: "false" }),
  /pii_policy_tag is required/
);
assert.throws(
  () => policyTags.piiMaskedPolicyTag({ pii_masked_policy_tag: "", pii_policy_tag: "", allow_untagged_pii: "false" }),
  /pii_policy_tag is required/
);
assert.throws(
  () => policyTags.piiMaskedPolicyTag({ pii_masked_policy_tag: maskedTag, pii_restricted_policy_tag: "", allow_untagged_pii: "false" }),
  /pii_restricted_policy_tag/
);
assert.throws(
  () => policyTags.piiRestrictedPolicyTag({ pii_restricted_policy_tag: restrictedTag, pii_masked_policy_tag: "", allow_untagged_pii: "false" }),
  /pii_masked_policy_tag/
);

// Reject invalid or injected policyTag resource paths even when allow_untagged_pii is true.
for (const badTag of [
  "invalid-tag",
  "projects/bad_proj/locations/us/taxonomies/1/policyTags/2",
  "projects/example-gov/locations/asia-southeast1/taxonomies/abc/policyTags/1",
  restrictedTag + "'; DROP TABLE x; --"
]) {
  assert.throws(
    () => policyTags.piiRestrictedPolicyTag({ pii_restricted_policy_tag: badTag, allow_untagged_pii: "true" }),
    /Invalid pii_restricted_policy_tag/
  );
  assert.throws(
    () => policyTags.piiMaskedPolicyTag({ pii_masked_policy_tag: badTag, allow_untagged_pii: "true" }),
    /Invalid pii_masked_policy_tag/
  );
}

// Globals fallback for Dataform config blocks.
global.dataform = {
  projectConfig: {
    vars: {
      pii_restricted_policy_tag: restrictedTag,
      pii_masked_policy_tag: maskedTag,
      allow_untagged_pii: "false"
    }
  }
};
assert.deepStrictEqual(policyTags.piiRestrictedPolicyTag(), [restrictedTag]);
assert.deepStrictEqual(policyTags.piiMaskedPolicyTag(), [maskedTag]);
assert.deepStrictEqual(policyTags.piiColumnConfig("Customer ID", "restricted"), {
  description: "Customer ID",
  bigqueryPolicyTags: [restrictedTag]
});
"""
        run_node_script(script, "policy_tags runtime check")

    def test_scd_type2_and_audit_columns_runtime_behavior(self):
        script = """
const assert = require("assert");
const scd2 = require("./includes/scd_type2");
const audit = require("./includes/audit_columns");

assert.strictEqual(audit.ingestedAtSql(), "CURRENT_TIMESTAMP()");
assert.strictEqual(
  audit.recordHashSql(["customer_id", "customer_ic_number"]),
  "TO_HEX(SHA256(TO_JSON_STRING(STRUCT(customer_id, customer_ic_number))))"
);
assert.throws(() => audit.recordHashSql([]), /non-empty column list/);
assert.throws(() => audit.recordHashSql(["customer_id; DROP TABLE x"]), /Invalid SQL identifier/);

const lagExpr = scd2.scd2PreviousHashSql("customer_id", ["_ingested_at", "_cdc_sequence_num"], "record_hash");
assert.strictEqual(
  lagExpr,
  "LAG(record_hash) OVER (PARTITION BY customer_id ORDER BY _ingested_at ASC, _cdc_sequence_num ASC)"
);
assert.throws(
  () => scd2.scd2PreviousHashSql("customer_id; --", ["_ingested_at"]),
  /Invalid SQL identifier/
);
assert.throws(
  () => scd2.scd2PreviousHashSql("customer_id", ["_ingested_at; --"]),
  /Invalid SQL identifier/
);

const winCols = scd2.scd2WindowColumnsSql(
  "customer_id",
  ["_ingested_at", "_cdc_sequence_num"],
  "TIMESTAMP('9999-12-31 23:59:59 UTC')"
);
assert(winCols.includes("_ingested_at AS valid_from"));
assert(winCols.includes("LEAD(_ingested_at) OVER (PARTITION BY customer_id ORDER BY _ingested_at ASC, _cdc_sequence_num ASC)"));
assert(winCols.includes("AS valid_to"));
assert(winCols.includes("AS is_current"));

const query = scd2.buildScd2Query({
  sourceSql: "changed_snapshots",
  naturalKey: "customer_id",
  orderByColumn: ["_ingested_at", "_cdc_sequence_num"],
  columns: ["customer_id", "customer_ic_number", "_ingested_at"],
  excludeDeletedColumn: "_metadata_deleted"
});
assert(query.includes("FROM changed_snapshots"));
assert(query.includes("WHERE COALESCE(_metadata_deleted, FALSE) = FALSE"));
assert.throws(() => scd2.buildScd2Query({ sourceSql: "x; DROP TABLE y", naturalKey: "id", orderByColumn: "ts", columns: ["id"] }), /valid CTE/);
"""
        run_node_script(script, "scd_type2 and audit_columns runtime check")

    def test_bu_helpers_runtime_behavior(self):
        script = """
const assert = require("assert");
const bu = require("./includes/bu_helpers");

assert.strictEqual(bu.isConfigured("prj-prod-bi-fin", "curated_fin"), true);
assert.strictEqual(bu.isConfigured("acmecorp-shared-curated", "shared_curated"), true);
for (const [proj, ds] of [
  ["", "curated_fin"],
  ["prj-prod-bi-fin", ""],
  ["placeholder", "curated_fin"],
  ["prj-prod-bi-fin", "placeholder"],
  ["your-project-id", "curated_fin"],
  ["example-prod-fin-curated-project", "curated_fin"],
  ["prj-prod-bi-fin", "your-dataset"],
  ["prj-prod-bi-fin", "example-dataset"],
  [null, "curated_fin"],
  ["prj-prod-bi-fin", undefined]
]) {
  assert.strictEqual(bu.isConfigured(proj, ds), false, "Expected false for " + proj + "/" + ds);
}

global.dataform = { projectConfig: { vars: {} } };
assert.deepStrictEqual(bu.resolveBuTarget("shared_curated_project", "shared_curated_dataset"), {
  database: undefined,
  schema: undefined,
  enabled: false
});

assert.deepStrictEqual(
  bu.resolveBuTarget("shared_curated_project", "shared_curated_dataset", {
    shared_curated_project: "example-prod-shared-curated-project",
    shared_curated_dataset: "shared_curated"
  }),
  { database: undefined, schema: undefined, enabled: false }
);

assert.deepStrictEqual(
  bu.resolveBuTarget("bu_fin_curated_project", "bu_fin_curated_dataset", {
    bu_fin_curated_project: "prj-prod-bi-fin",
    bu_fin_curated_dataset: "curated_fin"
  }),
  { database: "prj-prod-bi-fin", schema: "curated_fin", enabled: true }
);

assert.throws(
  () => bu.resolveBuTarget("bu_fin_curated_project", "bu_fin_curated_dataset", {
    bu_fin_curated_project: "bad; DROP TABLE x",
    bu_fin_curated_dataset: "curated_fin"
  }),
  /Invalid GCP project ID/
);
assert.throws(
  () => bu.resolveBuTarget("bu_fin_curated_project", "bu_fin_curated_dataset", {
    bu_fin_curated_project: "prj-prod-bi-fin",
    bu_fin_curated_dataset: "curated-fin; --"
  }),
  /Invalid BigQuery dataset ID/
);
"""
        run_node_script(script, "bu_helpers runtime check")

    def test_sqlx_template_evaluation_with_node(self):
        script = r"""
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");
const audit_columns = require("./includes/audit_columns");
const bu_helpers = require("./includes/bu_helpers");
const cdc_helpers = require("./includes/cdc_helpers");
const ml_helpers = require("./includes/ml_helpers");
const policy_tags = require("./includes/policy_tags");
const scd_type2 = require("./includes/scd_type2");

assert.strictEqual(ml_helpers.hasMlAuditLedger({ ml_audit_project: "" }), false);
assert.strictEqual(ml_helpers.hasMlAuditLedger({ ml_audit_project: "example-ml-ops" }), false);
assert.strictEqual(ml_helpers.hasMlAuditLedger({ ml_audit_project: "placeholder" }), false);
assert.strictEqual(ml_helpers.hasMlAuditLedger({ ml_audit_project: "ent-ml-ops" }), true);

function splitSqlx(filePath) {
  const raw = fs.readFileSync(filePath, "utf8");
  const cfgStart = raw.indexOf("config {");
  let depth = 0;
  let cfgEnd = -1;
  for (let i = raw.indexOf("{", cfgStart); i < raw.length; i++) {
    if (raw[i] === "{") depth++;
    else if (raw[i] === "}") {
      depth--;
      if (depth === 0) { cfgEnd = i + 1; break; }
    }
  }
  const cfgExpr = "(" + raw.slice(raw.indexOf("{", cfgStart), cfgEnd) + ")";
  let body = raw.slice(cfgEnd).trim();
  let jsSetup = "";
  if (body.startsWith("js {")) {
    let jdepth = 0;
    let jEnd = -1;
    for (let i = body.indexOf("{"); i < body.length; i++) {
      if (body[i] === "{") jdepth++;
      else if (body[i] === "}") {
        jdepth--;
        if (jdepth === 0) { jEnd = i + 1; break; }
      }
    }
    jsSetup = body.slice(body.indexOf("{") + 1, jEnd - 1);
    body = body.slice(jEnd).trim();
  }
  return { cfgExpr, jsSetup, body };
}

function evalSqlx(filePath, vars, isIncremental) {
  global.dataform = { projectConfig: { vars } };
  const { cfgExpr, jsSetup, body } = splitSqlx(filePath);
  const ctx = vm.createContext({
    dataform: global.dataform,
    audit_columns,
    bu_helpers,
    cdc_helpers,
    ml_helpers,
    policy_tags,
    scd_type2,
    ref: (name) => "`proj.ds." + name + "`",
    self: () => "`proj.ds.self`",
    when: (cond, a, b = "") => (cond ? a : b),
    incremental: () => isIncremental
  });
  const cfg = vm.runInContext(cfgExpr, ctx);
  if (jsSetup) {
    vm.runInContext(jsSetup, ctx);
  }
  const escaped = body.replace(/\\/g, "\\\\").replace(/`/g, "\\`");
  const sql = vm.runInContext("`" + escaped + "`", ctx);
  return { cfg, sql };
}

const restrictedTag = "projects/p/locations/asia-southeast1/taxonomies/1/policyTags/2";
const maskedTag = "projects/p/locations/asia-southeast1/taxonomies/1/policyTags/3";

// 1. Default CDC-only fct_orders (include_stream_orders=false, include_batch_orders=false)
const fctDefault = evalSqlx("definitions/02_silver/fct_orders.sqlx", {
  silver_project: "p",
  silver_dataset: "silver",
  pii_restricted_policy_tag: restrictedTag,
  pii_masked_policy_tag: maskedTag,
  allow_untagged_pii: "false",
  filter_cdc_deletes: "true",
  cdc_lookback_days: "30",
  include_stream_orders: "false",
  include_batch_orders: "false"
}, true);
assert.strictEqual(fctDefault.cfg.bigquery.updatePartitionFilter, "order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)");
assert(fctDefault.sql.includes("WHERE order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)"));
assert(!fctDefault.sql.includes("WHERE DATE(order_date)"));
assert(fctDefault.sql.includes("DELETE FROM `proj.ds.self`"));
assert(!fctDefault.sql.includes("pos_orders_stream_cdc"));
assert(!fctDefault.sql.includes("pos_orders_batch_cdc"));
assert.deepStrictEqual(Array.from(fctDefault.cfg.columns.customer_ic_number.bigqueryPolicyTags), [restrictedTag]);
assert.deepStrictEqual(Array.from(fctDefault.cfg.columns.customer_email.bigqueryPolicyTags), [maskedTag]);

// 2. Unified CDC + Stream + Batch fct_orders with 14-day lookback
const fctUnified = evalSqlx("definitions/02_silver/fct_orders.sqlx", {
  silver_project: "p",
  silver_dataset: "silver",
  pii_restricted_policy_tag: restrictedTag,
  pii_masked_policy_tag: maskedTag,
  allow_untagged_pii: "false",
  filter_cdc_deletes: "true",
  cdc_lookback_days: "14",
  include_stream_orders: "true",
  include_batch_orders: "true"
}, true);
assert.strictEqual(fctUnified.cfg.bigquery.updatePartitionFilter, "order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)");
assert(!fctUnified.sql.includes("WHERE DATE(order_date)"));
const orderDateMatches = fctUnified.sql.match(/WHERE order_date >= DATE_SUB\(CURRENT_DATE\(\), INTERVAL 14 DAY\)/g) || [];
assert(orderDateMatches.length >= 2);
const publishTimeMatches = fctUnified.sql.match(/WHERE publish_time >= TIMESTAMP\(DATE_SUB\(CURRENT_DATE\(\), INTERVAL 14 DAY\)\)/g) || [];
assert.strictEqual(publishTimeMatches.length, 2);
const streamOrderDateMatches = fctUnified.sql.match(/AND DATE\(order_date\) >= DATE_SUB\(CURRENT_DATE\(\), INTERVAL 14 DAY\)/g) || [];
assert.strictEqual(streamOrderDateMatches.length, 2);
assert(fctUnified.sql.includes("order_id IS NOT NULL"));
assert(fctUnified.sql.includes("COALESCE(_metadata_deleted, FALSE) AS _metadata_deleted"));
assert(fctUnified.sql.includes("DELETE FROM `proj.ds.self`"));
assert(fctUnified.sql.includes("pos_orders_stream_cdc"));
assert(fctUnified.sql.includes("pos_orders_batch_cdc"));
const batchIdx = fctUnified.sql.indexOf("pos_orders_batch_cdc");
const qualifyIdx = fctUnified.sql.indexOf("QUALIFY ROW_NUMBER()");
assert(batchIdx > -1 && qualifyIdx > -1 && batchIdx < qualifyIdx);

const fctFullRefresh = evalSqlx("definitions/02_silver/fct_orders.sqlx", {
  silver_project: "p",
  silver_dataset: "silver",
  allow_untagged_pii: "true",
  filter_cdc_deletes: "true",
  include_stream_orders: "true"
}, false);
assert(!fctFullRefresh.sql.includes("DELETE FROM `proj.ds.self`"));

// 3. Invalid lookback days must fail compilation
assert.throws(() => evalSqlx("definitions/02_silver/fct_orders.sqlx", {
  cdc_lookback_days: "7; DROP TABLE x",
  allow_untagged_pii: "true"
}, true), /cdc_lookback_days/);

// 4. dim_customers SCD2 change-only hash deduplication + IC tracking + dual PII tags
const dimRes = evalSqlx("definitions/02_silver/dim_customers.sqlx", {
  silver_project: "p",
  silver_dataset: "silver",
  pii_restricted_policy_tag: restrictedTag,
  pii_masked_policy_tag: maskedTag,
  allow_untagged_pii: "false",
  filter_cdc_deletes: "true"
}, false);
assert.deepStrictEqual(Array.from(dimRes.cfg.columns.customer_ic_number.bigqueryPolicyTags), [restrictedTag]);
assert.deepStrictEqual(Array.from(dimRes.cfg.columns.customer_email.bigqueryPolicyTags), [maskedTag]);
assert.deepStrictEqual(Array.from(dimRes.cfg.columns.customer_name.bigqueryPolicyTags), [maskedTag]);
assert(dimRes.sql.includes("STRUCT(customer_id, customer_name, customer_email, customer_ic_number, segment, country_code, _metadata_deleted)"));
assert(dimRes.sql.includes("LAG(record_hash) OVER (PARTITION BY customer_id ORDER BY _ingested_at ASC, _cdc_sequence_num ASC)"));
const filterIdx = dimRes.sql.indexOf("prev_record_hash != record_hash");
const leadIdx = dimRes.sql.indexOf("LEAD(_ingested_at)");
assert(filterIdx > -1 && leadIdx > -1 && filterIdx < leadIdx);

// 5. Gold marts and Silver assertion
const revRes = evalSqlx("definitions/03_gold/finance/mart_daily_revenue.sqlx", {
  gold_project: "p",
  gold_dataset: "gold",
  cdc_lookback_days: "14"
}, true);
assert.strictEqual(revRes.cfg.type, "incremental");
assert.deepStrictEqual(Array.from(revRes.cfg.uniqueKey), ["order_date", "currency_code"]);
assert.strictEqual(revRes.cfg.bigquery.updatePartitionFilter, "order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)");
assert(revRes.sql.includes("order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)"));
assert(revRes.sql.includes("SUM(COALESCE(gross_amount, 0)) AS gross_revenue"));
assert(revRes.sql.includes("COALESCE(order_status, '') != 'CANCELLED'"));
assert(revRes.sql.includes("currency_code IS NOT NULL"));

const storeRes = evalSqlx("definitions/03_gold/retail/mart_store_performance.sqlx", {
  gold_project: "p",
  gold_dataset: "gold",
  gold_retail_project: "",
  gold_retail_dataset: "",
  cdc_lookback_days: "14"
}, true);
assert.strictEqual(storeRes.cfg.type, "incremental");
assert.deepStrictEqual(Array.from(storeRes.cfg.uniqueKey), ["order_date", "store_id", "currency_code"]);
assert.strictEqual(storeRes.cfg.bigquery.updatePartitionFilter, "order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)");
assert(storeRes.sql.includes("order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)"));
assert(storeRes.sql.includes("SUM(COALESCE(gross_amount, 0)) AS gross_revenue"));
assert(storeRes.sql.includes("store_id IS NOT NULL"));

const assertRes = evalSqlx("definitions/02_silver/assert_fct_orders_quality.sqlx", {
  silver_project: "p",
  cdc_lookback_days: "14"
}, false);
assert(assertRes.sql.includes("WHERE order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)"));

// 6. Regulated XAI & governed ML feature SQLX templates
const xaiBronzeRes = evalSqlx("definitions/01_bronze/ml_xai_audit_ledger.sqlx", {
  ml_audit_project: "ent-ml-ops",
  ml_audit_dataset: "ent_ml_xai_audit"
}, false);
assert.strictEqual(xaiBronzeRes.cfg.type, "declaration");
assert.strictEqual(xaiBronzeRes.cfg.database, "ent-ml-ops");
assert.strictEqual(xaiBronzeRes.cfg.schema, "ent_ml_xai_audit");
assert.strictEqual(xaiBronzeRes.cfg.name, "ml_xai_audit_ledger");

const mlFeaturesRes = evalSqlx("definitions/02_silver/ml_customer_features.sqlx", {
  silver_project: "p",
  silver_dataset: "silver",
  pii_restricted_policy_tag: restrictedTag,
  pii_masked_policy_tag: maskedTag,
  allow_untagged_pii: "false",
  cdc_lookback_days: "14"
}, true);
assert.strictEqual(mlFeaturesRes.cfg.bigquery.partitionBy, "feature_date");
assert.strictEqual(mlFeaturesRes.cfg.bigquery.requirePartitionFilter, true);
assert.deepStrictEqual(Array.from(mlFeaturesRes.cfg.columns.customer_email.bigqueryPolicyTags), [maskedTag]);
assert.strictEqual(Object.keys(mlFeaturesRes.cfg.columns).length, 18);
for (const expectedCol of [
  "feature_date",
  "customer_id",
  "entity_id",
  "feature_timestamp",
  "customer_email",
  "segment",
  "country_code",
  "tenure_months",
  "rolling_order_count",
  "rolling_gross_spend",
  "rolling_net_spend",
  "avg_monthly_spend",
  "rolling_cancelled_count_30d",
  "cancellation_rate_30d",
  "discount_utilization_ratio",
  "days_since_last_order",
  "ingested_at",
  "record_hash"
]) {
  assert(expectedCol in mlFeaturesRes.cfg.columns, "Missing column config: " + expectedCol);
}
assert(mlFeaturesRes.sql.includes("TIMESTAMP_ADD(TIMESTAMP(r.feature_date), INTERVAL 86399 SECOND) AS feature_timestamp"));
assert(mlFeaturesRes.sql.includes("CAST(r.customer_id AS STRING) AS entity_id"));
assert(mlFeaturesRes.sql.includes("MIN(valid_from) AS first_valid_from"));
assert(mlFeaturesRes.sql.includes("DATE(cfs.first_valid_from)"));
assert(mlFeaturesRes.sql.includes("TIMESTAMP_ADD(TIMESTAMP(r.feature_date), INTERVAL 86399 SECOND) >= c.valid_from"));
assert(mlFeaturesRes.sql.includes("COALESCE(DATE_DIFF(feature_date, prev_order_date, DAY), 9999) AS days_since_last_order"));
assert(mlFeaturesRes.sql.includes("prior_order_dates"));
assert(mlFeaturesRes.sql.includes("COALESCE(order_status, '') != 'CANCELLED'"));
assert(mlFeaturesRes.sql.includes("customer_id IS NOT NULL"));
assert(mlFeaturesRes.sql.includes("rolling_cancelled_count_30d"));
assert(mlFeaturesRes.sql.includes("cancellation_rate_30d"));
assert(mlFeaturesRes.sql.includes("discount_utilization_ratio"));
assert(!mlFeaturesRes.sql.includes("customer_ic_number"));

const mlFeaturesFull = evalSqlx("definitions/02_silver/ml_customer_features.sqlx", {
  silver_project: "p",
  silver_dataset: "silver",
  allow_untagged_pii: "true",
  cdc_lookback_days: "14"
}, false);
assert(mlFeaturesFull.sql.includes("order_date >= DATE('1970-01-01')"));
assert(!mlFeaturesFull.sql.includes("INTERVAL 44 DAY"));
assert(!mlFeaturesFull.sql.includes("prior_order_dates"));

const mlFeaturesAssertRes = evalSqlx("definitions/02_silver/assert_ml_customer_features_quality.sqlx", {
  silver_project: "p"
}, false);
assert(mlFeaturesAssertRes.sql.includes("WHERE feature_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY)"));
assert(mlFeaturesAssertRes.sql.includes("entity_id IS NULL"));
assert(mlFeaturesAssertRes.sql.includes("feature_timestamp IS NULL"));
assert(mlFeaturesAssertRes.sql.includes("tenure_months < 0"));
assert(mlFeaturesAssertRes.sql.includes("IS_NAN(avg_monthly_spend)"));
assert(mlFeaturesAssertRes.sql.includes("IS_NAN(cancellation_rate_30d)"));
assert(mlFeaturesAssertRes.sql.includes("IS_NAN(discount_utilization_ratio)"));

const mlFeaturesViewRes = evalSqlx("definitions/02_silver/vw_ml_customer_features_online.sqlx", {
  silver_project: "p",
  silver_dataset: "silver"
}, false);
assert.strictEqual(mlFeaturesViewRes.cfg.type, "view");
assert.strictEqual(mlFeaturesViewRes.cfg.database, "p");
assert.strictEqual(mlFeaturesViewRes.cfg.schema, "silver");
assert.strictEqual(Object.keys(mlFeaturesViewRes.cfg.columns).length, 17);
for (const expectedCol of [
  "entity_id",
  "feature_timestamp",
  "feature_date",
  "customer_id",
  "segment",
  "country_code",
  "tenure_months",
  "avg_monthly_spend",
  "rolling_order_count",
  "rolling_cancelled_count_30d",
  "rolling_gross_spend",
  "rolling_net_spend",
  "cancellation_rate_30d",
  "discount_utilization_ratio",
  "days_since_last_order",
  "ingested_at",
  "record_hash"
]) {
  assert(expectedCol in mlFeaturesViewRes.cfg.columns, "Missing view column config: " + expectedCol);
  assert(mlFeaturesViewRes.sql.includes(expectedCol), "Missing view column in SQL: " + expectedCol);
}
assert(!mlFeaturesViewRes.sql.includes("customer_email"));
assert(!mlFeaturesViewRes.sql.includes("customer_ic_number"));
assert(!("customer_email" in mlFeaturesViewRes.cfg.columns));
assert(mlFeaturesViewRes.sql.includes("WHERE feature_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 730 DAY)"));

const shapAssertRes = evalSqlx("definitions/02_silver/assert_xai_shap_additivity.sqlx", {
  silver_project: "p",
  ml_audit_project: ""
}, false);
assert.strictEqual(shapAssertRes.cfg.disabled, true);
assert(shapAssertRes.sql.includes("decision_timestamp >= TIMESTAMP(DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY))"));
assert(!shapAssertRes.sql.includes("DATE(decision_timestamp)"));
assert(shapAssertRes.sql.includes("ABS((base_logit + shap_sum_logit) - raw_margin) > 0.00001"));
assert(shapAssertRes.sql.includes("IS_NAN(raw_margin)"));
assert(shapAssertRes.sql.includes("container_image_digest"));
assert(shapAssertRes.sql.includes("model_artifact_sha256"));

const shapAssertEnabled = evalSqlx("definitions/02_silver/assert_xai_shap_additivity.sqlx", {
  silver_project: "p",
  ml_audit_project: "ent-ml-ops"
}, false);
assert.strictEqual(shapAssertEnabled.cfg.disabled, false);

const xaiDriftDisabled = evalSqlx("definitions/03_gold/mlops/mart_xai_shap_drift.sqlx", {
  gold_project: "p",
  gold_dataset: "gold",
  cdc_lookback_days: "14",
  ml_audit_project: ""
}, true);
assert.strictEqual(xaiDriftDisabled.cfg.disabled, true);

const xaiDriftRes = evalSqlx("definitions/03_gold/mlops/mart_xai_shap_drift.sqlx", {
  gold_project: "p",
  gold_dataset: "gold",
  cdc_lookback_days: "14",
  ml_audit_project: "ent-ml-ops"
}, true);
assert.strictEqual(xaiDriftRes.cfg.disabled, false);
assert.strictEqual(xaiDriftRes.cfg.type, "incremental");
assert.strictEqual(xaiDriftRes.cfg.bigquery.partitionBy, "decision_date");
assert(xaiDriftRes.sql.includes("decision_timestamp >= TIMESTAMP(DATE_SUB(CURRENT_DATE(), INTERVAL 44 DAY))"));
assert(xaiDriftRes.sql.includes("w.decision_date >= DATE_SUB(d.decision_date, INTERVAL 30 DAY)"));
assert(xaiDriftRes.sql.includes("w.decision_date < d.decision_date"));
assert(xaiDriftRes.sql.includes("JSON_KEYS(w.shap_logit_map, 1)"));
assert(xaiDriftRes.sql.includes("LAX_FLOAT64(w.shap_logit_map[feature_key])"));
assert(!xaiDriftRes.sql.includes("CONCAT('$.', feature_key)"));
assert(xaiDriftRes.sql.includes("l_inf_attribution_shift"));
assert(xaiDriftRes.sql.includes("max_abs_attribution_shift"));
assert(xaiDriftRes.sql.includes("prediction_jsd"));

const xaiDriftFull = evalSqlx("definitions/03_gold/mlops/mart_xai_shap_drift.sqlx", {
  gold_project: "p",
  gold_dataset: "gold",
  cdc_lookback_days: "14"
}, false);
assert(xaiDriftFull.sql.includes("decision_timestamp >= TIMESTAMP('1970-01-01')"));
assert(!xaiDriftFull.sql.includes("DATE(decision_timestamp) >="));

// 7. Optional BU consumption views (04_consumption)
const sharedDisabled = evalSqlx("definitions/04_consumption/shared/v_company_kpi.sqlx", {
  shared_curated_project: "",
  shared_curated_dataset: ""
}, false);
assert.strictEqual(sharedDisabled.cfg.type, "view");
assert.strictEqual(sharedDisabled.cfg.disabled, true);

const sharedEnabled = evalSqlx("definitions/04_consumption/shared/v_company_kpi.sqlx", {
  shared_curated_project: "acmecorp-prod-shared-curated",
  shared_curated_dataset: "shared_curated"
}, false);
assert.strictEqual(sharedEnabled.cfg.type, "view");
assert.strictEqual(sharedEnabled.cfg.database, "acmecorp-prod-shared-curated");
assert.strictEqual(sharedEnabled.cfg.schema, "shared_curated");
assert.strictEqual(sharedEnabled.cfg.disabled, false);
assert.deepStrictEqual(Array.from(sharedEnabled.cfg.tags), ["consumption", "shared_kpi"]);
assert(sharedEnabled.sql.includes("`proj.ds.mart_daily_revenue`"));
assert(!sharedEnabled.sql.includes("customer_ic_number"));
assert(!sharedEnabled.sql.includes("customer_email"));

const finDisabled = evalSqlx("definitions/04_consumption/fin/v_fin_revenue.sqlx", {
  bu_fin_curated_project: "example-prod-fin-curated-project",
  bu_fin_curated_dataset: "curated_fin"
}, false);
assert.strictEqual(finDisabled.cfg.type, "view");
assert.strictEqual(finDisabled.cfg.disabled, true);

const finEnabled = evalSqlx("definitions/04_consumption/fin/v_fin_revenue.sqlx", {
  bu_fin_curated_project: "prj-prod-bi-fin",
  bu_fin_curated_dataset: "curated_fin"
}, false);
assert.strictEqual(finEnabled.cfg.type, "view");
assert.strictEqual(finEnabled.cfg.database, "prj-prod-bi-fin");
assert.strictEqual(finEnabled.cfg.schema, "curated_fin");
assert.strictEqual(finEnabled.cfg.disabled, false);
assert.deepStrictEqual(Array.from(finEnabled.cfg.tags), ["consumption", "bu_fin"]);
assert(finEnabled.sql.includes("`proj.ds.mart_daily_revenue`"));
assert(!finEnabled.sql.includes("customer_ic_number"));
assert(!finEnabled.sql.includes("customer_email"));
"""
        run_node_script(script, "SQLX template evaluation check")

    def test_sqlx_definitions_and_layer_contracts(self):
        definitions_dir = REPO_ROOT / "definitions"
        sqlx_files = sorted(definitions_dir.rglob("*.sqlx"))
        self.assertEqual(
            len(sqlx_files),
            17,
            "Expected 5 Bronze, 3 Silver tables, 1 Silver view, 3 Silver assertions, 3 Gold, and 2 Consumption SQLX files.",
        )

        for sqlx_path in sqlx_files:
            rel = sqlx_path.relative_to(REPO_ROOT).as_posix()
            raw_text = sqlx_path.read_text(encoding="utf-8")
            config_body = extract_config_block(raw_text, rel)
            clean_sql = strip_comments(raw_text)

            self.assertIsNone(
                re.search(r"\bSELECT\s+\*", clean_sql, re.IGNORECASE),
                f"{rel}: wildcard 'SELECT *' is forbidden.",
            )

            type_match = re.search(r'\btype\s*:\s*["\']([a-zA-Z_]+)["\']', config_body)
            self.assertIsNotNone(type_match, f"{rel}: config block must declare a model type.")
            model_type = type_match.group(1)

            if rel.startswith("definitions/01_bronze/"):
                self.assertEqual(
                    model_type,
                    "declaration",
                    f"{rel}: Bronze definitions must only use type 'declaration'.",
                )
            elif rel.startswith("definitions/02_silver/"):
                if model_type in ("table", "incremental"):
                    requires_partition_filter = bool(
                        re.search(r"\brequirePartitionFilter\s*:\s*true\b", config_body)
                    )
                    if requires_partition_filter:
                        self.assertNotRegex(
                            config_body,
                            r"\bassertions\s*:\s*\{",
                            f"{rel}: tables with requirePartitionFilter must not use inline assertions.",
                        )
                        part_match = re.search(
                            r'\bpartitionBy\s*:\s*["\']([A-Za-z0-9_]+)["\']',
                            config_body,
                        )
                        self.assertIsNotNone(part_match, f"{rel}: missing partitionBy column.")
                        part_col = part_match.group(1)
                        table_name = sqlx_path.stem
                        custom_assertions = sorted(
                            (REPO_ROOT / "definitions/02_silver").glob(f"assert_{table_name}_*.sqlx")
                        )
                        self.assertGreaterEqual(
                            len(custom_assertions),
                            1,
                            f"{rel}: missing standalone assert_{table_name}_*.sqlx assertion.",
                        )
                        for assertion_path in custom_assertions:
                            a_rel = assertion_path.relative_to(REPO_ROOT).as_posix()
                            a_text = assertion_path.read_text(encoding="utf-8")
                            a_cfg = extract_config_block(a_text, a_rel)
                            self.assertRegex(
                                a_cfg,
                                r'\btype\s*:\s*["\']assertion["\']',
                                f"{a_rel}: must use type 'assertion'.",
                            )
                            self.assertIn(f'${{ref("{table_name}")}}', a_text)
                            self.assertRegex(
                                strip_comments(a_text),
                                rf"\bWHERE\b[\s\S]*\b{re.escape(part_col)}\b",
                                f"{a_rel}: must filter on partition column '{part_col}'.",
                            )
                    else:
                        self.assertRegex(
                            config_body,
                            r"\bassertions\s*:\s*\{",
                            f"{rel}: Silver tables without requirePartitionFilter must define assertions.",
                        )
            elif rel.startswith("definitions/03_gold/"):
                self.assertEqual(
                    model_type,
                    "incremental",
                    f"{rel}: Gold marts must use type 'incremental' for partition-pruned merges.",
                )
                self.assertRegex(
                    config_body,
                    r"\bassertions\s*:\s*\{",
                    f"{rel}: Gold marts must define assertions.",
                )
                self.assertRegex(
                    config_body,
                    r"\bupdatePartitionFilter\s*:",
                    f"{rel}: Gold marts must define updatePartitionFilter.",
                )
            elif rel.startswith("definitions/04_consumption/"):
                self.assertEqual(
                    model_type,
                    "view",
                    f"{rel}: Consumption definitions must use type 'view'.",
                )
                self.assertRegex(
                    config_body,
                    r"\bdisabled\s*:",
                    f"{rel}: Consumption views must gate execution via disabled.",
                )
                for pii_col in ("customer_ic_number", "customer_email", "customer_name"):
                    self.assertNotIn(
                        pii_col,
                        clean_sql,
                        f"{rel}: Consumption views must not expose PII column '{pii_col}'.",
                    )

            if rel.startswith("definitions/03_gold/") and '${ref("fct_orders")}' in raw_text:
                self.assertRegex(
                    clean_sql,
                    r"\bWHERE\b[\s\S]*\border_date\b",
                    f"{rel}: queries over fct_orders must filter on order_date.",
                )

        pos_orders_bronze = (REPO_ROOT / "definitions/01_bronze/pos_orders_cdc.sqlx").read_text(
            encoding="utf-8"
        )
        self.assertIn("_metadata_deleted", pos_orders_bronze)
        self.assertIn("_cdc_sequence_num", pos_orders_bronze)

        pos_stream_bronze = (
            REPO_ROOT / "definitions/01_bronze/pos_orders_stream_cdc.sqlx"
        ).read_text(encoding="utf-8")
        self.assertIn("subscription_name", pos_stream_bronze)
        self.assertIn("publish_time", pos_stream_bronze)
        self.assertIn("_metadata_deleted", pos_stream_bronze)

        pos_batch_bronze = (
            REPO_ROOT / "definitions/01_bronze/pos_orders_batch_cdc.sqlx"
        ).read_text(encoding="utf-8")
        self.assertIn("_metadata_deleted", pos_batch_bronze)
        self.assertIn("_cdc_sequence_num", pos_batch_bronze)

        crm_customers_bronze = (
            REPO_ROOT / "definitions/01_bronze/crm_customers_cdc.sqlx"
        ).read_text(encoding="utf-8")
        self.assertIn("_metadata_deleted", crm_customers_bronze)
        self.assertIn("customer_email", crm_customers_bronze)

        fct_orders = (REPO_ROOT / "definitions/02_silver/fct_orders.sqlx").read_text(encoding="utf-8")
        self.assertIn("store_id", fct_orders)
        self.assertIn("policy_tags.piiRestrictedPolicyTag", fct_orders)
        self.assertIn("policy_tags.piiMaskedPolicyTag", fct_orders)
        self.assertIn("cdc_helpers.activeCdcFilter(", fct_orders)
        self.assertIn("cdc_helpers.filterCdcDeletes()", fct_orders)
        self.assertIn("cdc_helpers.lookbackDays()", fct_orders)
        self.assertIn("cdc_helpers.deduplicateCdc(", fct_orders)
        self.assertIn("include_stream_orders", fct_orders)
        self.assertIn("include_batch_orders", fct_orders)

        dim_customers = (REPO_ROOT / "definitions/02_silver/dim_customers.sqlx").read_text(
            encoding="utf-8"
        )
        self.assertIn("scd_type2.scd2PreviousHashSql", dim_customers)
        self.assertIn("scd_type2.scd2WindowColumnsSql", dim_customers)
        self.assertIn("cdc_helpers.activeCdcFilter(", dim_customers)
        self.assertIn("cdc_helpers.filterCdcDeletes()", dim_customers)
        self.assertIn("policy_tags.piiRestrictedPolicyTag()", dim_customers)
        self.assertIn("policy_tags.piiMaskedPolicyTag()", dim_customers)
        self.assertIn('"customer_ic_number"', dim_customers)

        assert_orders = (
            REPO_ROOT / "definitions/02_silver/assert_fct_orders_quality.sqlx"
        ).read_text(encoding="utf-8")
        self.assertIn("cdc_helpers.lookbackDays()", assert_orders)
        self.assertNotIn("DATE('1970-01-01')", assert_orders)

        for silver_model in ("fct_orders.sqlx", "dim_customers.sqlx"):
            silver_text = (REPO_ROOT / "definitions/02_silver" / silver_model).read_text(
                encoding="utf-8"
            )
            for line_no, line in enumerate(silver_text.splitlines(), start=1):
                if "_metadata_deleted" in line:
                    self.assertIn(
                        "cdc_helpers.filterCdcDeletes()",
                        line,
                        f"{silver_model}:{line_no}: _metadata_deleted reference must be gated by cdc_helpers.filterCdcDeletes().",
                    )

        retail_mart = (
            REPO_ROOT / "definitions/03_gold/retail/mart_store_performance.sqlx"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "dataform.projectConfig.vars.gold_retail_project || dataform.projectConfig.vars.gold_project",
            retail_mart,
        )
        self.assertIn(
            "dataform.projectConfig.vars.gold_retail_dataset || dataform.projectConfig.vars.gold_dataset",
            retail_mart,
        )

        xai_bronze = (REPO_ROOT / "definitions/01_bronze/ml_xai_audit_ledger.sqlx").read_text(encoding="utf-8")
        for col_name in (
            "decision_id",
            "entity_id",
            "decision_timestamp",
            "serving_track",
            "model_id",
            "model_version_id",
            "model_artifact_sha256",
            "container_image_digest",
            "schema_version",
            "explained_class",
            "approve_prob",
            "raw_margin",
            "base_logit",
            "shap_sum_logit",
            "shap_logit_map",
            "top_adverse_reasons",
            "feature_payload",
            "reason_rule_version",
        ):
            self.assertIn(col_name, xai_bronze)

        ml_features = (REPO_ROOT / "definitions/02_silver/ml_customer_features.sqlx").read_text(encoding="utf-8")
        self.assertNotIn("customer_ic_number", ml_features)
        self.assertIn('policy_tags.piiColumnConfig("Customer email address.", "masked")', ml_features)
        self.assertIn("requirePartitionFilter: true", ml_features)
        for feature_col in (
            "entity_id",
            "feature_timestamp",
            "tenure_months",
            "avg_monthly_spend",
            "rolling_cancelled_count_30d",
            "cancellation_rate_30d",
            "discount_utilization_ratio",
        ):
            self.assertIn(feature_col, ml_features)

        ml_features_assert = (
            REPO_ROOT / "definitions/02_silver/assert_ml_customer_features_quality.sqlx"
        ).read_text(encoding="utf-8")
        for check_expr in (
            "entity_id IS NULL",
            "feature_timestamp IS NULL",
            "tenure_months < 0",
            "cancellation_rate_30d < 0",
            "cancellation_rate_30d > 1",
        ):
            self.assertIn(check_expr, ml_features_assert)

        shap_assert = (REPO_ROOT / "definitions/02_silver/assert_xai_shap_additivity.sqlx").read_text(encoding="utf-8")
        self.assertIn("ABS((base_logit + shap_sum_logit) - raw_margin) > 0.00001 * GREATEST(1.0, ABS(raw_margin))", shap_assert)
        self.assertIn("container_image_digest", shap_assert)
        self.assertIn("model_artifact_sha256", shap_assert)

        xai_drift = (REPO_ROOT / "definitions/03_gold/mlops/mart_xai_shap_drift.sqlx").read_text(encoding="utf-8")
        self.assertIn("max_abs_attribution_shift", xai_drift)
        self.assertIn("prediction_jsd", xai_drift)

    def test_env_compilation_examples_valid(self):
        tag_pattern = re.compile(
            r"^projects/[a-z0-9-]+/locations/[a-z0-9-]+/taxonomies/[0-9]+/policyTags/[0-9]+$"
        )
        for env_name in ("dev", "uat", "prod"):
            env_path = REPO_ROOT / "envs" / f"{env_name}.compilation.json.example"
            data = json.loads(env_path.read_text(encoding="utf-8"))
            self.assertIn("defaultDatabase", data)
            self.assertIn("defaultSchema", data)
            self.assertIn("defaultLocation", data)
            self.assertIn("vars", data)
            env_vars = data["vars"]
            for var_name in REQUIRED_VARS:
                self.assertIn(var_name, env_vars, f"{env_path.name}: missing var {var_name}")
            if env_name in ("dev", "uat"):
                self.assertEqual(env_vars["shared_curated_project"], "")
                self.assertEqual(env_vars["shared_curated_dataset"], "")
                self.assertEqual(env_vars["bu_fin_curated_project"], "")
                self.assertEqual(env_vars["bu_fin_curated_dataset"], "")
            if env_name in ("uat", "prod"):
                self.assertEqual(env_vars["allow_untagged_pii"], "false")
                self.assertRegex(env_vars["pii_restricted_policy_tag"], tag_pattern)
                self.assertRegex(env_vars["pii_masked_policy_tag"], tag_pattern)
            if env_name == "prod":
                self.assertTrue(env_vars["shared_curated_project"])
                self.assertTrue(env_vars["shared_curated_dataset"])
                self.assertTrue(env_vars["bu_fin_curated_project"])
                self.assertTrue(env_vars["bu_fin_curated_dataset"])

    def test_quality_rules_and_governance_files(self):
        quality_text = (REPO_ROOT / "quality/silver_orders_quality.yaml").read_text(encoding="utf-8")
        self.assertRegex(quality_text, r"(?m)^rules:\s*$", "Missing top-level rules key in quality YAML.")
        for expected in (
            "nonNullExpectation",
            "order_id",
            "order_date",
            "rangeExpectation",
            "net_amount",
            'minValue: "0"',
            "strictMinEnabled: false",
        ):
            self.assertIn(expected, quality_text)

        codeowners = (REPO_ROOT / "CODEOWNERS").read_text(encoding="utf-8")
        for expected_owner_path in (
            "* @choo737",
            "/definitions/01_bronze/ @choo737 @example-org/data-platform-leads",
            "/definitions/02_silver/ @choo737 @example-org/analytics-engineering-leads",
            "/definitions/03_gold/finance/ @choo737 @example-org/finance-data-leads",
            "/definitions/03_gold/retail/ @choo737 @example-org/retail-data-leads",
            "/definitions/03_gold/mlops/ @choo737 @example-org/ml-platform-leads",
            "/definitions/04_consumption/ @choo737 @example-org/analytics-engineering-leads",
            "/quality/ @choo737 @example-org/data-governance-leads",
            "/.github/workflows/ @choo737 @example-org/platform-security-leads",
        ):
            self.assertIn(expected_owner_path, codeowners)
        self.assertLess(
            codeowners.index("* @choo737"),
            codeowners.index("/definitions/03_gold/mlops/ @choo737 @example-org/ml-platform-leads"),
        )
        self.assertLess(
            codeowners.index("* @choo737"),
            codeowners.index("/definitions/04_consumption/ @choo737 @example-org/analytics-engineering-leads"),
        )

        ci_text = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertRegex(ci_text, r"(?m)^permissions:\s*\n\s+contents:\s*read\b")
        self.assertRegex(ci_text, r"actions/checkout@[0-9a-f]{40}")
        self.assertRegex(ci_text, r"actions/setup-python@[0-9a-f]{40}")
        self.assertIn("python3 -m unittest discover -s tests -v", ci_text)
        self.assertIn("workflow_settings.yaml", ci_text)
        self.assertIn('not Path("package.json").exists()', ci_text)
        self.assertIn("allow_untagged_pii", ci_text)

        violations = suite_doc_contract.validate_repo_suite_contract(
            REPO_ROOT, "gcp-data-medallion"
        )
        self.assertEqual(violations, [], "\n".join(violations))

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(
            "\n# GCP Data Medallion\n",
            readme,
            "README.md must include '# GCP Data Medallion'.",
        )
        readme_h2_sections = [
            line.strip() for line in readme.splitlines() if line.startswith("## ")
        ]
        self.assertEqual(
            readme_h2_sections,
            list(CANONICAL_README_H2_SECTIONS),
            "README.md must follow the exact 5-Act canonical H2 outline.",
        )
        for expected_readme_item in (
            "https://github.com/choo737/gcp-launchpad",
            "https://github.com/choo737/gcp-foundation",
            "https://github.com/choo737/gcp-data-ingestion",
            "https://github.com/choo737/gcp-data-medallion",
            "docs/01-architecture-and-sqlx-reference.md",
            "docs/02-enterprise-operationalization-guide.md",
            "workflow_settings.yaml",
            "3.1.5",
            "dataform-dryrun.yml",
            "dataform-promote.yml",
            "GCP_WIF_PROVIDER",
            "GCP_WIF_SERVICE_ACCOUNT",
            "DATAFORM_REPO_PATH",
            "DATAFORM_RELEASE_CONFIG",
            "BRONZE_PROJECT",
            "SILVER_PROJECT",
            "GOLD_PROJECT",
            "PII_MASKED_POLICY_TAG",
            "PII_RESTRICTED_POLICY_TAG",
            "scripts/sync-medallion-env.py",
            "promotion-guard.sh uat",
            "04_consumption",
            "setup-data-medallion",
            "add-medallion-model",
            "split-domain-mesh",
        ):
            self.assertIn(expected_readme_item, readme)
        self.assertNotIn("25 data engineers", readme)

        arch_doc = (REPO_ROOT / "docs/01-architecture-and-sqlx-reference.md").read_text(
            encoding="utf-8"
        )
        for expected_arch_item in (
            "workflow_settings.yaml",
            "3.1.5",
            "> [!NOTE]",
            "google_bigquery_reservation",
            "modules/data/bigquery-reservations/",
            "Who Creates Bronze Tables",
            "Why Dataform Over dbt",
            "filter_cdc_deletes",
            "includes/cdc_helpers.js",
            "includes/policy_tags.js",
            "piiRestrictedPolicyTag",
            "piiMaskedPolicyTag",
            "scd_type2.scd2PreviousHashSql",
            "04_consumption",
            "BigQuery sharing",
            "restrictedExport",
            "BI Engine",
        ):
            self.assertIn(expected_arch_item, arch_doc)
        self.assertNotIn("25 data engineers", arch_doc)
        for var_name in REQUIRED_VARS:
            self.assertIn(var_name, arch_doc)

        ops_doc = (
            REPO_ROOT / "docs/02-enterprise-operationalization-guide.md"
        ).read_text(encoding="utf-8")
        for expected_ops_item in (
            "flowchart LR",
            "gh repo create",
            "CODEOWNERS",
            "QUESTIONNAIRE.md",
            "platform-context.json",
            "https://github.com/choo737/gcp-launchpad",
            "envs/{dev,uat,prod}.compilation.json",
            "dataform-dryrun.yml",
            "dataform-promote.yml",
            "git tag -a v1.0.0",
            "cdc_lookback_days",
            ".agents/skills/split-domain-mesh/SKILL.md",
            "01-architecture-and-sqlx-reference.md",
            "04_consumption",
            "BigQuery sharing",
            "restrictedExport",
            "scripts/sync-medallion-env.py",
            "promotion-guard.sh uat",
            "DATAFORM_RELEASE_CONFIG",
        ):
            self.assertIn(expected_ops_item, ops_doc)
        self.assertNotIn("25 data engineers", ops_doc)

        split_skill = (REPO_ROOT / ".agents/skills/split-domain-mesh/SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("25 data engineers", split_skill)

    def test_onboarding_docs_skills_and_gitignore(self):
        gitignore_lines = {
            line.strip()
            for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        for ignored_entry in (
            "platform-context.json",
            "envs/*.compilation.json",
            ".cm_project",
            ".codemender/",
        ):
            self.assertIn(ignored_entry, gitignore_lines)

        git_bin = shutil.which("git")
        if git_bin is not None:
            for should_ignore in (
                "platform-context.json",
                "envs/dev.compilation.json",
                "envs/uat.compilation.json",
                "envs/prod.compilation.json",
            ):
                proc = subprocess.run(
                    [git_bin, "check-ignore", "-q", should_ignore],
                    cwd=REPO_ROOT,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"{should_ignore} must be gitignored.")

            for must_stay_tracked in (
                "envs/dev.compilation.json.example",
                "envs/uat.compilation.json.example",
                "envs/prod.compilation.json.example",
            ):
                proc = subprocess.run(
                    [git_bin, "check-ignore", "-q", must_stay_tracked],
                    cwd=REPO_ROOT,
                    check=False,
                )
                self.assertNotEqual(
                    proc.returncode,
                    0,
                    f"{must_stay_tracked} must not be gitignored.",
                )

        questionnaire = (REPO_ROOT / "QUESTIONNAIRE.md").read_text(encoding="utf-8")
        for expected in (
            "https://github.com/choo737/gcp-launchpad",
            "platform-context.json",
            "existing_landing_zone.core_storage_project_id",
            "Greenfield Suite",
            "Brownfield Standalone BigQuery",
            "definitions/01_bronze/*.sqlx",
            "workflow_settings.yaml",
            "envs/{dev,uat,prod}.compilation.json",
            "quality/silver_orders_quality.yaml",
            "filter_cdc_deletes",
            "include_stream_orders",
            "include_batch_orders",
            "sandbox_poc",
            "enterprise_standard",
            "regulated_fsi_rmit",
            "allow_untagged_pii",
            "pii_restricted_policy_tag",
            "pii_masked_policy_tag",
            "pii_policy_tag",
            "cdc_lookback_days",
            "gold_project",
            "gold_retail_project",
            ".agents/skills/split-domain-mesh/SKILL.md",
            "GCP_WIF_PROVIDER",
            "GCP_WIF_SERVICE_ACCOUNT",
            "DATAFORM_REPO_PATH",
            "dataform-dryrun.yml",
            "dataform-promote.yml",
        ):
            self.assertIn(expected, questionnaire)

        setup_skill = (
            REPO_ROOT / ".agents/skills/setup-data-medallion/SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertRegex(setup_skill, r"(?ms)^---\nname:\s*setup-data-medallion\n.*?^---")
        for expected in (
            "choo737/gcp-launchpad",
            "platform-context.json",
            "QUESTIONNAIRE.md",
            "workflow_settings.yaml",
            "3.1.5",
            "package.json",
            "envs/{dev,uat,prod}.compilation.json",
            "envs/dev.compilation.json.example",
            "include_stream_orders",
            "include_batch_orders",
            "allow_untagged_pii",
            "cdc_lookback_days",
            "GCP_WIF_PROVIDER",
            "GCP_WIF_SERVICE_ACCOUNT",
            "DATAFORM_REPO_PATH",
            "gh repo create",
            "--private",
            "make test",
        ):
            self.assertIn(expected, setup_skill)
        self.assertIn("core_storage_project_id", setup_skill)
        self.assertNotIn("Map `compute_project_id` to `silver_project`", setup_skill)
        self.assertNotIn("existing_landing_zone.compute_project_id", questionnaire)

        for doc_name in ("README.md", "AGENTS.md", "CLAUDE.md"):
            doc_text = (REPO_ROOT / doc_name).read_text(encoding="utf-8")
            self.assertIn("QUESTIONNAIRE.md", doc_text, f"{doc_name} must reference QUESTIONNAIRE.md.")
            self.assertIn(
                ".agents/skills/setup-data-medallion/SKILL.md",
                doc_text,
                f"{doc_name} must register setup-data-medallion.",
            )
            self.assertIn(
                "https://github.com/choo737/gcp-launchpad",
                doc_text,
                f"{doc_name} must reference gcp-launchpad.",
            )
            self.assertIn(
                "platform-context.json",
                doc_text,
                f"{doc_name} must document platform-context.json.",
            )

        agents_text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(".agents/skills/add-medallion-model/SKILL.md", agents_text)
        self.assertIn(".agents/skills/split-domain-mesh/SKILL.md", agents_text)
        self.assertIn("docs/01-architecture-and-sqlx-reference.md", agents_text)
        self.assertIn("docs/02-enterprise-operationalization-guide.md", agents_text)
        claude_text = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("docs/01-architecture-and-sqlx-reference.md", claude_text)
        self.assertIn("docs/02-enterprise-operationalization-guide.md", claude_text)
        self.assertFalse((REPO_ROOT / "GEMINI.md").exists(), "GEMINI.md must not exist.")

    def test_dataform_workflows_security_and_contract(self):
        workflow_files = sorted((REPO_ROOT / ".github/workflows").glob("*.yml"))
        for wf_path in workflow_files:
            wf_text = wf_path.read_text(encoding="utf-8")
            uses_refs = re.findall(r"uses:\s*([^\s#]+)", wf_text)
            self.assertGreaterEqual(len(uses_refs), 1, f"{wf_path.name}: expected pinned actions.")
            for ref in uses_refs:
                self.assertRegex(
                    ref,
                    r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$",
                    f"{wf_path.name}: action '{ref}' must be pinned to a 40-char commit SHA.",
                )

            in_run_block = False
            run_indent = 0
            for line_no, raw_line in enumerate(wf_text.splitlines(), start=1):
                stripped = raw_line.strip()
                indent = len(raw_line) - len(raw_line.lstrip(" "))
                if in_run_block:
                    if stripped and indent <= run_indent:
                        in_run_block = False
                    else:
                        self.assertNotIn(
                            "${{",
                            raw_line,
                            f"{wf_path.name}:{line_no}: GitHub Actions expression interpolation inside run block is forbidden.",
                        )
                        continue
                if re.match(r"^(?:-\s*)?run\s*:\s*\|", stripped):
                    in_run_block = True
                    run_indent = indent
                elif re.match(r"^(?:-\s*)?run\s*:", stripped):
                    self.assertNotIn(
                        "${{",
                        raw_line,
                        f"{wf_path.name}:{line_no}: GitHub Actions expression interpolation inside run line is forbidden.",
                    )

        dryrun = (REPO_ROOT / ".github/workflows/dataform-dryrun.yml").read_text(encoding="utf-8")
        self.assertRegex(dryrun, r"(?m)^\s*workflow_dispatch:\s*$")
        self.assertRegex(dryrun, r"(?m)^\s*pull_request:\s*$")
        self.assertRegex(dryrun, r"(?m)^permissions:\s*\n\s+contents:\s*read\s*\n\njobs:")
        self.assertIn("Partial PII policy tag configuration", dryrun)
        self.assertIn("id-token: write", dryrun)
        self.assertIn("python3 -m unittest discover -s tests -v", dryrun)
        dryrun_job = dryrun.split("\n  dataform-compile-dryrun:\n", 1)[1]
        self.assertIn("environment: dev", dryrun_job)
        self.assertIn(
            "if: github.event_name == 'workflow_dispatch' || github.event_name == 'push' || github.event.pull_request.head.repo.full_name == github.repository",
            dryrun_job,
        )
        self.assertNotIn("vars.", dryrun_job.split("steps:", 1)[0])
        self.assertIn("id: check_vars", dryrun_job)
        self.assertIn("EVENT_NAME: ${{ github.event_name }}", dryrun_job)
        self.assertIn("ENABLE_PR_WIF: ${{ vars.ENABLE_PR_WIF }}", dryrun_job)
        self.assertIn("IAC_OUTPUTS_BUCKET: ${{ vars.IAC_OUTPUTS_BUCKET }}", dryrun_job)
        self.assertIn("google-github-actions/setup-gcloud@aa5489c8933f4cc7a4f7d45035b3b1440c9c10db", dryrun_job)
        self.assertIn("--github-output", dryrun_job)
        self.assertIn("vars.DATAFORM_REPO_PATH || steps.sync_outputs.outputs.dataform_repo_path", dryrun_job)
        self.assertIn("steps.check_vars.outputs.ready == 'true'", dryrun_job)
        for doc_rel in ("README.md", "docs/02-enterprise-operationalization-guide.md"):
            doc_txt = (REPO_ROOT / doc_rel).read_text(encoding="utf-8")
            self.assertIn("ENABLE_PR_WIF=true", doc_txt, f"{doc_rel} missing ENABLE_PR_WIF=true")
            self.assertIn("refs/pull/*", doc_txt, f"{doc_rel} missing refs/pull/*")
        self.assertIn("https://dataform.googleapis.com/v1/", dryrun)
        self.assertNotIn("v1beta1", dryrun)
        self.assertIn("codeCompilationConfig", dryrun)
        self.assertIn("PII_MASKED_POLICY_TAG", dryrun)
        self.assertIn("PII_RESTRICTED_POLICY_TAG", dryrun)
        self.assertIn('"allow_untagged_pii"] = "false"', dryrun)
        self.assertIn("actions/checkout@11d5960a326750d5838078e36cf38b85af677262", dryrun)
        self.assertIn("google-github-actions/auth@7c6bc770dae815cd3e89ee6cdf493a5fab2cc093", dryrun)
        self.assertIn("workload_identity_provider: ${{ vars.GCP_WIF_PROVIDER }}", dryrun)
        self.assertIn("service_account: ${{ vars.GCP_WIF_SERVICE_ACCOUNT }}", dryrun)
        self.assertIn("token_format: access_token", dryrun)
        self.assertIn("urllib.request", dryrun)
        self.assertIn("GITHUB_HEAD_REF", dryrun)
        self.assertIn("compilationResults", dryrun)
        self.assertIn("compilationErrors", dryrun)
        self.assertNotRegex(dryrun, r"\bcurl\b")

        # Exercise check_vars step logic across all-missing, partial, and all-set states.
        import os as _os_dry
        import tempfile as _tmp_dry
        import textwrap as _tw_dry

        check_match = re.search(
            r"- name: Check Dataform dry-run environment variables.*?run: \|\n(.*?)\n\s+- name: Checkout repository",
            dryrun,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(check_match, "Missing check_vars run block in dataform-dryrun.yml")
        check_script = _tw_dry.dedent(check_match.group(1))
        pr_warn = (
            "Pull request auth is off by default. "
            "Set ENABLE_PR_WIF=true only after adding refs/pull/* and a read-only identity in 00-bootstrap."
        )
        with _tmp_dry.TemporaryDirectory() as td:
            td_path = Path(td)
            for case_name, env_vals, exp_rc, exp_ready, exp_marker in (
                (
                    "pr_no_opt_in",
                    {
                        "EVENT_NAME": "pull_request",
                        "ENABLE_PR_WIF": "",
                        "GCP_WIF_PROVIDER": "p",
                        "GCP_WIF_SERVICE_ACCOUNT": "s",
                        "DATAFORM_REPO_PATH": "r",
                        "IAC_OUTPUTS_BUCKET": "",
                    },
                    0,
                    "ready=false",
                    "::warning::",
                ),
                (
                    "pr_with_opt_in",
                    {
                        "EVENT_NAME": "pull_request",
                        "ENABLE_PR_WIF": "true",
                        "GCP_WIF_PROVIDER": "p",
                        "GCP_WIF_SERVICE_ACCOUNT": "s",
                        "DATAFORM_REPO_PATH": "",
                        "IAC_OUTPUTS_BUCKET": "bkt",
                    },
                    0,
                    "ready=true",
                    "",
                ),
                (
                    "all_missing",
                    {
                        "EVENT_NAME": "push",
                        "ENABLE_PR_WIF": "",
                        "GCP_WIF_PROVIDER": "",
                        "GCP_WIF_SERVICE_ACCOUNT": "",
                        "DATAFORM_REPO_PATH": "",
                        "IAC_OUTPUTS_BUCKET": "",
                    },
                    0,
                    "ready=false",
                    "::warning::",
                ),
                (
                    "partial",
                    {
                        "EVENT_NAME": "push",
                        "ENABLE_PR_WIF": "",
                        "GCP_WIF_PROVIDER": "p",
                        "GCP_WIF_SERVICE_ACCOUNT": "",
                        "DATAFORM_REPO_PATH": "r",
                        "IAC_OUTPUTS_BUCKET": "",
                    },
                    1,
                    "",
                    "::error::",
                ),
                (
                    "partial_missing_bucket_and_repo",
                    {
                        "EVENT_NAME": "push",
                        "ENABLE_PR_WIF": "",
                        "GCP_WIF_PROVIDER": "p",
                        "GCP_WIF_SERVICE_ACCOUNT": "s",
                        "DATAFORM_REPO_PATH": "",
                        "IAC_OUTPUTS_BUCKET": "",
                    },
                    1,
                    "",
                    "::error::",
                ),
                (
                    "all_set_via_repo",
                    {
                        "EVENT_NAME": "push",
                        "ENABLE_PR_WIF": "",
                        "GCP_WIF_PROVIDER": "p",
                        "GCP_WIF_SERVICE_ACCOUNT": "s",
                        "DATAFORM_REPO_PATH": "r",
                        "IAC_OUTPUTS_BUCKET": "",
                    },
                    0,
                    "ready=true",
                    "",
                ),
                (
                    "all_set_via_bucket",
                    {
                        "EVENT_NAME": "push",
                        "ENABLE_PR_WIF": "",
                        "GCP_WIF_PROVIDER": "p",
                        "GCP_WIF_SERVICE_ACCOUNT": "s",
                        "DATAFORM_REPO_PATH": "",
                        "IAC_OUTPUTS_BUCKET": "bkt",
                    },
                    0,
                    "ready=true",
                    "",
                ),
            ):
                gh_out = td_path / f"{case_name}.out"
                gh_sum = td_path / f"{case_name}.sum"
                gh_out.write_text("", encoding="utf-8")
                gh_sum.write_text("", encoding="utf-8")
                sub_env = dict(_os_dry.environ)
                sub_env.update(env_vals)
                sub_env["GITHUB_OUTPUT"] = str(gh_out)
                sub_env["GITHUB_STEP_SUMMARY"] = str(gh_sum)
                res = subprocess.run(
                    ["bash", "-euo", "pipefail", "-c", check_script],
                    env=sub_env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, exp_rc, f"{case_name}: {res.stdout} {res.stderr}")
                if exp_ready:
                    self.assertIn(exp_ready, gh_out.read_text(encoding="utf-8"))
                if exp_marker:
                    self.assertIn(exp_marker, res.stdout)
                if case_name == "pr_no_opt_in":
                    self.assertIn(pr_warn, res.stdout)
                    self.assertIn(pr_warn, gh_sum.read_text(encoding="utf-8"))
                if case_name == "all_missing":
                    summary_txt = gh_sum.read_text(encoding="utf-8")
                    self.assertIn("dev", summary_txt)
                    self.assertIn("GCP_WIF_PROVIDER", summary_txt)

        promote = (REPO_ROOT / ".github/workflows/dataform-promote.yml").read_text(encoding="utf-8")
        self.assertRegex(promote, r"(?m)^permissions:\s*\n\s+contents:\s*read\s*\n\njobs:")
        self.assertEqual(promote.count("id-token: write"), 3)
        self.assertIn("environment: dev", promote)
        self.assertIn("environment: uat", promote)
        self.assertIn("environment: prod", promote)
        self.assertIn("dev-main", promote)
        self.assertIn("uat-main", promote)
        self.assertIn("prod-main", promote)
        self.assertIn("prod-release", promote)
        self.assertIn("https://dataform.googleapis.com/v1/", promote)
        self.assertNotIn("v1beta1", promote)
        self.assertIn("releaseCompilationResult", promote)
        self.assertIn('"allow_untagged_pii": "false"', promote)
        self.assertIn("refs/tags/v", promote)
        self.assertEqual(promote.count('api_request("GET", release_url, token)'), 3)
        self.assertIn('"defaultSchema"', promote)
        self.assertIn('"defaultLocation"', promote)
        self.assertIn('"assertionSchema"', promote)
        self.assertIn("deployments: read", promote)
        self.assertIn("fetch-depth: 0", promote)
        self.assertIn("./scripts/ci/promotion-guard.sh uat", promote)
        self.assertIn("IAC_OUTPUTS_BUCKET", promote)
        self.assertIn("google-github-actions/setup-gcloud@aa5489c8933f4cc7a4f7d45035b3b1440c9c10db", promote)
        self.assertIn("--github-output", promote)
        self.assertIn("vars.DATAFORM_REPO_PATH || steps.sync_outputs.outputs.dataform_repo_path", promote)
        self.assertIn("vars.DATAFORM_RELEASE_CONFIG || steps.sync_outputs.outputs.dataform_release_config", promote)
        self.assertNotRegex(promote, r"\bcurl\b")

        # Execute each promote job's Python block against a fake Dataform HTTP server to verify GET-then-PATCH preservation.
        import io
        import textwrap
        import urllib.request

        py_blocks = re.findall(r"python3 - << 'EOF'\n(.*?)\n\s+EOF", promote, flags=re.DOTALL)
        self.assertEqual(len(py_blocks), 3)
        for job_idx, raw_block in enumerate(py_blocks):
            script_src = textwrap.dedent(raw_block)
            requests_seen = []

            class _FakeResp:
                def __init__(self, obj):
                    self._body = json.dumps(obj).encode("utf-8")

                def read(self):
                    return self._body

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def _fake_urlopen(req, timeout=60):
                method = req.get_method()
                body = json.loads(req.data.decode("utf-8")) if req.data else None
                requests_seen.append((method, req.full_url, body))
                if method == "GET":
                    return _FakeResp({
                        "codeCompilationConfig": {
                            "defaultDatabase": "tf-silver-proj",
                            "defaultSchema": "ent_silver_curated",
                            "defaultLocation": "asia-southeast1",
                            "assertionSchema": "ent_silver_assertions",
                            "vars": {
                                "ml_audit_project": "tf-ml-ops-proj",
                                "ml_audit_dataset": "ent_ml_xai_audit",
                                "gold_retail_project": "tf-gold-retail",
                                "gold_retail_dataset": "ent_gold_retail",
                                "include_stream_orders": "true",
                                "include_batch_orders": "true",
                            },
                        }
                    })
                if method == "POST" and req.full_url.endswith("/compilationResults"):
                    return _FakeResp({"name": "projects/p/locations/r/repositories/repo/compilationResults/comp-1", "compilationErrors": []})
                return _FakeResp({})

            env_patch = {
                "TARGET_ENV": ("dev", "uat", "prod")[job_idx],
                "DEFAULT_RELEASE_CONFIG": ("dev-main", "uat-main", "prod-main")[job_idx],
                "DATAFORM_REPO_PATH": "projects/p/locations/asia-southeast1/repositories/repo",
                "RELEASE_CONFIG_ID": "",
                "GCP_ACCESS_TOKEN": "tok-123",
                "INPUT_GIT_COMMITISH": "v1.0.0",
                "BRONZE_PROJECT": "ci-bronze-proj",
                "SILVER_PROJECT": "",
                "GOLD_PROJECT": "",
                "PII_MASKED_POLICY_TAG": "",
                "PII_RESTRICTED_POLICY_TAG": "",
                "REQUIRE_STRICT_PII": "false",
            }
            orig_env = {}
            orig_urlopen = urllib.request.urlopen
            try:
                import os as _os
                for k, v in env_patch.items():
                    orig_env[k] = _os.environ.get(k)
                    _os.environ[k] = v
                urllib.request.urlopen = _fake_urlopen
                exec(compile(script_src, f"promote_job_{job_idx}", "exec"), {"__name__": "__main__"})
            finally:
                urllib.request.urlopen = orig_urlopen
                for k, old_v in orig_env.items():
                    if old_v is None:
                        _os.environ.pop(k, None)
                    else:
                        _os.environ[k] = old_v

            patch_calls = [r for r in requests_seen if r[0] == "PATCH" and "codeCompilationConfig" in r[1]]
            self.assertEqual(len(patch_calls), 1)
            dry_compile_idx = next(
                idx for idx, r in enumerate(requests_seen)
                if r[0] == "POST" and r[1].endswith("/compilationResults") and "gitCommitish" in (r[2] or {})
            )
            patch_idx = next(
                idx for idx, r in enumerate(requests_seen)
                if r[0] == "PATCH" and "codeCompilationConfig" in r[1]
            )
            self.assertLess(dry_compile_idx, patch_idx, f"Job {job_idx} must dry-compile before PATCHing releaseConfig")
            patched_cfg = patch_calls[0][2]["codeCompilationConfig"]
            self.assertEqual(patched_cfg["defaultDatabase"], "tf-silver-proj")
            self.assertEqual(patched_cfg["defaultSchema"], "ent_silver_curated")
            self.assertEqual(patched_cfg["defaultLocation"], "asia-southeast1")
            self.assertEqual(patched_cfg["assertionSchema"], "ent_silver_assertions")
            self.assertEqual(patched_cfg["vars"]["ml_audit_project"], "tf-ml-ops-proj")
            self.assertEqual(patched_cfg["vars"]["ml_audit_dataset"], "ent_ml_xai_audit")
            self.assertEqual(patched_cfg["vars"]["gold_retail_project"], "tf-gold-retail")
            self.assertEqual(patched_cfg["vars"]["include_stream_orders"], "true")
            self.assertEqual(patched_cfg["vars"]["bronze_project"], "ci-bronze-proj")

        # Verify promote-prod rejects mutable branch names such as main even on workflow_dispatch.
        prod_src = textwrap.dedent(py_blocks[2])
        orig_env = {}
        try:
            import os as _os
            for k, v in {
                "TARGET_ENV": "prod",
                "DEFAULT_RELEASE_CONFIG": "prod-main",
                "DATAFORM_REPO_PATH": "projects/p/locations/asia-southeast1/repositories/repo",
                "RELEASE_CONFIG_ID": "",
                "GCP_ACCESS_TOKEN": "tok-123",
                "INPUT_GIT_COMMITISH": "main",
                "BRONZE_PROJECT": "ci-bronze-proj",
                "SILVER_PROJECT": "",
                "GOLD_PROJECT": "",
                "PII_MASKED_POLICY_TAG": "",
                "PII_RESTRICTED_POLICY_TAG": "",
            }.items():
                orig_env[k] = _os.environ.get(k)
                _os.environ[k] = v
            with self.assertRaises(SystemExit) as ctx:
                exec(compile(prod_src, "promote_prod_reject_main", "exec"), {"__name__": "__main__"})
            self.assertIn("immutable release tag", str(ctx.exception))
        finally:
            for k, old_v in orig_env.items():
                if old_v is None:
                    _os.environ.pop(k, None)
                else:
                    _os.environ[k] = old_v

    def test_markdown_prose_sentence_length(self):
        actual_md_files = {
            path.relative_to(REPO_ROOT).as_posix()
            for path in iter_repo_files()
            if path.suffix == ".md"
        }
        self.assertEqual(
            set(MARKDOWN_DOC_FILES),
            actual_md_files,
            "MARKDOWN_DOC_FILES must include every .md file in the repository.",
        )
        for rel_path in MARKDOWN_DOC_FILES:
            text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
            for line in extract_markdown_prose_lines(text):
                sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]
                for sentence in sentences:
                    ws_words = [w for w in sentence.split() if w]
                    self.assertLessEqual(
                        len(ws_words),
                        20,
                        f"{rel_path}: prose sentence exceeds 20 words ({len(ws_words)}): {sentence}",
                    )
                    words = re.findall(r"[A-Za-z0-9_./:-]+", sentence)
                    self.assertLessEqual(
                        len(words),
                        20,
                        f"{rel_path}: prose sentence exceeds 20 words ({len(words)}): {sentence}",
                    )

    def test_no_leaked_internal_identifiers(self):
        alnum_re = re.compile(r"[a-z0-9]+")
        for file_path in iter_repo_files():
            rel = file_path.relative_to(REPO_ROOT).as_posix()
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            lowered = text.lower()

            tokens = alnum_re.findall(lowered)
            for idx, tok in enumerate(tokens):
                digest = hashlib.sha256(tok.encode("utf-8")).hexdigest()
                self.assertNotIn(
                    digest,
                    FORBIDDEN_TOKEN_SHA256,
                    f"{rel}: detected forbidden customer or internal identifier token.",
                )
                if idx + 1 < len(tokens):
                    pair_digest = hashlib.sha256((tok + tokens[idx + 1]).encode("utf-8")).hexdigest()
                    self.assertNotIn(
                        pair_digest,
                        FORBIDDEN_TOKEN_SHA256,
                        f"{rel}: detected forbidden customer or internal identifier token pair.",
                    )

            for size in FORBIDDEN_TOKEN_LENGTHS:
                if len(lowered) < size:
                    continue
                for idx in range(len(lowered) - size + 1):
                    digest = hashlib.sha256(lowered[idx : idx + size].encode("utf-8")).hexdigest()
                    self.assertNotIn(
                        digest,
                        FORBIDDEN_TOKEN_SHA256,
                        f"{rel}: detected forbidden internal identifier substring.",
                    )

            for pattern, label in FORBIDDEN_REGEXES:
                self.assertIsNone(
                    pattern.search(text),
                    f"{rel}: detected forbidden {label}.",
                )

    def test_no_decorative_emojis_or_section_symbol(self):
        section_char = "\u00a7"
        for file_path in iter_repo_files():
            rel = file_path.relative_to(REPO_ROOT).as_posix()
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            self.assertNotIn(section_char, text, f"{rel}: forbidden section symbol found.")
            self.assertIsNone(
                EMOJI_PATTERN.search(text),
                f"{rel}: decorative emoji character found.",
            )

    def test_no_blacklisted_ai_words(self):
        pattern = re.compile(
            r"\b(?:" + "|".join(re.escape(word) for word in AI_BLACKLIST) + r")\b",
            re.IGNORECASE,
        )
        for file_path in iter_repo_files():
            rel = file_path.relative_to(REPO_ROOT).as_posix()
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            if file_path.resolve() == THIS_FILE:
                text = re.sub(
                    r"# BEGIN_AI_BLACKLIST.*?# END_AI_BLACKLIST",
                    "",
                    text,
                    flags=re.DOTALL,
                )
            match = pattern.search(text)
            self.assertIsNone(
                match,
                f"{rel}: forbidden AI filler term '{match.group(0) if match else ''}'.",
            )

    def test_visual_assets_have_valid_headers(self):
        webp_path = REPO_ROOT / "assets" / "cloud-city-medallion.webp"
        gif_path = REPO_ROOT / "assets" / "cloud-city-medallion.gif"

        self.assertTrue(webp_path.is_file(), f"Missing {webp_path}")
        self.assertGreater(webp_path.stat().st_size, 100_000)

        webp_head = webp_path.read_bytes()[:12]
        self.assertEqual(webp_head[:4], b"RIFF")
        self.assertEqual(webp_head[8:12], b"WEBP")

        self.assertFalse(gif_path.exists(), f"Duplicate GIF asset must not exist: {gif_path}")

    def test_sync_medallion_env_script(self):
        import os
        import shlex
        import stat
        import tempfile

        script_path = REPO_ROOT / "scripts/sync-medallion-env.py"
        self.assertTrue(script_path.is_file(), "Missing scripts/sync-medallion-env.py")
        self.assertTrue(os.access(script_path, os.X_OK), "scripts/sync-medallion-env.py must be executable")

        makefile_txt = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertRegex(makefile_txt, r"(?m)^sync-env:")

        masked_tag = "projects/acmecorp-prod-gov/locations/asia-southeast1/taxonomies/101/policyTags/201"
        restricted_tag = "projects/acmecorp-prod-gov/locations/asia-southeast1/taxonomies/101/policyTags/202"
        wif_provider = "projects/1122334455/locations/global/workloadIdentityPools/gh-pool/providers/gh-oidc"
        sa_email = "dataform-ci@acmecorp-prod-etl.iam.gserviceaccount.com"

        sample_outputs = {
            "core_storage_project_id": {"value": "acmecorp-prod-core"},
            "bronze_dataset_id": {"value": "bronze_raw"},
            "silver_dataset_id": {"value": "silver_curated"},
            "primary_gold_project_id": {"value": "acmecorp-prod-gold"},
            "primary_gold_dataset_id": {"value": "gold_finance"},
            "domain_storage_project_ids": {"value": {"retail": "acmecorp-prod-retail"}},
            "domain_gold_dataset_ids": {"value": {"retail": "gold_retail"}},
            "assertions_dataset_id": {"value": "silver_assertions"},
            "region": {"value": "asia-southeast1"},
            "pii_masked_policy_tag_id": {"value": masked_tag},
            "pii_restricted_policy_tag_id": {"value": restricted_tag},
            "ml_ops_project_id": {"value": "acmecorp-prod-mlops"},
            "ml_audit_dataset_id": {"value": "ml_xai_audit"},
            "shared_curated_dataset": {
                "value": {
                    "project_id": "acmecorp-prod-shared",
                    "dataset_id": "shared_curated",
                }
            },
            "bu_curated_datasets": {
                "value": {
                    "fin": {
                        "project_id": "acmecorp-prod-bi-fin",
                        "dataset_id": "curated_fin",
                    }
                }
            },
            "etl_compute_project_id": {"value": "acmecorp-prod-etl"},
            "dataform_repository_name": {"value": "medallion"},
            "dataform_release_config_name": {"value": "prod-release"},
            "wif_provider_name": {"value": wif_provider},
            "dataform_ci_sa_email": {"value": sa_email},
            "enable_pubsub_stream": {"value": True},
            "enable_batch_job": {"value": False},
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            outputs_path = tmp / "foundation-outputs.json"
            out_prod = tmp / "prod.compilation.json"
            outputs_path.write_text(json.dumps(sample_outputs), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(outputs_path),
                    "--out",
                    str(out_prod),
                    "--print-gh-vars",
                ],
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(stat.S_IMODE(out_prod.stat().st_mode), 0o600)

            compiled = json.loads(out_prod.read_text(encoding="utf-8"))
            self.assertEqual(compiled["defaultDatabase"], "acmecorp-prod-core")
            self.assertEqual(compiled["defaultSchema"], "silver_curated")
            self.assertEqual(compiled["defaultLocation"], "asia-southeast1")
            self.assertEqual(compiled["assertionSchema"], "silver_assertions")
            v = compiled["vars"]
            for var_name in REQUIRED_VARS:
                self.assertIn(var_name, v)
            self.assertEqual(v["allow_untagged_pii"], "false")
            self.assertEqual(v["gold_retail_project"], "acmecorp-prod-retail")
            self.assertEqual(v["gold_retail_dataset"], "gold_retail")
            self.assertEqual(v["shared_curated_project"], "acmecorp-prod-shared")
            self.assertEqual(v["shared_curated_dataset"], "shared_curated")
            self.assertEqual(v["bu_fin_curated_project"], "acmecorp-prod-bi-fin")
            self.assertEqual(v["bu_fin_curated_dataset"], "curated_fin")
            self.assertEqual(v["ml_audit_project"], "acmecorp-prod-mlops")
            self.assertEqual(v["ml_audit_dataset"], "ml_xai_audit")
            self.assertEqual(v["include_stream_orders"], "true")
            self.assertEqual(v["include_batch_orders"], "false")

            expected_gh_vars = {
                "GCP_WIF_PROVIDER": wif_provider,
                "GCP_WIF_SERVICE_ACCOUNT": sa_email,
                "DATAFORM_REPO_PATH": "projects/acmecorp-prod-etl/locations/asia-southeast1/repositories/medallion",
                "DATAFORM_RELEASE_CONFIG": "prod-release",
                "BRONZE_PROJECT": "acmecorp-prod-core",
                "SILVER_PROJECT": "acmecorp-prod-core",
                "GOLD_PROJECT": "acmecorp-prod-gold",
                "PII_MASKED_POLICY_TAG": masked_tag,
                "PII_RESTRICTED_POLICY_TAG": restricted_tag,
            }
            stdout_lines = proc.stdout.strip().splitlines()
            self.assertEqual(len(stdout_lines), 9)
            for idx, (var_name, expected_val) in enumerate(expected_gh_vars.items()):
                tokens = shlex.split(stdout_lines[idx])
                self.assertEqual(
                    tokens,
                    ["gh", "variable", "set", var_name, "--env", "prod", "--body", expected_val],
                )

            # Verify --env dev without PII tags allows untagged PII, whereas uat enforces false.
            minimal_outputs = {
                "core_project_id": "acmecorp-dev-core",
                "primary_gold_project_id": "acmecorp-dev-gold",
            }
            min_path = tmp / "min.json"
            min_path.write_text(json.dumps(minimal_outputs), encoding="utf-8")
            out_dev = tmp / "dev.compilation.json"
            out_uat = tmp / "uat.compilation.json"

            dev_proc = subprocess.run(
                [sys.executable, str(script_path), "--env", "dev", "--outputs-file", str(min_path), "--out", str(out_dev)],
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dev_proc.returncode, 0, dev_proc.stderr)
            self.assertEqual(json.loads(out_dev.read_text(encoding="utf-8"))["vars"]["allow_untagged_pii"], "true")

            uat_proc = subprocess.run(
                [sys.executable, str(script_path), "--env", "uat", "--outputs-file", str(min_path), "--out", str(out_uat)],
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(uat_proc.returncode, 0, uat_proc.stderr)
            self.assertEqual(json.loads(out_uat.read_text(encoding="utf-8"))["vars"]["allow_untagged_pii"], "false")

            # Verify --from-gcs invokes gcloud storage cat via fake gcloud binary on PATH.
            fake_bin = tmp / "bin"
            fake_bin.mkdir()
            fake_gcloud = fake_bin / "gcloud"
            fake_gcloud.write_text(
                f"#!/usr/bin/env bash\ncat {shlex.quote(str(outputs_path))}\n",
                encoding="utf-8",
            )
            fake_gcloud.chmod(0o755)
            out_gcs = tmp / "gcs.compilation.json"
            env_with_fake = dict(os.environ)
            env_with_fake["PATH"] = f"{fake_bin}:{env_with_fake.get('PATH', '')}"
            gcs_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--from-gcs",
                    "gs://acmecorp-iac-outputs/prod/foundation-outputs.json",
                    "--out",
                    str(out_gcs),
                ],
                cwd=REPO_ROOT,
                env=env_with_fake,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(gcs_proc.returncode, 0, gcs_proc.stderr)
            self.assertEqual(json.loads(out_gcs.read_text(encoding="utf-8"))["vars"]["bu_fin_curated_project"], "acmecorp-prod-bi-fin")

            # Reject injected or malformed IDs before writing or printing shell commands.
            bad_outputs = {
                "core_storage_project_id": "acmecorp-prod-core; rm -rf /",
                "primary_gold_project_id": "acmecorp-prod-gold",
            }
            bad_path = tmp / "bad.json"
            bad_out = tmp / "bad.compilation.json"
            bad_path.write_text(json.dumps(bad_outputs), encoding="utf-8")
            bad_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(bad_path),
                    "--out",
                    str(bad_out),
                    "--print-gh-vars",
                ],
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_proc.returncode, 0)
            self.assertFalse(bad_out.exists())
            self.assertEqual(bad_proc.stdout, "")

            bad_bu = {
                "core_storage_project_id": "acmecorp-prod-core",
                "primary_gold_project_id": "acmecorp-prod-gold",
                "bu_curated_datasets": {"fin": {"project_id": "bad$(whoami)", "dataset_id": "curated_fin"}},
            }
            bad_bu_path = tmp / "bad_bu.json"
            bad_bu_path.write_text(json.dumps(bad_bu), encoding="utf-8")
            bad_bu_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(bad_bu_path),
                    "--out",
                    str(bad_out),
                ],
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_bu_proc.returncode, 0)
            self.assertFalse(bad_out.exists())

            # Verify ret domain alias, multi-BU (fin + risk), bootstrap merge, and --update-settings idempotency.
            self.assertIn("BOOTSTRAP_FROM_GCS ?=", makefile_txt)
            self.assertIn("BOOTSTRAP_OUTPUTS ?=", makefile_txt)
            for doc_rel in (
                "README.md",
                "docs/02-enterprise-operationalization-guide.md",
                ".agents/skills/setup-data-medallion/SKILL.md",
            ):
                doc_txt = (REPO_ROOT / doc_rel).read_text(encoding="utf-8")
                self.assertIn("--bootstrap-from-gcs", doc_txt, f"{doc_rel} missing --bootstrap-from-gcs")
                self.assertIn("00-bootstrap-outputs.json", doc_txt, f"{doc_rel} missing 00-bootstrap-outputs.json")
                self.assertIn("foundation/00-bootstrap/README.md", doc_txt, f"{doc_rel} missing 00-bootstrap README link")
                self.assertIn("DATAFORM_RELEASE_CONFIG", doc_txt, f"{doc_rel} missing DATAFORM_RELEASE_CONFIG")

            multi_outputs = {
                "core_storage_project_id": "acmecorp-prod-core",
                "primary_gold_project_id": "acmecorp-prod-gold",
                "domain_storage_project_ids": {"ret": "acmecorp-prod-ret"},
                "domain_gold_dataset_ids": {"ret": "gold_ret"},
                "bu_curated_project_ids": {"risk": "acmecorp-prod-bi-risk"},
                "bu_curated_datasets": {
                    "fin": {"project_id": "acmecorp-prod-bi-fin", "dataset_id": "curated_fin"},
                    "bu_risk": "curated_risk",
                },
                "etl_compute_project_id": "acmecorp-prod-etl",
                "dataform_repository_name": "medallion",
            }
            multi_path = tmp / "multi.json"
            multi_path.write_text(json.dumps(multi_outputs), encoding="utf-8")

            boot_outputs = {
                "core_storage_project_id": {"value": "should-not-override-core"},
                "wif_provider_name": {"value": wif_provider},
                "ci_service_account_emails": {"value": {"dataform_ci": sa_email}},
            }
            boot_path = tmp / "00-bootstrap-outputs.json"
            boot_path.write_text(json.dumps(boot_outputs), encoding="utf-8")

            # Missing bootstrap file fails clearly without writing output.
            missing_boot_out = tmp / "missing_boot.compilation.json"
            missing_boot_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(multi_path),
                    "--bootstrap-outputs-file",
                    str(tmp / "does-not-exist.json"),
                    "--out",
                    str(missing_boot_out),
                ],
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(missing_boot_proc.returncode, 0)
            self.assertIn("Bootstrap outputs file not found", missing_boot_proc.stderr)
            self.assertFalse(missing_boot_out.exists())

            # Mutually exclusive bootstrap flags fail clearly.
            mutex_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(multi_path),
                    "--bootstrap-outputs-file",
                    str(boot_path),
                    "--bootstrap-from-gcs",
                    "gs://acmecorp-iac-outputs/shared/00-bootstrap-outputs.json",
                ],
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(mutex_proc.returncode, 0)

            # Prepare an isolated workspace copy of workflow_settings.yaml with comments.
            ws_dir = tmp / "ws"
            ws_dir.mkdir()
            ws_file = ws_dir / "workflow_settings.yaml"
            orig_ws = (REPO_ROOT / "workflow_settings.yaml").read_text(encoding="utf-8")
            ws_with_comment = orig_ws + "  # preserve this trailing comment\n"
            ws_file.write_text(ws_with_comment, encoding="utf-8")

            multi_out = ws_dir / "prod.compilation.json"
            no_update_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(multi_path),
                    "--bootstrap-outputs-file",
                    str(boot_path),
                    "--out",
                    str(multi_out),
                    "--print-gh-vars",
                ],
                cwd=ws_dir,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(no_update_proc.returncode, 0, no_update_proc.stderr)
            multi_compiled = json.loads(multi_out.read_text(encoding="utf-8"))["vars"]
            self.assertEqual(multi_compiled["gold_retail_project"], "acmecorp-prod-ret")
            self.assertEqual(multi_compiled["gold_retail_dataset"], "gold_ret")
            self.assertEqual(multi_compiled["bu_fin_curated_project"], "acmecorp-prod-bi-fin")
            self.assertEqual(multi_compiled["bu_fin_curated_dataset"], "curated_fin")
            self.assertEqual(multi_compiled["bu_risk_curated_project"], "acmecorp-prod-bi-risk")
            self.assertEqual(multi_compiled["bu_risk_curated_dataset"], "curated_risk")
            # Bootstrap must NOT override foundation's core_storage_project_id.
            self.assertEqual(multi_compiled["bronze_project"], "acmecorp-prod-core")
            self.assertIn(f"--body {wif_provider}", no_update_proc.stdout)
            self.assertIn(f"--body {sa_email}", no_update_proc.stdout)
            # Without --update-settings, print missing lines and keep workflow_settings.yaml untouched.
            self.assertIn('  bu_risk_curated_project: ""', no_update_proc.stderr)
            self.assertIn('  bu_risk_curated_dataset: ""', no_update_proc.stderr)
            self.assertEqual(ws_file.read_text(encoding="utf-8"), ws_with_comment)

            # With --update-settings, append missing BU vars while preserving existing lines and comments.
            update_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(multi_path),
                    "--bootstrap-outputs-file",
                    str(boot_path),
                    "--out",
                    str(multi_out),
                    "--update-settings",
                ],
                cwd=ws_dir,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(update_proc.returncode, 0, update_proc.stderr)
            updated_ws = ws_file.read_text(encoding="utf-8")
            self.assertIn('  bu_risk_curated_project: ""\n', updated_ws)
            self.assertIn('  bu_risk_curated_dataset: ""\n', updated_ws)
            self.assertIn("# preserve this trailing comment", updated_ws)

            # Second run with --update-settings must be idempotent.
            update_again = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(multi_path),
                    "--out",
                    str(multi_out),
                    "--update-settings",
                ],
                cwd=ws_dir,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(update_again.returncode, 0, update_again.stderr)
            self.assertEqual(ws_file.read_text(encoding="utf-8"), updated_ws)

            # Verify foundation values win over bootstrap values when both are present, plus --bootstrap-from-gcs.
            override_foundation = dict(multi_outputs)
            override_foundation["wif_provider_name"] = "projects/999999999/locations/global/workloadIdentityPools/fnd/providers/oidc"
            override_foundation["dataform_ci_sa_email"] = "fnd-ci@acmecorp-prod-etl.iam.gserviceaccount.com"
            override_path = tmp / "override.json"
            override_path.write_text(json.dumps(override_foundation), encoding="utf-8")

            fake_boot_gcloud = fake_bin / "gcloud"
            fake_boot_gcloud.write_text(
                f"#!/usr/bin/env bash\ncat {shlex.quote(str(boot_path))}\n",
                encoding="utf-8",
            )
            fake_boot_gcloud.chmod(0o755)
            override_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(override_path),
                    "--bootstrap-from-gcs",
                    "gs://acmecorp-iac-outputs/shared/00-bootstrap-outputs.json",
                    "--no-write",
                    "--print-gh-vars",
                ],
                cwd=REPO_ROOT,
                env=env_with_fake,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(override_proc.returncode, 0, override_proc.stderr)
            self.assertIn("projects/999999999/locations/global/workloadIdentityPools/fnd/providers/oidc", override_proc.stdout)
            self.assertIn("fnd-ci@acmecorp-prod-etl.iam.gserviceaccount.com", override_proc.stdout)

            # Verify --github-output emits all 7 keys to $GITHUB_OUTPUT without writing compilation JSON or settings.
            gh_out_file = tmp / "github_output.txt"
            gh_out_file.write_text("", encoding="utf-8")
            before_ws = ws_file.read_text(encoding="utf-8")
            no_write_comp = ws_dir / "envs" / "prod.compilation.json"
            if no_write_comp.exists():
                no_write_comp.unlink()
            gh_env = dict(os.environ, GITHUB_OUTPUT=str(gh_out_file))
            gh_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(outputs_path),
                    "--github-output",
                ],
                cwd=ws_dir,
                env=gh_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(gh_proc.returncode, 0, gh_proc.stderr)
            self.assertFalse(no_write_comp.exists(), "--github-output must imply --no-write")
            self.assertEqual(ws_file.read_text(encoding="utf-8"), before_ws)
            gh_kv = dict(
                line.split("=", 1)
                for line in gh_out_file.read_text(encoding="utf-8").splitlines()
                if "=" in line
            )
            self.assertEqual(
                set(gh_kv.keys()),
                {
                    "dataform_repo_path",
                    "dataform_release_config",
                    "bronze_project",
                    "silver_project",
                    "gold_project",
                    "pii_masked_policy_tag",
                    "pii_restricted_policy_tag",
                },
            )
            self.assertEqual(gh_kv["dataform_repo_path"], expected_gh_vars["DATAFORM_REPO_PATH"])
            self.assertEqual(gh_kv["dataform_release_config"], "prod-release")
            self.assertEqual(gh_kv["bronze_project"], "acmecorp-prod-core")
            self.assertEqual(gh_kv["silver_project"], "acmecorp-prod-core")
            self.assertEqual(gh_kv["gold_project"], "acmecorp-prod-gold")
            self.assertEqual(gh_kv["pii_masked_policy_tag"], masked_tag)
            self.assertEqual(gh_kv["pii_restricted_policy_tag"], restricted_tag)

            # Without GITHUB_OUTPUT set, --github-output fails cleanly.
            missing_gh_env = {k: v for k, v in os.environ.items() if k != "GITHUB_OUTPUT"}
            gh_missing_proc = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--env",
                    "prod",
                    "--outputs-file",
                    str(outputs_path),
                    "--github-output",
                ],
                cwd=ws_dir,
                env=missing_gh_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(gh_missing_proc.returncode, 0)

            # Verify scripts/ci/promotion-guard.sh pass and fail branches with fake gh.
            guard_script = REPO_ROOT / "scripts" / "ci" / "promotion-guard.sh"
            self.assertTrue(os.access(guard_script, os.X_OK))
            dep_file = tmp / "deps.json"
            status_file = tmp / "statuses.json"
            fake_gh = fake_bin / "gh"
            fake_gh.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "from pathlib import Path\n"
                "endpoint = sys.argv[2] if len(sys.argv) > 2 else ''\n"
                "if '/deployments?' in endpoint:\n"
                "    sys.stdout.write(Path(os.environ['FAKE_DEP_FILE']).read_text(encoding='utf-8'))\n"
                "elif '/statuses' in endpoint:\n"
                "    sys.stdout.write(Path(os.environ['FAKE_STATUS_FILE']).read_text(encoding='utf-8'))\n"
                "else:\n"
                "    sys.exit(2)\n",
                encoding="utf-8",
            )
            fake_gh.chmod(0o755)
            guard_env = dict(
                env_with_fake,
                GITHUB_REPOSITORY="example-org/gcp-data-medallion",
                FAKE_DEP_FILE=str(dep_file),
                FAKE_STATUS_FILE=str(status_file),
            )
            sha_ok = "c" * 40
            dep_file.write_text(json.dumps([{"id": 303}]), encoding="utf-8")
            status_file.write_text(json.dumps([{"state": "success"}]), encoding="utf-8")
            g_ok = subprocess.run([str(guard_script), "uat", sha_ok], env=guard_env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertEqual(g_ok.returncode, 0, g_ok.stderr)

            status_file.write_text(json.dumps([{"state": "failure"}]), encoding="utf-8")
            g_bad = subprocess.run([str(guard_script), "uat", sha_ok], env=guard_env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertNotEqual(g_bad.returncode, 0)
            self.assertIn(f"Commit {sha_ok} has no successful uat deployment", g_bad.stderr)

            # Verify medallion docs and skill reflect the 3-variable C6 contract.
            for doc_rel in ("README.md", "docs/02-enterprise-operationalization-guide.md", ".agents/skills/setup-data-medallion/SKILL.md"):
                txt = (REPO_ROOT / doc_rel).read_text(encoding="utf-8")
                self.assertIn("IAC_OUTPUTS_BUCKET", txt, f"{doc_rel} missing IAC_OUTPUTS_BUCKET")
                self.assertIn("--github-output", txt, f"{doc_rel} missing --github-output")


if __name__ == "__main__":
    unittest.main()
