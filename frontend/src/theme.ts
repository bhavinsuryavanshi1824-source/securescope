// Shared presentation helpers: severity and status tones, and date formatting.
// The colours are CSS variables defined in index.css, so the same tone is used
// by badges, charts and inline SVG.

export type Tone = "high" | "medium" | "low" | "info";
export type StatusTone = "queued" | "running" | "completed" | "failed" | "neutral";

export const toneColor: Record<Tone, string> = {
  high: "var(--risk-high)",
  medium: "var(--risk-medium)",
  low: "var(--risk-low)",
  info: "var(--risk-info)",
};

export const toneLabel: Record<Tone, string> = {
  high: "High / Critical",
  medium: "Medium",
  low: "Low",
  info: "Informational",
};

// The engine reports HIGH and CRITICAL for the top band.
export function riskTone(level?: string): Tone {
  switch ((level || "INFO").toUpperCase()) {
    case "CRITICAL":
    case "HIGH":
      return "high";
    case "MEDIUM":
      return "medium";
    case "LOW":
      return "low";
    default:
      return "info";
  }
}

export function priorityTone(priority?: string): Tone {
  switch ((priority || "").toUpperCase()) {
    case "P1":
      return "high";
    case "P2":
      return "medium";
    case "P3":
      return "info";
    default:
      return "low";
  }
}

export function statusTone(status?: string): StatusTone {
  switch ((status || "").toLowerCase()) {
    case "queued":
      return "queued";
    case "running":
      return "running";
    case "completed":
      return "completed";
    case "failed":
      return "failed";
    default:
      return "neutral";
  }
}

export const statusColor: Record<StatusTone, string> = {
  queued: "var(--status-queued)",
  running: "var(--status-running)",
  completed: "var(--status-completed)",
  failed: "var(--status-failed)",
  neutral: "var(--text-muted)",
};

export function riskColor(level?: string) {
  return toneColor[riskTone(level)];
}

export function priorityColor(priority?: string) {
  return toneColor[priorityTone(priority)];
}

export function statusColorOf(status?: string) {
  return statusColor[statusTone(status)];
}

export function displayDate(value?: string) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

const relative = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });

// "3 minutes ago", "yesterday", ... Falls back to the full date after a week.
export function relativeTime(value?: string) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  const time = date.getTime();
  if (Number.isNaN(time)) return value;
  const seconds = Math.round((time - Date.now()) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 45) return "just now";
  if (abs < 3600) return relative.format(Math.round(seconds / 60), "minute");
  if (abs < 86400) return relative.format(Math.round(seconds / 3600), "hour");
  if (abs < 604800) return relative.format(Math.round(seconds / 86400), "day");
  return date.toLocaleDateString();
}

// Identifiers are random UUIDs; the first characters are enough to tell two
// assessments or jobs apart in a list. The full value stays in the title.
export function shortId(id: unknown) {
  const text = String(id ?? "");
  return text.length > 8 ? text.slice(0, 8) : text;
}

export function initials(value?: string) {
  const text = (value || "").trim();
  if (!text) return "SS";
  const parts = text.split(/[\s@._-]+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return text.slice(0, 2).toUpperCase();
}
