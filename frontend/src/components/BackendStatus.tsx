import { AlertTriangle, RefreshCw } from "lucide-react";

import type { BackendHealthState } from "../lib/backendHealth";

const LABEL: Record<BackendHealthState, string> = {
  checking: "Checking connection",
  online: "Online",
  waking: "Waking up",
  unavailable: "Temporarily unavailable",
};

// The status colours the app already uses: grey, amber (pulsing), green, red.
const TONE: Record<BackendHealthState, string> = {
  checking: "neutral",
  online: "completed",
  waking: "running",
  unavailable: "failed",
};

const DETAIL: Record<BackendHealthState, string> = {
  checking: "Checking whether the backend API answers.",
  online: "The backend API answers its health check. Individual features can still fail.",
  waking: "The backend API is starting up. This can take up to a minute.",
  unavailable: "The backend API did not answer its health check.",
};

type PillProps = { state: BackendHealthState };

// The status pill for the top bar. It reports the API only: it says nothing
// about Supabase, scanning or any other feature.
export function BackendStatusPill({ state }: PillProps) {
  return (
    <span className={`status status--${TONE[state]}`} role="status" title={DETAIL[state]}>
      <span className="status__dot" aria-hidden="true" />
      <span className="status__text">
        <span className="sr-only">Backend connection: </span>
        {LABEL[state]}
      </span>
    </span>
  );
}

type BannerProps = {
  state: BackendHealthState;
  onRetry: () => void;
};

// A notice above the page content while the backend is starting or cannot be
// reached. It does not cover the page: the user can keep navigating, and the
// pages keep whatever data they already have.
export function BackendStatusBanner({ state, onRetry }: BannerProps) {
  if (state !== "waking" && state !== "unavailable") return null;
  const waking = state === "waking";
  return (
    <div className={`alert ${waking ? "alert--warning" : "alert--error"} backend-notice`}>
      <AlertTriangle aria-hidden="true" />
      <span className="backend-notice__text">
        {waking
          ? "The backend is waking up. This can take up to a minute, and the dashboard reloads as soon as it answers."
          : "The backend is temporarily unavailable. Data on this page may be missing or out of date."}
      </span>
      {waking ? null : (
        <button type="button" className="btn btn-sm" onClick={onRetry}>
          <RefreshCw aria-hidden="true" />
          Retry
        </button>
      )}
    </div>
  );
}
