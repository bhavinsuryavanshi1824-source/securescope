import { useId, useState } from "react";

import { ChevronDown, ExternalLink } from "lucide-react";

import type { LeonConsentPurpose, LeonStatus } from "../leon";

// Groq's data-handling page, the agreement that governs GroqCloud, its
// acceptable-use policy and its privacy policy, read on 4 December 2026.
const GROQ_DATA_URL = "https://console.groq.com/docs/your-data";
const GROQ_AGREEMENT_URL = "https://console.groq.com/docs/legal/services-agreement";
const GROQ_AUP_URL = "https://console.groq.com/docs/legal/ai-policy";
const GROQ_PRIVACY_URL = "https://groq.com/privacy-policy";

// Ollama's own pages, read on 4 December 2026.
const OLLAMA_URL = "https://ollama.com/";
const OLLAMA_OPENAI_URL = "https://docs.ollama.com/api/openai-compatibility";

// The two sharing choices for Leon AI, shown on the Leon page and under
// Settings → Privacy. Both are off until the user turns one on, and turning
// one on never turns the other on.
//
// The choices are two compact switches. What is sent, to whom and why is
// stated under "Privacy information" below them. That section stays open
// while message sending is not allowed, so the disclosure is on screen before
// anything can leave the deployment, and folds away once the user allows it.
// The user can open it again at any time.
//
// `showPrivacy={false}` leaves the section out and keeps only the switches,
// for a page where the disclosure is not shown. Settings → Privacy shows it.
export function LeonConsent({
  status,
  busy,
  onChange,
  showPrivacy = true,
}: {
  status: LeonStatus;
  busy: boolean;
  onChange: (purpose: LeonConsentPurpose, next: boolean) => void;
  showPrivacy?: boolean;
}) {
  const chatId = useId();
  const dataId = useId();
  // While message sending is not allowed the disclosure cannot be folded away:
  // it has to be on screen before anything can be sent. Once the user allows
  // message sending it folds away by itself, and from then on it opens and
  // closes on request.
  const locked = !status.consent.chat;
  const [opened, setOpened] = useState(false);
  const open = locked || opened;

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

      {showPrivacy ? (
        <details className="leon-privacy" open={open}>
          <summary
            className="leon-privacy__summary"
            aria-disabled={locked || undefined}
            onClick={(event) => {
              // React owns the open state, so the browser's own toggle is not used.
              event.preventDefault();
              if (!locked) setOpened(!open);
            }}
          >
            <ChevronDown className="leon-privacy__chevron" aria-hidden="true" />
            <span>Privacy information</span>
            <span className="leon-privacy__hint">
              {locked ? "Stays open until message sending is on" : "What is sent, to whom and why"}
            </span>
          </summary>

          <div className="leon-privacy__body">
            <p className="leon-privacy__intro">
              Leon answers with <strong>{provider}</strong>, an AI model that runs {where}. It is
              used only to generate Leon&apos;s replies. Nothing is sent to it until you allow it
              above. The two choices are separate: turning one on does not turn the other on.
            </p>

            <div className="leon-privacy__grid">
              <section>
                <p className="leon-privacy__title">Chat messages and conversation history</p>
                <p>
                  On: each request sends Leon&apos;s instructions, your question{historyText} to{" "}
                  {provider} so it can answer. Off: nothing is sent to {provider}, so Leon cannot
                  answer, and a question you type is neither sent nor saved. SecureScope never
                  sends your access token, email address or account details.
                </p>
              </section>
              <section>
                <p className="leon-privacy__title">SecureScope project and scan data</p>
                <p>
                  On: when a question is about your data, a short summary of your recent scans,
                  findings, jobs and projects{sizeText} is sent with the question. Off: Leon answers
                  from general knowledge only and cannot see your scans, findings, jobs or
                  projects. Your complete scan history is never sent. This choice only has an
                  effect while message sending is on.
                </p>
              </section>
            </div>

            <DataUseNotice status={status} />

            <p className="leon-privacy__note">
              The API keeps these choices while it runs. After an API restart both are off again,
              and nothing is sent until you turn them on.
            </p>
          </div>
      </details>
      ) : null}
    </div>
  );
}

// What the configured provider's terms say about the data it receives. The
// server reports which provider it is. For a provider it does not know, the
// reminder is to read that provider's own terms.
function DataUseNotice({ status }: { status: LeonStatus }) {
  const provider = status.provider ?? "the AI provider";
  if (status.provider_terms === "ollama") return <OllamaNotice status={status} />;
  if (status.provider_terms !== "groq") {
    return (
      <p className="leon-privacy__note">
        SecureScope cannot confirm how {provider} handles the data it receives. Read the
        provider&apos;s terms before you send messages or share scan data.
      </p>
    );
  }
  return (
    <div className="leon-notice">
      <div className="leon-notice__title">Data handling (Groq)</div>
      <p>
        Groq&apos;s Services Agreement (read 4 December 2026) says Groq does not access, use, store
        or retain what is sent or generated except as needed to provide the service, follow the
        law, keep the service reliable, or check compliance with its Acceptable Use &amp;
        Responsible AI Policy. It also says Groq is not permitted to use it to train or fine-tune
        models unless you give permission.
      </p>
      <p>
        Groq&apos;s data page says inference requests are not retained by default, but inputs and
        outputs may be logged temporarily for system reliability and abuse monitoring for up to 30
        days, and that data is stored in Google Cloud buckets in the United States. That logging
        can be switched off with Zero Data Retention in the Groq console; SecureScope cannot tell
        which settings the operator has chosen.
      </p>
      <p>
        Your questions, this conversation and a scan summary can contain host names, addresses,
        ports and finding details, so only turn these choices on for data you are allowed to send.
      </p>
      <div className="leon-notice__links">
        <a href={GROQ_DATA_URL} target="_blank" rel="noopener noreferrer">
          Groq&apos;s data handling
          <ExternalLink aria-hidden="true" />
        </a>
        <a href={GROQ_AGREEMENT_URL} target="_blank" rel="noopener noreferrer">
          Groq Services Agreement
          <ExternalLink aria-hidden="true" />
        </a>
        <a href={GROQ_AUP_URL} target="_blank" rel="noopener noreferrer">
          Acceptable Use &amp; Responsible AI Policy
          <ExternalLink aria-hidden="true" />
        </a>
        <a href={GROQ_PRIVACY_URL} target="_blank" rel="noopener noreferrer">
          Groq privacy policy
          <ExternalLink aria-hidden="true" />
        </a>
      </div>
    </div>
  );
}

// Leon with a local Ollama server. It says where the model runs and what is
// still online elsewhere; it does not claim that the whole application is
// offline, because sign-in and the database use the configured Supabase
// services either way.
function OllamaNotice({ status }: { status: LeonStatus }) {
  return (
    <div className="leon-notice">
      <div className="leon-notice__title">Local model (Ollama)</div>
      <p>
        {status.external
          ? "Ollama is configured at an address outside this deployment. Leon sends its requests to that address only; they are not intentionally sent to an external AI provider."
          : "Ollama runs on the computer that hosts the SecureScope API. Leon sends its requests to that local address only; they are not intentionally sent to an external AI provider."}
      </p>
      {status.model ? (
        <p>
          The model configured for Leon is <strong>{status.model}</strong>. A model whose name ends
          in <code>:cloud</code> runs on Ollama&apos;s servers even when the address is local, so
          use a model downloaded to the machine if the request must stay on it.
        </p>
      ) : null}
      <p>
        The rest of the application is not offline: signing in and the database still use the
        Supabase services configured for this deployment.
      </p>
      <p>
        Your questions, this conversation and a scan summary can contain host names, addresses,
        ports and finding details, so only turn these choices on for data you are allowed to send.
      </p>
      <div className="leon-notice__links">
        <a href={OLLAMA_URL} target="_blank" rel="noopener noreferrer">
          Ollama
          <ExternalLink aria-hidden="true" />
        </a>
        <a href={OLLAMA_OPENAI_URL} target="_blank" rel="noopener noreferrer">
          Ollama&apos;s OpenAI-compatible API
          <ExternalLink aria-hidden="true" />
        </a>
      </div>
    </div>
  );
}
