import { API } from "./config";

export type Finding = {
  port?: number | string;
  service?: string;
  risk_level?: string;
  risk_score?: number;
  encrypted?: boolean;
  explanation?: string;
  remediation?: string;
  priority?: string;
  reasons?: string[];
  [key: string]: unknown;
};

export type ScanSummary = {
  total_findings?: number;
  high?: number;
  medium?: number;
  low?: number;
  info?: number;
};

export type Scan = {
  id: number | string;
  target: string;
  findings: Finding[];
  created_at?: string;
  project_id?: string | null;
  summary?: ScanSummary;
};

export type Project = {
  id: number | string;
  name: string;
  owner_id?: string;
  created_at?: string;
};

export type Job = {
  id: number | string;
  status: string;
  scan_type?: string;
  target?: string | null;
  scan_id?: number | string | null;
  project_id?: string | null;
  error?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  created_at?: string;
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// The backend answers 401 when the access token is missing, expired or not
// valid. AuthContext listens for this event and signs the user out.
export const UNAUTHORIZED_EVENT = "securescope:unauthorized";

function reportUnauthorized(status: number) {
  if (status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
  }
}

// AuthContext supplies a way to replace a token the backend refused.
type TokenReplacement = (refusedToken: string) => Promise<string | null>;

let tokenReplacement: TokenReplacement | null = null;

export function setTokenReplacement(provider: TokenReplacement | null) {
  tokenReplacement = provider;
}

function buildHeaders(token: string | null, init: RequestInit): Record<string, string> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  return headers;
}

// Sends the request with the given token. When the backend refuses that token
// (401), the request is sent once more with a replacement token, so a token
// that expired between two refreshes does not end the session. A request the
// backend refuses a second time is reported to AuthContext.
async function sendWithToken(
  token: string | null,
  url: string,
  init: RequestInit,
): Promise<Response> {
  const response = await fetch(url, { ...init, headers: buildHeaders(token, init) });
  if (response.status !== 401 || !token || !tokenReplacement) return response;

  let replacement: string | null;
  try {
    replacement = await tokenReplacement(token);
  } catch {
    replacement = null;
  }
  if (!replacement || replacement === token) return response;
  return fetch(url, { ...init, headers: buildHeaders(replacement, init) });
}

export function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function detailOf(payload: unknown, status: number): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail) return detail;
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) =>
          item && typeof item === "object" && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : "",
        )
        .filter(Boolean);
      if (messages.length) return messages.join("; ");
    }
  }
  return `Request failed (${status}).`;
}

// Calls the backend with the signed-in user's token and turns API errors into
// exceptions that carry the backend's own message.
export async function apiRequest<T>(
  token: string | null,
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await sendWithToken(token, `${API}${path}`, init);

  if (!response.ok) {
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    reportUnauthorized(response.status);
    throw new ApiError(detailOf(payload, response.status), response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

// Downloads a report with the user's token and saves it under the filename
// the backend chose.
export async function downloadScanReport(
  token: string | null,
  scanId: number | string,
  type: "csv" | "pdf",
): Promise<void> {
  const response = await sendWithToken(
    token,
    `${API}/scans/${encodeURIComponent(String(scanId))}/report.${type}`,
    {},
  );

  if (!response.ok) {
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    reportUnauthorized(response.status);
    throw new ApiError(detailOf(payload, response.status), response.status);
  }

  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="?([^";]+)"?/.exec(disposition);
  const filename = match?.[1] ?? `securescope-report-${scanId}.${type}`;

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
