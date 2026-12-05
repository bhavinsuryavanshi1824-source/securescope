import { ApiError, apiRequest } from "./api";

// What an answer was based on:
//   securescope  the user's own SecureScope data
//   general      general knowledge; no data was needed or read
//   no_consent   the question needed the user's data, which is not shared
//   unavailable  the user's data could not be read
//   refusal      declined without asking the AI provider
//   scope        Leon cannot act; answered without asking the AI provider
export type LeonEvidence =
  | "securescope"
  | "general"
  | "no_consent"
  | "unavailable"
  | "refusal"
  | "scope";

export type LeonMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  evidence: LeonEvidence | null;
  scans: string[];
  truncated: boolean;
};

// The two things a user can allow, each on its own. Both are off until the
// user turns one on, and turning one on never turns the other on.
//   chat  the user's messages and the recent conversation may be sent to the
//         AI provider. Without it the API makes no provider request.
//   data  a short summary of the user's SecureScope data may be sent with a
//         question that is about that data.
export type LeonConsentPurpose = "chat" | "data";
export type LeonConsentState = { chat: boolean; data: boolean };

export type LeonStatus = {
  configured: boolean;
  setup_message: string | null;
  provider: string | null;
  model: string | null;
  // True when the AI provider is outside the SecureScope deployment.
  external: boolean;
  // Which provider's data-handling terms the interface can describe.
  provider_terms: "groq" | "ollama" | null;
  consent: LeonConsentState;
  limits: {
    max_message_chars: number;
    max_history_messages: number;
    // How much SecureScope data may be sent with one question.
    max_context_chars: number;
    requests_per_minute: number;
    // How long the provider call may take on the server.
    timeout_seconds: number;
  };
};

export type LeonReply = {
  user_message: LeonMessage;
  reply: LeonMessage;
  evidence: LeonEvidence;
  scans: string[];
  truncated: boolean;
};

// The API refuses a question with 403 when the user has not allowed their
// messages to be sent to the provider. Nothing was sent and nothing was
// saved, so the question is still in the box.
export const CONSENT_REQUIRED_TEXT =
  "Leon did not send your question to the AI provider. Turn on “Send my chat messages and conversation history to the AI provider” first. Your question is still in the box.";

export class LeonConsentRequired extends Error {
  constructor() {
    super(CONSENT_REQUIRED_TEXT);
    this.name = "LeonConsentRequired";
  }
}

// The API answers 502 with one of these codes when the AI provider could not
// produce an answer. The wording sent with them is written for the user (for
// example, that Ollama is not running), so the Leon page shows it instead of
// the general "the backend could not complete the request". An answer without
// one of these codes is never shown, whatever it says.
const PROVIDER_FAILURE_CODES = new Set([
  "leon_provider_failed",
  "leon_provider_unavailable",
  "leon_provider_model_missing",
  "leon_provider_timeout",
]);

export class LeonProviderError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "LeonProviderError";
  }
}

// The Leon routes sit under /api, which is already forwarded to the API.
export const getLeonStatus = (token: string | null) =>
  apiRequest<LeonStatus>(token, "/api/leon/status");

export const getLeonConversation = (token: string | null) =>
  apiRequest<{ messages: LeonMessage[] }>(token, "/api/leon/conversation");

// `timeoutMs` is how long the browser waits. The caller passes the provider
// timeout plus a margin, so the API's own answer (including "the provider did
// not answer") reaches the user instead of the browser giving up first.
export const askLeon = async (token: string | null, message: string, timeoutMs: number) => {
  try {
    return await apiRequest<LeonReply>(
      token,
      "/api/leon/chat",
      {
        method: "POST",
        body: JSON.stringify({ message }),
      },
      { timeoutMs },
    );
  } catch (error) {
    // On this route 403 means only one thing: message sending is not allowed.
    if (error instanceof ApiError && error.status === 403) throw new LeonConsentRequired();
    // A provider failure the API described for the user. Nothing was stored,
    // so the question is still in the box and can be sent again.
    if (
      error instanceof ApiError &&
      error.status === 502 &&
      error.code !== null &&
      PROVIDER_FAILURE_CODES.has(error.code) &&
      error.detail
    ) {
      throw new LeonProviderError(error.detail);
    }
    throw error;
  }
};

export const clearLeonConversation = (token: string | null) =>
  apiRequest<void>(token, "/api/leon/conversation", { method: "DELETE" });

// Changes one purpose. The answer carries both flags, so the interface shows
// what the server holds and cannot drift from it.
export const setLeonConsent = (
  token: string | null,
  purpose: LeonConsentPurpose,
  consent: boolean,
) =>
  apiRequest<LeonConsentState>(token, `/api/leon/consent/${purpose}`, {
    method: "PUT",
    body: JSON.stringify({ consent }),
  });
