// Gate optional BU consumption views when project or dataset vars are unset or placeholders.

const EXACT_PLACEHOLDERS = new Set([
  "",
  "placeholder",
  "tbd",
  "todo",
  "none",
  "null",
  "unset",
]);

const VALID_PROJECT_ID_REGEX = /^[A-Za-z0-9][A-Za-z0-9-]*$/;
const VALID_DATASET_ID_REGEX = /^[A-Za-z_][A-Za-z0-9_]*$/;

function getVars() {
  if (
    typeof dataform !== "undefined" &&
    dataform.projectConfig &&
    dataform.projectConfig.vars
  ) {
    return dataform.projectConfig.vars;
  }
  return {};
}

function resolveVars(varsOverride) {
  if (varsOverride === undefined) {
    return getVars();
  }
  if (
    varsOverride === null ||
    typeof varsOverride !== "object" ||
    Array.isArray(varsOverride)
  ) {
    throw new Error("vars must be a plain object.");
  }
  return varsOverride;
}

function isPlaceholder(value) {
  if (typeof value !== "string") {
    return true;
  }
  const normalized = value.trim().toLowerCase();
  if (!normalized || EXACT_PLACEHOLDERS.has(normalized)) {
    return true;
  }
  return (
    normalized.startsWith("your-") ||
    normalized.startsWith("your_") ||
    normalized.startsWith("example-") ||
    normalized.startsWith("example_") ||
    normalized.startsWith("<")
  );
}

function isConfigured(project, dataset) {
  return !isPlaceholder(project) && !isPlaceholder(dataset);
}

function resolveBuTarget(projectKey, datasetKey, varsOverride) {
  if (typeof projectKey !== "string" || !projectKey.trim()) {
    throw new Error("projectKey must be a non-empty string.");
  }
  if (typeof datasetKey !== "string" || !datasetKey.trim()) {
    throw new Error("datasetKey must be a non-empty string.");
  }
  const vars = resolveVars(varsOverride);
  const rawProject = typeof vars[projectKey] === "string" ? vars[projectKey].trim() : "";
  const rawDataset = typeof vars[datasetKey] === "string" ? vars[datasetKey].trim() : "";
  const enabled = isConfigured(rawProject, rawDataset);
  if (!enabled) {
    return {
      database: undefined,
      schema: undefined,
      enabled: false,
    };
  }
  if (!VALID_PROJECT_ID_REGEX.test(rawProject)) {
    throw new Error(`Invalid GCP project ID "${rawProject}" for ${projectKey}.`);
  }
  if (!VALID_DATASET_ID_REGEX.test(rawDataset)) {
    throw new Error(`Invalid BigQuery dataset ID "${rawDataset}" for ${datasetKey}.`);
  }
  return {
    database: rawProject,
    schema: rawDataset,
    enabled: true,
  };
}

module.exports = {
  isConfigured,
  resolveBuTarget,
};
