# Enterprise Medallion Operationalization Guide

Run your Dataform medallion warehouse from one private repository across `dev`, `uat`, and `prod`.

See [01-architecture-and-sqlx-reference.md](01-architecture-and-sqlx-reference.md) for SQLX contract internals and variable definitions.

## Medallion Pipeline and Promotion Flow

Dataform compiles `01_bronze` declarations, `02_silver` conformed models, and `03_gold` marts before Knowledge Catalog (formerly Dataplex) Auto DQ runs.

```mermaid
flowchart LR
  subgraph Bronze["01_bronze (Declarations Only)"]
    B1["pos_orders_cdc / stream / batch"]
    B2["crm_customers_cdc"]
  end

  subgraph Silver["02_silver (Conformed & Governed)"]
    S1["fct_orders (Incremental + PII Tags)"]
    S2["dim_customers (SCD2 + PII Tags)"]
    A1["assert_fct_orders_quality"]
  end

  subgraph Gold["03_gold (Domain Marts) & 04_consumption"]
    G1["finance/mart_daily_revenue"]
    G2["retail/mart_store_performance"]
    G3["mlops/mart_xai_shap_drift"]
    C1["04_consumption/shared + fin views"]
    DQ["Knowledge Catalog Auto DQ"]
  end

  subgraph Promote["GitOps Release Configs"]
    D["main -> dev-main & uat-main"]
    P["v* tag -> prod-main (Approval)"]
  end

  B1 --> S1 --> A1
  B2 --> S2
  S1 --> G1 --> C1 --> DQ --> D --> P
  S1 --> G2 --> DQ
```

---

## Step 1 — Day 0: Private Repo, Domain CODEOWNERS & GitHub Environments

Never store customer project IDs or Policy Tag paths inside a public fork.

Create a private repository from this template first:

```bash
gh repo create <org>/gcp-data-medallion --private --template choo737/gcp-data-medallion --clone
cd gcp-data-medallion
gh repo view --json isPrivate --jq '.isPrivate'
```

Confirm the final command prints `true`.

Apply these repository controls before merging SQLX models:

1. Update `CODEOWNERS` with your real GitHub team slugs for Silver, Gold Finance, Gold Retail, and quality rules.
2. Protect `main` and require pull requests plus `Medallion Integrity CI` and `Dataform Compilation Dry Run` checks.
3. Create GitHub Environments named `dev`, `uat`, and `prod`.
4. Require human reviewers on the `prod` environment before `prod-main` updates run.
5. Only three variables are needed now: `GCP_WIF_PROVIDER`, `GCP_WIF_SERVICE_ACCOUNT`, and `IAC_OUTPUTS_BUCKET`.
   Workflows resolve remaining values at runtime via `scripts/sync-medallion-env.py --github-output` (explicit variables still win):

| GitHub Variable | Scope | Purpose |
| :--- | :--- | :--- |
| `GCP_WIF_PROVIDER` | Repo | Required Workload Identity Provider resource path |
| `GCP_WIF_SERVICE_ACCOUNT` | Repo | Required service account compiling Dataform releases |
| `IAC_OUTPUTS_BUCKET` | Repo | Required bucket for runtime `foundation-outputs.json` lookup |
| `ENABLE_PR_WIF` | Repo (optional) | Set `true` only with read-only PR identity and `refs/pull/*` |
| `DATAFORM_REPO_PATH` | Optional override | Overrides runtime-resolved Dataform repository resource name |
| `DATAFORM_RELEASE_CONFIG` | Environment only (never repo) | Optional release config override (`dev-main`, `uat-main`, `prod-main`) |
| `BRONZE_PROJECT` | Optional override | Overrides runtime-resolved `vars.bronze_project` |
| `SILVER_PROJECT` | Optional override | Overrides runtime-resolved `defaultDatabase` and `vars.silver_project` |
| `GOLD_PROJECT` | Optional override | Overrides runtime-resolved `vars.gold_project` |
| `PII_MASKED_POLICY_TAG` | Optional override | Overrides runtime-resolved masked Policy Tag path |
| `PII_RESTRICTED_POLICY_TAG` | Optional override | Overrides runtime-resolved restricted Policy Tag path |

Generate local `envs/<env>.compilation.json` (and optional override commands) automatically with `scripts/sync-medallion-env.py` or `make sync-env`.

---

## Step 2 — Day 1: Connect Bronze Sources (Greenfield Suite or Standalone Brownfield)

Complete [QUESTIONNAIRE.md](../QUESTIONNAIRE.md) before modifying `workflow_settings.yaml` or environment compilation files.

### Option A: Greenfield Suite (gcp-launchpad / gcp-foundation / gcp-data-ingestion)

1. Place gitignored `platform-context.json` from [gcp-launchpad](https://github.com/choo737/gcp-launchpad) in the repository root if available.
2. Export `shared/00-bootstrap-outputs.json` per `gcp-foundation` `foundation/00-bootstrap/README.md`, then run `scripts/sync-medallion-env.py`:

```bash
python3 scripts/sync-medallion-env.py --env <env> --from-gcs gs://<iac-outputs-bucket>/<env>/foundation-outputs.json --bootstrap-from-gcs gs://<iac-outputs-bucket>/shared/00-bootstrap-outputs.json --print-gh-vars
```

Add `--update-settings` when onboarding extra Business Units to append `bu_<key>_curated_*` vars in `workflow_settings.yaml`.
Set `DATAFORM_RELEASE_CONFIG` per GitHub Environment only, never at repository scope.

3. Or copy the three environment templates manually into gitignored overrides:

```bash
cp envs/dev.compilation.json.example envs/dev.compilation.json
cp envs/uat.compilation.json.example envs/uat.compilation.json
cp envs/prod.compilation.json.example envs/prod.compilation.json
```

4. Fill `bronze_project`, `silver_project`, `gold_project`, BU curated targets, and Policy Tag paths in `envs/{dev,uat,prod}.compilation.json`.
5. Set `"allow_untagged_pii": "false"` in `envs/uat.compilation.json` and `envs/prod.compilation.json`.

### Option B: Standalone Brownfield BigQuery

Point `bronze_project` and `bronze_dataset` at existing Fivetran, Airbyte, Debezium, Datastream, or custom ELT BigQuery tables.

1. Update source table `name` and `columns` in `definitions/01_bronze/*.sqlx` to match your Bronze schemas.
2. Keep `type: "declaration"` in every `definitions/01_bronze/` file and never run DDL in Bronze.
3. Set `filter_cdc_deletes` to `"false"` in `workflow_settings.yaml` only if legacy Bronze tables lack `_metadata_deleted`.

---

## Step 3 — Day 1: Dry-Run Validation & Tag-Gated Production Release (dev -> uat -> prod)

Pull requests trigger `.github/workflows/ci.yml` and offline checks in `.github/workflows/dataform-dryrun.yml`.
The authenticated Dataform compile dry run runs after merge to `main` by default.

Pull request refs are blocked in WIF by default.
A pull request token would carry the deploy identity.
Opt in only with a read-only identity, `refs/pull/*` in `allowed_refs`, and `ENABLE_PR_WIF=true`.

1. On PRs without opt-in, `dataform-dryrun.yml` runs `make test` and skips authenticated compilation with a warning.
2. After merge to `main` (or opt-in PRs), it checks `dev` variables and compiles via Dataform GA `v1`.
3. Missing all three `dev` variables skips compilation cleanly; partial configuration fails with an error.
4. When `PII_MASKED_POLICY_TAG` and `PII_RESTRICTED_POLICY_TAG` exist, the dry run forces `allow_untagged_pii: "false"`.
5. Merging to `main` triggers `.github/workflows/dataform-promote.yml` to compile and patch `dev-main` first.
6. Once `dev-main` succeeds, the workflow compiles and patches `uat-main` with `allow_untagged_pii: "false"`.
7. Cut an immutable annotated Git tag to promote production:

```bash
git checkout main && git pull
git tag -a v1.0.0 -m "Release v1.0.0"
git push origin v1.0.0
```

8. Pushing `v1.0.0` runs `scripts/ci/promotion-guard.sh uat`, waits for `prod` approval, and patches `prod-main`.

---

## Step 4 — Day 2: Onboarding New Tables, Domains & Quality Rules

Follow `.agents/skills/add-medallion-model/SKILL.md` and verify this four-part checklist on every new source PR:

1. **Bronze declaration**: Add `definitions/01_bronze/<source>.sqlx` using `type: "declaration"` and explicit column docs.
2. **Silver conformed model**: Add `definitions/02_silver/<entity>.sqlx` aligned with `cdc_helpers.lookbackDays()` in `updatePartitionFilter` and `WHERE`.
   - Attach `policy_tags.piiRestrictedPolicyTag()` or `policy_tags.piiMaskedPolicyTag()` on PII columns.
   - Use `scd_type2.scd2PreviousHashSql(...)` for SCD Type 2 dimensions to strip unchanged CDC heartbeats.
   - Add standalone `definitions/02_silver/assert_<entity>_quality.sqlx` pruned by `cdc_helpers.lookbackDays()` when `requirePartitionFilter: true`.
3. **Gold domain mart**: Add `definitions/03_gold/<domain>/mart_<name>.sqlx`. Fallback `gold_<domain>_project` and `gold_<domain>_dataset` to `gold_project` and `gold_dataset`.
4. **BU consumption view**: Add `definitions/04_consumption/<bu>/v_<name>.sqlx` gated by `bu_helpers.resolveBuTarget`.
   - New views flow automatically to consumer projects via **BigQuery sharing** (formerly Analytics Hub) or Authorized Datasets.
   - Zero Day-2 Terraform PRs are needed once the curated dataset is linked or authorized.
   - Note that **BigQuery sharing** listings with `restrictedExport` enabled skip BI Engine cache and use standard slots.
5. **Knowledge Catalog Auto data quality**: Add `quality/<entity>_quality.yaml` and register it in `gcp-foundation` `additional_quality_scans` if Terraform manages scans.

Run `make test` locally before opening the pull request.

---

## Step 5 — Day 2: Safe Historical Backfills, Schema Evolution & Assertion Failures

Protect `prod` SLAs and partition filters during historical reloads and schema updates.

### Safe Historical Backfills

- Never run an unguarded `--full-refresh` against large `requirePartitionFilter: true` tables in `prod`.
- Instead, temporarily widen `cdc_lookback_days` in a manual compilation override or run targeted date-windowed backfills.
- Keep `updatePartitionFilter` and the incremental `WHERE` clause equal so late CDC events overwrite cleanly without duplicating keys.

### Schema Evolution

- Add new nullable source columns in `definitions/01_bronze/<source>.sqlx`. Then project them explicitly in `02_silver` and `03_gold`.
- Never write `SELECT *` in `.sqlx` models so upstream schema drift cannot break downstream Gold contracts silently.

### Triaging Assertion and Knowledge Catalog Failures

- When Dataform `assert_<entity>_quality.sqlx`, `assert_xai_shap_additivity.sqlx`, or Knowledge Catalog Auto DQ fails, halt Gold runs before BI exposure.
- Filter the failing partition slice by `order_date`, fix the ingestion or SQLX bug, and rerun.

---

## Step 6 — Day 2: Scaling to a Multi-Repo Data Mesh

Keep one `gcp-data-medallion` repository with path-scoped `CODEOWNERS` while DAG compile times and PR queues stay fast.

Split a domain into an independent repository only when review load or release cadence requires full isolation:

1. Follow [.agents/skills/split-domain-mesh/SKILL.md](../.agents/skills/split-domain-mesh/SKILL.md) to bootstrap `medallion-<domain>`.
2. Provision a dedicated `google_dataform_repository` for that domain repository inside `gcp-foundation`.
3. Replace upstream Silver `${ref(...)}` dependencies with `definitions/01_upstream/<silver_table>.sqlx` `declaration` blocks.
4. Remove the migrated `definitions/03_gold/<domain>/` folder from `gcp-data-medallion` after `prod` cutover passes.
