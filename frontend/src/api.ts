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

// Why a request failed, so a page can tell a sign-in problem from an
// unreachable backend without reading the backend's own wording.
export type ApiFailure =
  | "network" // the request never reached the backend
  | "timeout" // the backend did not answer in time
  | "unauthorized" // 401
  | "forbidden" // 403
  | "notFound" // 404
  | "rateLimited" // 429
  | "server" // 5xx
  | "request" // any other 4xx
  | "response"; // answered, but not with the expected data

// What the user is told for each kind of failure. A server error, a sign-in
// error and a transport error never show the backend's own wording, which can
// carry configuration or database detail.
const FAILURE_TEXT: Record<ApiFailure, string> = {
  network: "Could not reach the backend. Check your connection and try again.",
  timeout:
    "The backend did not answer in time. It may be starting up, so try again in a moment.",
  unauthorized: "Your session has ended. Please sign in again.",
  forbidden: "You do not have access to this item.",
  notFound: "That item could not be found.",
  rateLimited: "Too many requests. Please wait a moment and try again.",
  server:
    "The backend could not complete the request. It may be starting up or temporarily overloaded, so try again in a moment.",
  request: "The request could not be completed.",
  response: "The backend returned an unexpected response. Please try again.",
};

function failureOfStatus(status: number): ApiFailure {
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 404) return "notFound";
  if (status === 429) return "rateLimited";
  if (status >= 500) return "server";
  return "request";
}

export class ApiError extends Error {
  status: number;
  failure: ApiFailure;
  // The backend's own wording and code, when it sent any. They are kept for
  // the few callers that know a route's answers are written for the user and
  // carry a code to prove it; the message shown by default never uses them.
  detail: string | null;
  code: string | null;

  constructor(
    message: string,
    status: number,
    failure: ApiFailure = failureOfStatus(status),
    detail: string | null = null,
    code: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.failure = failure;
    this.detail = detail;
    this.code = code;
  }
}

// True when the backend itself could not answer: the request never arrived,
// took too long, or came back as a server error or an unexpected body. A
// sign-in, permission, missing-item or rate-limit answer is not this.
export function isBackendUnavailable(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.failure === "network" ||
      error.failure === "timeout" ||
      error.failure === "server" ||
      error.failure === "response")
  );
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

// How long an ordinary request may take before it is given up on. Long enough
// for a backend that is still starting, short enough that a page does not wait
// for ever. Reads, and edits that can simply be repeated, use this.
export const REQUEST_TIMEOUT_MS = 60_000;

export type ApiRequestOptions = {
  /**
   * Milliseconds before the request is abandoned, or 0 to wait for the
   * backend. Ignored when the caller passes its own signal.
   */
  timeoutMs?: number;
};

// A request that starts a scan is never abandoned by the browser. The backend
// creates the job before it answers, so a request that was given up on may
// still have started a scan and the user could not tell. Whatever sits in
// front of the backend (Vercel's proxy, the browser) still ends a request that
// never answers.
export const WAIT_FOR_BACKEND: ApiRequestOptions = { timeoutMs: 0 };

// One request. fetch only rejects when no response arrived: the network
// failed, the timeout fired, or the caller aborted the request. Each of those
// becomes an ApiError, so a page never has to show the browser's own wording.
async function fetchOnce(
  token: string | null,
  url: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<Response> {
  try {
    return await fetch(url, {
      ...init,
      headers: buildHeaders(token, init),
      signal: init.signal ?? (timeoutMs > 0 ? AbortSignal.timeout(timeoutMs) : undefined),
    });
  } catch (error) {
    const timedOut = error instanceof DOMException && error.name === "TimeoutError";
    throw new ApiError(
      timedOut ? FAILURE_TEXT.timeout : FAILURE_TEXT.network,
      0,
      timedOut ? "timeout" : "network",
    );
  }
}

// Sends the request with the given token. When the backend refuses that token
// (401), the request is sent once more with a replacement token, so a token
// that expired between two refreshes does not end the session. A request the
// backend refuses a second time is reported to AuthContext.
async function sendWithToken(
  token: string | null,
  url: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<Response> {
  const response = await fetchOnce(token, url, init, timeoutMs);
  if (response.status !== 401 || !token || !tokenReplacement) return response;

  let replacement: string | null;
  try {
    replacement = await tokenReplacement(token);
  } catch {
    replacement = null;
  }
  if (!replacement || replacement === token) return response;
  return fetchOnce(replacement, url, init, timeoutMs);
}

export function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

// Marks a body that could not be read as JSON. A proxy or a server that is
// still starting can answer with an HTML page, which must be reported as a
// failure rather than thrown as a syntax error.
const NOT_JSON = Symbol("not-json");

async function jsonBody(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return NOT_JSON;
  }
}

function detailOf(payload: unknown): string | null {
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
  return null;
}

// A machine-readable code some routes add beside their wording, for example
// "leon_provider_timeout". It says who wrote the wording.
function codeOf(payload: unknown): string | null {
  if (payload && typeof payload === "object" && "code" in payload) {
    const code = (payload as { code: unknown }).code;
    if (typeof code === "string" && code) return code;
  }
  return null;
}

// The backend's own wording is only used where it is written for the user: a
// validation message, a "not found" and a rate-limit reply that says how long
// to wait. Everything else gets a fixed message.
function httpErrorMessage(payload: unknown, status: number, failure: ApiFailure): string {
  if (failure === "request" || failure === "notFound" || failure === "rateLimited") {
    const detail = detailOf(payload);
    if (detail) return detail;
    if (failure === "request") return `${FAILURE_TEXT.request} (HTTP ${status})`;
  }
  return FAILURE_TEXT[failure];
}

// The error for a response the backend (or something in front of it) refused.
async function httpError(response: Response): Promise<ApiError> {
  const payload = await jsonBody(response);
  reportUnauthorized(response.status);
  const failure = failureOfStatus(response.status);
  const body = payload === NOT_JSON ? null : payload;
  const message = httpErrorMessage(body, response.status, failure);
  return new ApiError(message, response.status, failure, detailOf(body), codeOf(body));
}

// Calls the backend with the signed-in user's token and turns API errors into
// exceptions that carry a message written for the user.
export async function apiRequest<T>(
  token: string | null,
  path: string,
  init: RequestInit = {},
  options: ApiRequestOptions = {},
): Promise<T> {
  const timeoutMs = options.timeoutMs ?? REQUEST_TIMEOUT_MS;
  const response = await sendWithToken(token, `${API}${path}`, init, timeoutMs);

  if (!response.ok) throw await httpError(response);
  if (response.status === 204) return undefined as T;

  const payload = await jsonBody(response);
  // A success that is not JSON means something other than the backend
  // answered, for example a loading page from a server that is still starting.
  if (payload === NOT_JSON) throw new ApiError(FAILURE_TEXT.response, response.status, "response");
  return payload as T;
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
    REQUEST_TIMEOUT_MS,
  );

  if (!response.ok) throw await httpError(response);

  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="?([^";]+)"?/.exec(disposition);
  const filename = match?.[1] ?? `securescope-report-${scanId}.${type}`;

  let blob: Blob;
  try {
    blob = await response.blob();
  } catch {
    throw new ApiError(FAILURE_TEXT.network, response.status, "network");
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
