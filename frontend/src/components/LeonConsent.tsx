import { useId } from "react";

import { ExternalLink } from "lucide-react";

import type { LeonStatus } from "../leon";

// Google's terms for the Gemini API, read on 4 December 2026.
const GEMINI_TERMS_URL = "https://ai.google.dev/gemini-api/terms";

// The data-sharing switch for Leon AI, shown on the Leon page and under
// Settings → Privacy. The switch is off until the user turns it on, and
// Leon reads no SecureScope data while it is off.
export function LeonConsent({
  status,
  busy,
  onChange,
}: {
  status: LeonStatus;
  busy: boolean;
  onChange: (next: boolean) => void;
}) {
  const id = useId();
  const provider = status.provider ?? "the AI provider";
  return (
    <div className="leon-consent">
      <label className="leon-consent__toggle" htmlFor={id}>
        <input
          id={id}
          type="checkbox"
          checked={status.consent}
          disabled={busy}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span>Share my SecureScope scan data with the AI provider</span>
      </label>
      <p className="hint">
        When this is on, a question about your scans sends a short summary of your recent scans,
        findings, jobs and projects to {provider}
        {status.external
          ? ", which is outside this deployment."
          : ", which runs on the API host."}{" "}
        Your complete scan history and your access token are never sent. When it is off, Leon
        answers from general knowledge only and cannot see your data.
      </p>
    </div>
  );
}

// What the configured provider's terms say about the data it receives. The
// server reports which provider it is. For a provider it does not know, the
// reminder is to read that provider's own terms.
export function LeonDataUseNotice({
  status,
  compact = false,
}: {
  status: LeonStatus;
  compact?: boolean;
}) {
  const provider = status.provider ?? "the AI provider";
  if (status.provider_terms !== "gemini") {
    return (
      <p className="hint">
        SecureScope cannot confirm how {provider} handles the data it receives. Read the
        provider's terms before you share scan data.
      </p>
    );
  }
  return (
    <div className="leon-notice">
      <div className="leon-notice__title">Free-tier data use (Google Gemini)</div>
      {compact ? (
        <p>
          With a free-tier Gemini key, Google may use what is sent, and have people review it, to
          improve its products. Do not share data you are not allowed to send. Read more in
          Settings → Privacy.{" "}
          <a href={GEMINI_TERMS_URL} target="_blank" rel="noopener noreferrer">
            Google&apos;s terms
            <ExternalLink aria-hidden="true" />
          </a>
        </p>
      ) : (
        <>
          <p>
            Google&apos;s Gemini API terms (read 4 December 2026) say that when the API key is on
            the free tier, Google uses the content you send and the answers it generates to
            provide, improve and develop Google&apos;s products, services and machine-learning
            technologies.
          </p>
          <p>
            The same terms say that human reviewers may read, annotate and process that input and
            output, that Google disconnects it from your Google account, API key and Cloud project
            before reviewers see it, and that you should not submit sensitive, confidential or
            personal information to unpaid services. A scan summary can contain host names,
            addresses, ports and finding details, so only turn sharing on for data you are allowed
            to send.
          </p>
          <p>
            With a paid-tier key, Google says prompts and responses are not used to improve its
            products. SecureScope cannot tell which tier the configured key uses. The terms also
            allow only paid-tier use for applications made available to users in the European
            Economic Area, Switzerland or the United Kingdom.
          </p>
          <a href={GEMINI_TERMS_URL} target="_blank" rel="noopener noreferrer">
            Google&apos;s Gemini API terms
            <ExternalLink aria-hidden="true" />
          </a>
        </>
      )}
    </div>
  );
}
