/**
 * Translation-ready UI strings and locale-aware formatting helpers for Genflow DocAudit.
 */

export const MESSAGES = {
  en: {
    statusLabels: {
      FAIL: "FAIL",
      REVIEW: "REVIEW",
      NOT_ASSESSED: "NOT ASSESSED",
      PASS: "PASS",
    },
    statusDescriptions: {
      FAIL: "Conversion failed or skipped",
      REVIEW: "Flagged for human attention",
      NOT_ASSESSED: "Confidence unavailable",
      PASS: "No configured heuristic triggered",
    },
    notAvailable: "Not available",
    unpaginated: "Unpaginated (declarative)",
    tableScoreUnimplemented: "Not implemented in Docling",
    noConfigSnapshot: "Configuration snapshot not recorded (schema v1.0.0 report).",
    noIssuesDetected: "No issues detected",
    noErrors: "No conversion errors recorded.",
    noWarnings: "No warnings captured.",
    timingsNotCaptured: "Stage timings not captured.",
    emptyNoDocs: "No processed documents exist in this audit report.",
    emptyNoMatch: "No documents match the current search and filter criteria.",
    artifactsUnavailable:
      "Sibling HTML/CSV artifacts not found next to this audit JSON. Run `genflow-docaudit report` to generate them.",
    openHtmlReport: "Open HTML Report",
    downloadCsvQueue: "Download CSV Queue",
    downloadEvalJson: "Download Evaluation JSON",
    evaluationUnavailable:
      "Sibling evaluation.json not found next to this audit JSON. Run `genflow-docaudit audit ... --eval` to generate Document Fidelity diagnostics.",
    evaluationAvailabilityLabels: {
      assessed: "Assessed",
      not_assessed: "Not assessed",
      unavailable: "Unavailable",
    },
    evaluationMethodLabels: {
      reference_measured: "Reference-measured",
      heuristic_diagnostic: "Heuristic diagnostic",
      not_evaluated: "Not evaluated",
    },
    evaluationModeLabels: {
      reference_based: "Reference-based",
      reference_free: "Reference-free",
      mixed: "Mixed",
    },
  },
};

export function getLocale() {
  if (typeof navigator !== "undefined" && navigator.language) {
    return navigator.language;
  }
  return "en";
}

export function formatNumber(value) {
  if (value === null || value === undefined) {
    return MESSAGES.en.notAvailable;
  }
  return new Intl.NumberFormat(getLocale()).format(value);
}

export function formatDateTime(isoString) {
  if (!isoString) {
    return MESSAGES.en.notAvailable;
  }
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return isoString;
  }
  return new Intl.DateTimeFormat(getLocale(), {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
}

export function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) {
    return MESSAGES.en.notAvailable;
  }
  if (seconds < 1.0) {
    return `${Math.round(seconds * 1000)} ms`;
  }
  return `${new Intl.NumberFormat(getLocale(), {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(seconds)} s`;
}

export function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) {
    return MESSAGES.en.notAvailable;
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KiB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`;
}

export function formatScore(value) {
  if (value === null || value === undefined) {
    return MESSAGES.en.notAvailable;
  }
  return new Intl.NumberFormat(getLocale(), {
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  }).format(value);
}
