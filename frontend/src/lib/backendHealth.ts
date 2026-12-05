// Availability of the backend API, checked through its /health endpoint.
//
// This module is plain TypeScript with no React or DOM dependency, so its
// timing and retry behaviour can be tested on its own. The hook in
// ./useBackendHealth and the components in ../components/BackendStatus show
// what it reports.
//
// /health only says that the API process is answering. It does not check
// Supabase, the scanner or the risk engine, so "online" must never be read as
// "every feature works".

export type BackendHealthState = "checking" | "online" | "waking" | "unavailable";

export type BackendHealthSnapshot = {
  state: BackendHealthState;
  /** When the current or last check began, in milliseconds; 0 before the first check. */
  startedAt: number;
  /** When the last request ended, in milliseconds; 0 until one has ended. */
  finishedAt: number;
  /** Requests made since the current check began. */
  attempts: number;
};

/** The backend's health endpoint, relative to the API base URL. */
export const HEALTH_PATH = "/health";

export const HEALTH_TIMING = {
  /** How long one request may take. Covers a backend that is still starting. */
  attemptTimeoutMs: 45_000,
  /** How long a request may stay unanswered before the status says "waking". */
  wakeHintMs: 3_000,
  /** Wait before the second request; then multiplied by retryGrowth, up to retryMaxMs. */
  retryBaseMs: 4_000,
  retryGrowth: 1.5,
  retryMaxMs: 12_000,
  /** How long a check keeps trying before it reports the backend unavailable. */
  totalBudgetMs: 90_000,
  /** Hard limit on the requests one check can make. */
  maxAttempts: 12,
  /** A status younger than this is not checked again by navigation or focus. */
  recheckAfterMs: 60_000,
  /** Shortest timeout given to a request that starts near the end of the budget. */
  minAttemptTimeoutMs: 10_000,
};

/** The part of a fetch Response the health check reads. */
export type HealthResponse = { ok: boolean; json(): Promise<unknown> };
export type HealthFetch = (url: string, init: RequestInit) => Promise<HealthResponse>;

export type BackendHealthOptions = {
  /** Defaults to the browser's fetch. */
  fetch?: HealthFetch;
  /** API base URL; the health path is appended to it. */
  baseUrl?: string;
  now?: () => number;
  setTimer?: (handler: () => void, ms: number) => unknown;
  clearTimer?: (handle: unknown) => void;
  timing?: Partial<typeof HEALTH_TIMING>;
};

export type BackendHealthChecker = {
  getSnapshot: () => BackendHealthSnapshot;
  subscribe: (listener: (snapshot: BackendHealthSnapshot) => void) => () => void;
  /** The first check, made as soon as the app starts. */
  start: () => void;
  /** Checks again only when the last answer is no longer recent. */
  refresh: () => void;
  /** Starts a new check at once, whatever the current status. */
  retry: () => void;
  dispose: () => void;
};

export function initialSnapshot(): BackendHealthSnapshot {
  return { state: "checking", startedAt: 0, finishedAt: 0, attempts: 0 };
}

/** The health endpoint's contract: a JSON object whose status is "healthy". */
export function isHealthyPayload(payload: unknown): boolean {
  return (
    typeof payload === "object" &&
    payload !== null &&
    (payload as { status?: unknown }).status === "healthy"
  );
}

export function createBackendHealthChecker(
  options: BackendHealthOptions = {},
): BackendHealthChecker {
  const request: HealthFetch = options.fetch ?? ((url, init) => fetch(url, init));
  const now = options.now ?? (() => Date.now());
  const setTimer = options.setTimer ?? ((handler, ms) => setTimeout(handler, ms));
  const clearTimer =
    options.clearTimer ?? ((handle) => clearTimeout(handle as ReturnType<typeof setTimeout>));
  const timing = { ...HEALTH_TIMING, ...options.timing };
  const url = `${options.baseUrl ?? ""}${HEALTH_PATH}`;

  const listeners = new Set<(snapshot: BackendHealthSnapshot) => void>();
  let snapshot = initialSnapshot();
  let disposed = false;
  // True while a check is in progress, from its first request until it
  // reports "online" or "unavailable".
  let running = false;
  // Identifies the current check, so an answer to a check that was stopped
  // (the component unmounted, or a new check began) is ignored.
  let cycle = 0;
  let cycleStartedAt = 0;
  let attempts = 0;
  let abort: AbortController | null = null;
  let abortTimer: unknown = null;
  let hintTimer: unknown = null;
  let retryTimer: unknown = null;

  function publish(change: Partial<BackendHealthSnapshot>) {
    snapshot = { ...snapshot, ...change };
    listeners.forEach((listener) => listener(snapshot));
  }

  function clear(handle: unknown) {
    if (handle !== null) clearTimer(handle);
  }

  function stopTimers() {
    clear(abortTimer);
    clear(hintTimer);
    clear(retryTimer);
    abortTimer = hintTimer = retryTimer = null;
  }

  async function attempt(cycleId: number): Promise<void> {
    attempts += 1;
    const controller = new AbortController();
    abort = controller;
    // A request that starts near the end of the budget gets what is left of
    // it, so a check never runs much longer than the budget.
    const remaining = timing.totalBudgetMs - (now() - cycleStartedAt);
    const timeout = Math.max(
      timing.minAttemptTimeoutMs,
      Math.min(timing.attemptTimeoutMs, remaining),
    );
    abortTimer = setTimer(() => controller.abort(), timeout);
    hintTimer = setTimer(() => {
      hintTimer = null;
      if (!disposed && cycleId === cycle) publish({ state: "waking" });
    }, timing.wakeHintMs);

    let healthy: boolean;
    try {
      const response = await request(url, {
        method: "GET",
        cache: "no-store",
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      // A 200 that is not the health JSON (an HTML page from a proxy or from
      // a server that is still starting) is "not answered yet", never healthy.
      healthy = response.ok && isHealthyPayload(await response.json().catch(() => null));
    } catch {
      healthy = false;
    } finally {
      clear(abortTimer);
      clear(hintTimer);
      abortTimer = hintTimer = null;
      abort = null;
    }

    if (disposed || cycleId !== cycle) return;

    const finishedAt = now();
    if (healthy) {
      running = false;
      publish({ state: "online", finishedAt, attempts });
      return;
    }

    const withinBudget = finishedAt - cycleStartedAt < timing.totalBudgetMs;
    if (attempts < timing.maxAttempts && withinBudget) {
      // Still inside the time a backend needs to start: keep trying, with a
      // pause that grows so a long outage costs few requests.
      publish({ state: "waking", finishedAt, attempts });
      const delay = Math.min(
        timing.retryMaxMs,
        timing.retryBaseMs * timing.retryGrowth ** (attempts - 1),
      );
      retryTimer = setTimer(() => {
        retryTimer = null;
        if (!disposed && cycleId === cycle) void attempt(cycleId);
      }, delay);
      return;
    }

    running = false;
    publish({ state: "unavailable", finishedAt, attempts });
  }

  function begin(force: boolean) {
    if (disposed || running) return;
    if (
      !force &&
      snapshot.finishedAt !== 0 &&
      now() - snapshot.finishedAt < timing.recheckAfterMs
    ) {
      // Checked recently: moving between pages or focusing the window must
      // not turn into polling.
      return;
    }
    running = true;
    cycle += 1;
    const cycleId = cycle;
    cycleStartedAt = now();
    attempts = 0;
    // Re-checking a healthy backend keeps showing "Online" until the answer
    // arrives, so the status does not flicker on every page change.
    publish(
      snapshot.state === "online"
        ? { startedAt: cycleStartedAt, attempts }
        : { state: "checking", startedAt: cycleStartedAt, attempts },
    );
    void attempt(cycleId);
  }

  return {
    getSnapshot: () => snapshot,
    subscribe: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    start: () => begin(true),
    refresh: () => begin(false),
    retry: () => begin(true),
    dispose: () => {
      disposed = true;
      cycle += 1;
      running = false;
      stopTimers();
      abort?.abort();
      abort = null;
      listeners.clear();
    },
  };
}
