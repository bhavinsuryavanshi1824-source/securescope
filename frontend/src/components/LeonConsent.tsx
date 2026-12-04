import { useId } from "react";

import { ExternalLink } from "lucide-react";

import type { LeonConsentPurpose, LeonStatus } from "../leon";

// Google's terms for the Gemini API, read on 4 December 2026.
const GEMINI_TERMS_URL = "https://ai.google.dev/gemini-api/terms";

// The two sharing choices for Leon AI, shown on the Leon page and under
// Settings → Privacy. Both are off until the user turns one on, and turning
// one on never turns the other on. What is sent, to whom and for what is
// stated here, before the first request can be made.
export function LeonConsent({
  status,
  busy,
  onChange,
}: {
  status: LeonStatus;
  busy: boolean;
  onChange: (purpose: LeonConsentPurpose, next: boolean) => void;
}) {
  const chatId = useId();
  const dataId = useId();
  const provider = status.provider ?? "the AI provider";
  const where = status.external ? "outside this deployment" : "on the API host";
  // Stated when the server reports them, and left out when it does not, so
  // the page never shows a missing number.
  const { max_history_messages: history, max_context_chars: contextChars } = status.limits;
  const historyText =
    typeof history === "number"
      ? ` and up to ${history} earlier messages of this conversation`
      : " and the earlier messages of this conversation";
  const sizeText = typeof contextChars === "number" ? ` (at most ${contextChars} characters)` : "";

  return (
    <div className="leon-consent">
      <p className="leon-consent__intro">
        Leon answers with <strong>{provider}</strong>, an AI model that runs {where}. It is used
        only to generate Leon&apos;s replies. Nothing is sent to it until you allow it below. The
        two choices are separate: turning one on does not turn the other on.
      </p>

      <div className="leon-consent__choice">
        <label className="leon-consent__toggle" htmlFor={chatId}>
          <input
            id={chatId}
            type="checkbox"
            checked={status.consent.chat}
            disabled={busy}
            onChange={(event) => onChange("chat", event.target.checked)}
          />
          <span>Send my chat messages and conversation history to the AI provider</span>
        </label>
        <p className="hint">
          On: each request sends Leon&apos;s instructions, your question{historyText} to {provider}{" "}
          so it can answer. Off: nothing is sent to {provider}, so Leon cannot answer, and a
          question you type is neither sent nor saved. SecureScope never sends your access token,
          email address or account details.
        </p>
      </div>

      <div className="leon-consent__choice">
        <label className="leon-consent__toggle" htmlFor={dataId}>
          <input
            id={dataId}
            type="checkbox"
            checked={status.consent.data}
            disabled={busy}
            onChange={(event) => onChange("data", event.target.checked)}
          />
          <span>Share my SecureScope scan and project data with the AI provider</span>
        </label>
        <p className="hint">
          On: when a question is about your data, a short summary of your recent scans,
          findings, jobs and projects{sizeText} is sent with the question. Off: Leon answers from
          general knowledge only and cannot see your scans, findings, jobs or projects. Your
          complete scan history is never sent. This choice only has an effect while message
          sending is on.
        </p>
      </div>

      <p className="hint">
        The API keeps these choices while it runs. After an API restart both are off again, and
        nothing is sent until you turn them on.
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
        provider&apos;s terms before you send messages or share scan data.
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
            personal information to unpaid services. Your questions, this conversation and a scan
            summary can contain host names, addresses, ports and finding details, so only turn
            these choices on for data you are allowed to send.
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
