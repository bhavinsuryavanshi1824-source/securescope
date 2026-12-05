import { useEffect, useRef, useState, type FormEvent } from "react";
import { LoaderCircle } from "lucide-react";
import { AuthLayout } from "./components/AuthLayout";
import { supabase, SUPABASE_SETUP_MESSAGE } from "./supabase";
import { useAuth } from "./auth-context";

// The two addresses Supabase returns to after an external sign-in or a
// password-reset email. They use the same card as the login page.

// What the provider or Supabase reported in the address. Supabase sends the
// reason in the query and in the hash, and the client removes it from the
// address afterwards, so it is read while the page first renders.
function urlError(): { error: string; description: string; code: string } {
  const query = new URLSearchParams(window.location.search);
  const hash = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const pick = (name: string) => query.get(name) || hash.get(name) || "";
  return { error: pick("error"), description: pick("error_description"), code: pick("error_code") };
}

function rawUrlError(): string {
  const { error, description, code } = urlError();
  return description || error || code || "";
}

// The reason for a failed external sign-in, in words a user can act on. The
// error codes are the ones Supabase Auth sends.
function signInError(): string {
  const { error, description, code } = urlError();
  if (!error && !description && !code) return "";
  switch (code) {
    case "identity_already_exists":
    case "email_exists":
      return "An account with this email address already exists. Sign in with your email and password instead.";
    case "signup_disabled":
      return "New sign-ups are not allowed for this project. Sign in with an existing account.";
    case "user_banned":
      return "This account has been suspended.";
    case "provider_email_needs_verification":
      return "Google did not provide a verified email address, so no account could be created.";
    case "provider_disabled":
    case "oauth_provider_not_supported":
      return "Google sign-in is not enabled for this Supabase project.";
    case "flow_state_expired":
    case "flow_state_not_found":
    case "flow_state_already_used":
    case "bad_oauth_state":
    case "bad_code_verifier":
      return "This sign-in request is no longer valid. Please start again from the login page.";
    case "over_request_rate_limit":
      return "Too many sign-in attempts. Please wait a moment and try again.";
    default:
      break;
  }
  // A refusal by the provider itself carries no Supabase error code; this is
  // what Google answers when the consent screen is closed or declined.
  if (!code && error === "access_denied") {
    return "Sign-in was cancelled. You can try again whenever you like.";
  }
  return description || error || code;
}

// How long the callback waits for the application to hold the session before
// it leaves the callback address anyway.
const SESSION_HANDOFF_MS = 3000;

export const OAuthCallback = ({ onDone }: { onDone: () => void }) => {
  const { token } = useAuth();
  const [initialError] = useState(signInError);
  // The answer of the session check; null until it has answered.
  const [check, setCheck] = useState<{ session: boolean; error: string } | null>(null);
  const left = useRef(false);

  useEffect(() => {
    if (!supabase || initialError) return;
    let active = true;
    // The client turns the code or tokens in the address into a session while
    // it starts, so waiting for the session is all that is needed.
    void supabase.auth.getSession().then(({ data, error: sessionError }) => {
      if (!active) return;
      setCheck(
        data.session
          ? { session: true, error: "" }
          : {
              session: false,
              error: sessionError?.message || "Sign-in could not be completed.",
            },
      );
    });
    return () => {
      active = false;
    };
  }, [initialError]);

  // True once the client has turned the code in the address into a session.
  const sessionFound = check?.session ?? false;
  // True once there is nothing left to wait for.
  const checked = !supabase || Boolean(initialError) || check !== null;
  // The provider refused the sign-in. Say so even when a session from earlier
  // is still there.
  const error = !supabase ? SUPABASE_SETUP_MESSAGE : initialError || check?.error || "";

  // Leave the callback only when the application itself holds the session, so
  // the dashboard is shown rather than the login form for a moment. The
  // session is in storage by then, so a reload restores it even if the
  // hand-off takes longer than expected.
  useEffect(() => {
    if (!sessionFound || left.current) return;
    if (token) {
      left.current = true;
      onDone();
      return;
    }
    const timer = setTimeout(() => {
      if (left.current) return;
      left.current = true;
      onDone();
    }, SESSION_HANDOFF_MS);
    return () => clearTimeout(timer);
  }, [sessionFound, token, onDone]);

  const working = !checked || (sessionFound && !token);

  return (
    <AuthLayout center title="SecureScope" subtitle="External sign-in">
      {working ? (
        <div className="auth__status" role="status">
          <div className="auth__spinner" aria-hidden="true">
            <LoaderCircle className="spin" />
          </div>
          <p>Completing sign-in…</p>
        </div>
      ) : (
        <div className="auth__form">
          <p className="alert alert--error" role="alert">
            {error}
          </p>
          <a href="/" className="btn btn-lg btn-block">
            Back to login
          </a>
        </div>
      )}
    </AuthLayout>
  );
};

export const ResetPassword = ({ onDone }: { onDone: () => void }) => {
  const [initialError] = useState(rawUrlError);
  // The answer of the session check; null until it has answered.
  const [check, setCheck] = useState<{ allowed: boolean } | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!supabase || initialError) return;
    let active = true;
    // The reset link carries a short-lived session, which the client picks up
    // from the address. Without it the password cannot be changed here.
    void supabase.auth.getSession().then(({ data }) => {
      if (!active) return;
      setCheck({ allowed: Boolean(data.session) });
    });
    return () => {
      active = false;
    };
  }, [initialError]);

  // True once there is nothing left to wait for.
  const ready = !supabase || Boolean(initialError) || check !== null;
  const allowed = check?.allowed ?? false;
  const blockedReason = !supabase
    ? SUPABASE_SETUP_MESSAGE
    : error || initialError || "This reset link is invalid or has expired.";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase) return;
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    setError("");
    const { error: updateError } = await supabase.auth.updateUser({ password });
    setLoading(false);
    if (updateError) {
      setError(updateError.message);
      return;
    }
    setMessage("Your password has been updated.");
  };

  return (
    <AuthLayout center title="Choose a new password" subtitle="Your reset link is valid.">
      {!ready ? (
        <div className="auth__status" role="status">
          <div className="auth__spinner" aria-hidden="true">
            <LoaderCircle className="spin" />
          </div>
          <p>Checking the link…</p>
        </div>
      ) : !allowed ? (
        <div className="auth__form">
          <p className="alert alert--error" role="alert">
            {blockedReason}
          </p>
          <a href="/" className="btn btn-lg btn-block">
            Back to login
          </a>
        </div>
      ) : message ? (
        <div className="auth__form">
          <p className="alert alert--success" role="status">
            {message}
          </p>
          <button type="button" className="btn btn-primary btn-lg btn-block" onClick={onDone}>
            Continue to SecureScope
          </button>
        </div>
      ) : (
        <form className="auth__form" onSubmit={handleSubmit}>
          <label className="field">
            <span className="label">New password</span>
            <input
              className="input"
              placeholder="New password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              required
            />
          </label>
          <label className="field">
            <span className="label">Confirm new password</span>
            <input
              className="input"
              placeholder="Confirm new password"
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="new-password"
              required
            />
          </label>
          {error && (
            <p className="alert alert--error" role="alert">
              {error}
            </p>
          )}
          <button
            type="submit"
            className="btn btn-primary btn-lg btn-block"
            disabled={loading}
          >
            {loading ? "Saving…" : "Save new password"}
          </button>
        </form>
      )}
    </AuthLayout>
  );
};
