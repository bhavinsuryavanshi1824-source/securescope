import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { AlertTriangle, Bot, RefreshCw, Send, Settings, Trash2 } from "lucide-react";

import { ApiError, errorMessage } from "../api";
import { useAuth } from "../auth-context";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { GlassCard } from "../components/GlassCard";
import { LeonConsent } from "../components/LeonConsent";
import { EmptyState, PageHeader } from "../components/Primitives";
import { SkeletonRows } from "../components/Skeleton";
import {
  askLeon,
  clearLeonConversation,
  getLeonConversation,
  getLeonStatus,
  LeonConsentRequired,
  setLeonConsent,
  type LeonConsentPurpose,
  type LeonEvidence,
  type LeonMessage,
  type LeonStatus,
} from "../leon";

const SUGGESTED_PROMPTS = [
  "Explain my latest scan.",
  "Which findings should I fix first?",
  "Explain this open port.",
  "How can I remediate my critical findings?",
  "Explain the difference between TCP and UDP.",
];

// The line under an answer that says what it was based on.
function evidenceText(message: LeonMessage): string {
  const scans = message.scans.length;
  switch (message.evidence) {
    case "securescope":
      if (scans === 0) return "Based on your SecureScope account, which has no saved scans.";
      return `Based on your SecureScope data (${scans} scan${scans === 1 ? "" : "s"}${
        message.truncated ? ", partial" : ""
      }).`;
    case "general":
      return "General cybersecurity knowledge. Your data was not used.";
    case "no_consent":
      return "Your scan data is not shared, so Leon could not see it.";
    case "unavailable":
      return "Your scan data could not be read.";
    case "refusal":
      return "Declined. Leon only helps with explanation and defensive remediation.";
    case "scope":
      return "Leon cannot start scans, run commands or change a system.";
    default:
      return "";
  }
}

function evidenceTone(evidence: LeonEvidence | null): string {
  if (evidence === "securescope") return "leon__evidence--data";
  if (evidence === "no_consent" || evidence === "unavailable") return "leon__evidence--warn";
  return "";
}

// How long the browser waits for an answer: a little longer than the provider
// call may take on the server, and under the 120 seconds after which the
// hosting proxy ends a request. An unexpected value from the server falls back
// to the ordinary request timeout.
const MAX_CHAT_TIMEOUT_MS = 115_000;
const CHAT_MARGIN_MS = 20_000;
function chatTimeoutMs(status: LeonStatus | null): number {
  const seconds = status?.limits.timeout_seconds;
  if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds <= 0) return 60_000;
  return Math.min(Math.ceil(seconds * 1000) + CHAT_MARGIN_MS, MAX_CHAT_TIMEOUT_MS);
}

function Message({ message }: { message: LeonMessage }) {
  const own = message.role === "user";
  const evidence = own ? "" : evidenceText(message);
  return (
    <article className={`leon__message leon__message--${own ? "user" : "assistant"}`}>
      <div className="leon__role">{own ? "You" : "Leon"}</div>
      <div className="leon__bubble">{message.content}</div>
      {evidence ? (
        <div className={`leon__evidence ${evidenceTone(message.evidence)}`.trim()}>{evidence}</div>
      ) : null}
    </article>
  );
}

// Shown while the API is answering. It is a waiting state only: three dots
// and a short label in an ordinary Leon bubble, with no text of its own, so
// nothing is streamed or invented. The page renders one while the single
// request in flight is pending, so a second one cannot appear.
function ThinkingIndicator() {
  return (
    <div className="leon__message leon__message--assistant" role="status">
      <div className="leon__role">Leon</div>
      <div className="leon__bubble leon__typing">
        <span className="leon__typing-dots" aria-hidden="true">
          <span className="leon__typing-dot" />
          <span className="leon__typing-dot" />
          <span className="leon__typing-dot" />
        </span>
        <span className="leon__typing-label">Leon is thinking…</span>
      </div>
    </div>
  );
}

// Leon AI: a conversation with the cybersecurity and networking assistant.
// The page only talks to the authenticated /api/leon routes; it never sends a
// user id, and the server decides whose data may be used.
export function LeonPage() {
  const { token } = useAuth();
  const [status, setStatus] = useState<LeonStatus | null>(null);
  const [messages, setMessages] = useState<LeonMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState("");
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  // True only while the chat request itself is pending. It is separate from
  // `sending`, which also stays true while a failed request's status is
  // refreshed, so the indicator ends the moment the request has answered.
  const [thinking, setThinking] = useState(false);
  const [sendError, setSendError] = useState("");
  const [retryText, setRetryText] = useState("");
  const [clearing, setClearing] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [consentBusy, setConsentBusy] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const sendingRef = useRef(false);

  // Load the status and the saved conversation. Nothing is set before the
  // first answer arrives, and a reload that has been superseded is ignored.
  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const [nextStatus, conversation] = await Promise.all([
          getLeonStatus(token),
          getLeonConversation(token),
        ]);
        if (cancelled) return;
        setStatus(nextStatus);
        setMessages(conversation.messages);
        setLoadError("");
      } catch (error) {
        if (!cancelled) {
          // A server without the Leon routes answers 404; say so instead of
          // the generic "item not found".
          setLoadError(
            error instanceof ApiError && error.status === 404
              ? "Leon AI is not available on this server."
              : errorMessage(error, "Leon could not be loaded. Please try again."),
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [token, attempt]);

  // Keep the newest message in view. Only the list scrolls, so the page and
  // its header stay where they are.
  useEffect(() => {
    const list = listRef.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [messages, thinking]);

  // A question can only be sent while the user allows their messages to go
  // to the provider. Without that permission the API would refuse it, so the
  // page does not send one at all.
  const canSend = status?.configured === true && status.consent.chat;

  const send = async (text: string) => {
    const message = text.trim();
    // The ref is checked as well as the state, so two key presses that arrive
    // before the next render cannot send the same message twice.
    if (!message || sendingRef.current || !canSend) return;
    sendingRef.current = true;
    setSending(true);
    setThinking(true);
    setSendError("");
    setRetryText("");
    try {
      const result = await askLeon(token, message, chatTimeoutMs(status));
      // The answer and the end of the waiting state arrive in one render.
      setThinking(false);
      setMessages((current) => [...current, result.user_message, result.reply]);
      setInput("");
    } catch (error) {
      // The request has failed, so the indicator goes at once, even though
      // the status may still be refreshed below.
      setThinking(false);
      // The question stays in the box, so it can be sent again as it is.
      setSendError(errorMessage(error, "Leon could not answer. Please try again."));
      setRetryText(message);
      if (error instanceof LeonConsentRequired) {
        // The permission was turned off, or lost with an API restart, since
        // the page was loaded. Show what the server holds now; nothing was
        // sent and nothing was saved.
        try {
          setStatus(await getLeonStatus(token));
        } catch {
          // The reason is already shown; the switches keep their last state.
        }
      }
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };

  const clear = async () => {
    setClearing(true);
    try {
      await clearLeonConversation(token);
      setMessages([]);
      setSendError("");
      setRetryText("");
      setConfirmOpen(false);
    } catch (error) {
      setSendError(
        errorMessage(error, "The conversation could not be cleared. Please try again."),
      );
      setConfirmOpen(false);
    } finally {
      setClearing(false);
    }
  };

  // One purpose at a time. The answer carries both flags, so the switches
  // show what the server holds: one choice never changes the other here.
  const changeConsent = async (purpose: LeonConsentPurpose, next: boolean) => {
    setConsentBusy(true);
    try {
      const result = await setLeonConsent(token, purpose, next);
      setStatus((current) => (current ? { ...current, consent: result } : current));
    } catch (error) {
      setSendError(errorMessage(error, "The setting could not be saved. Please try again."));
    } finally {
      setConsentBusy(false);
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter sends; Shift+Enter starts a new line. A key that confirms a word
    // being written with an input method (a candidate in an Indian-language
    // keyboard, for example) must not send the half-written message.
    if (event.nativeEvent.isComposing || event.key === "Process") return;
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send(input);
    }
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void send(input);
  };

  const configured = status?.configured === true;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Assistant"
        icon={<Bot aria-hidden="true" />}
        title="Leon AI"
        subtitle="Cybersecurity and networking assistant. Ask about ports and protocols, your scans and findings, and safe remediation."
        actions={
          <button
            type="button"
            className="btn"
            onClick={() => setConfirmOpen(true)}
            disabled={!configured || messages.length === 0 || sending}
          >
            <Trash2 aria-hidden="true" />
            Clear conversation
          </button>
        }
      />

      {loading ? <SkeletonRows rows={3} label="Loading Leon" /> : null}

      {loadError ? (
        <div className="alert alert--error" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{loadError}</span>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setLoading(true);
              setAttempt((count) => count + 1);
            }}
          >
            <RefreshCw aria-hidden="true" />
            Retry
          </button>
        </div>
      ) : null}

      {status && !status.configured ? (
        <GlassCard className="card-pad">
          <div className="card-head">
            <div>
              <h2 className="card-title">
                <Settings aria-hidden="true" />
                Setup required
              </h2>
              <p className="card-sub">Leon AI is not available on this server yet.</p>
            </div>
          </div>
          <p className="alert alert--warning">{status.setup_message}</p>
          <p className="hint">
            Until an AI provider is configured, Leon cannot answer. The rest of SecureScope AI
            works as before.
          </p>
        </GlassCard>
      ) : null}

      {configured && status ? (
        <GlassCard className="card-pad leon">
          {/* The two sharing choices. The page shows only the switches: what
              is sent, to whom and why is stated under Settings → Privacy, and
              the provider is never named in the chat itself. */}
          <div className="leon__meta">
            <LeonConsent
              status={status}
              busy={consentBusy}
              showPrivacy={false}
              onChange={(purpose, next) => void changeConsent(purpose, next)}
            />
          </div>

          <div
            className="leon__messages"
            ref={listRef}
            role="log"
            aria-live="polite"
            aria-label="Conversation with Leon"
          >
            {messages.length === 0 && !sending ? (
              <EmptyState
                icon={<Bot />}
                title="Ask Leon"
                text="Leon explains networking and security concepts, and can summarise your SecureScope scans when you allow data sharing."
              />
            ) : null}
            {messages.map((message) => (
              <Message key={message.id} message={message} />
            ))}
            {thinking ? <ThinkingIndicator /> : null}
          </div>

          {messages.length === 0 ? (
            <div className="chips chips--spaced" aria-label="Suggested prompts">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="chip"
                  disabled={sending || !canSend}
                  onClick={() => void send(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>
          ) : null}

          {sendError ? (
            <div className="alert alert--error leon__error" role="alert">
              <AlertTriangle aria-hidden="true" />
              <span>{sendError}</span>
              {retryText ? (
                <button type="button" className="btn btn-sm" onClick={() => void send(retryText)} disabled={sending}>
                  <RefreshCw aria-hidden="true" />
                  Retry
                </button>
              ) : null}
            </div>
          ) : null}

          <form className="leon__composer" onSubmit={onSubmit}>
            <label className="sr-only" htmlFor="leon-input">
              Message for Leon
            </label>
            <textarea
              id="leon-input"
              className="textarea leon__input"
              rows={2}
              value={input}
              maxLength={status.limits.max_message_chars}
              placeholder={
                canSend
                  ? "Ask Leon a question…"
                  : "Turn on message sending above to ask Leon a question."
              }
              disabled={sending || !canSend}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={onKeyDown}
            />
            <button
              type="submit"
              className="btn btn-primary"
              disabled={sending || !canSend || !input.trim()}
            >
              <Send aria-hidden="true" />
              {sending ? "Sending…" : "Send"}
            </button>
          </form>
        </GlassCard>
      ) : null}

      <ConfirmDialog
        open={confirmOpen}
        title="Clear this conversation?"
        description="Every message in this conversation is deleted. This cannot be undone."
        confirmLabel="Clear conversation"
        busy={clearing}
        onConfirm={() => void clear()}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
