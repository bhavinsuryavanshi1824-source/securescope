import { apiRequest } from "./api";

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

export type LeonStatus = {
  configured: boolean;
  setup_message: string | null;
  provider: string | null;
  model: string | null;
  // True when the AI provider is outside the SecureScope deployment.
  external: boolean;
  // Which provider's data-handling terms the interface can describe.
  provider_terms: "gemini" | null;
  consent: boolean;
  limits: {
    max_message_chars: number;
    max_history_messages: number;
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

// The Leon routes sit under /api, which is already forwarded to the API.
export const getLeonStatus = (token: string | null) =>
  apiRequest<LeonStatus>(token, "/api/leon/status");

export const getLeonConversation = (token: string | null) =>
  apiRequest<{ messages: LeonMessage[] }>(token, "/api/leon/conversation");

// `timeoutMs` is how long the browser waits. The caller passes the provider
// timeout plus a margin, so the API's own answer (including "the provider did
// not answer") reaches the user instead of the browser giving up first.
export const askLeon = (token: string | null, message: string, timeoutMs: number) =>
  apiRequest<LeonReply>(
    token,
    "/api/leon/chat",
    {
      method: "POST",
      body: JSON.stringify({ message }),
    },
    { timeoutMs },
  );

export const clearLeonConversation = (token: string | null) =>
  apiRequest<void>(token, "/api/leon/conversation", { method: "DELETE" });

export const setLeonConsent = (token: string | null, consent: boolean) =>
  apiRequest<{ consent: boolean }>(token, "/api/leon/consent", {
    method: "PUT",
    body: JSON.stringify({ consent }),
  });
