import { useState, type FormEvent } from "react";

import { AuthLayout } from "./components/AuthLayout";
import { GoogleSignInButton } from "./GoogleSignInButton";
import { errorMessage } from "./api";
import { supabase, isSupabaseConfigured, SUPABASE_SETUP_MESSAGE } from "./supabase";

export const Register = ({ onSwitch }: { onSwitch: (view: string) => void }) => {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [googleBusy, setGoogleBusy] = useState(false);
  const [message, setMessage] = useState("");

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase) {
      setError(SUPABASE_SETUP_MESSAGE);
      return;
    }
    setLoading(true);
    setError("");
    setMessage("");
    try {
      const { error: err } = await supabase.auth.signUp({
        email,
        password,
        // The confirmation link returns to the address the app is open on,
        // the same way OAuth and password-reset links do.
        options: { emailRedirectTo: `${window.location.origin}` },
      });
      if (err) throw err;
      setMessage("Check your email for a confirmation link.");
    } catch (e: unknown) {
      setError(errorMessage(e, "Could not create the account. Please try again."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout
      title="Create Account"
      subtitle="Start assessing your network in a few seconds."
    >
      <form className="auth__form" onSubmit={handleSubmit}>
        <label className="field">
          <span className="label">Email</span>
          <input
            className="input"
            placeholder="Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            required
          />
        </label>
        <label className="field">
          <span className="label">Password</span>
          <input
            className="input"
            placeholder="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            required
          />
        </label>
        {!isSupabaseConfigured && <p className="alert alert--error">{SUPABASE_SETUP_MESSAGE}</p>}
        {error && (
          <p className="alert alert--error" role="alert">
            {error}
          </p>
        )}
        {message && (
          <p className="alert alert--success" role="status">
            {message}
          </p>
        )}
        <button
          type="submit"
          className="btn btn-primary btn-lg btn-block"
          disabled={loading || googleBusy}
        >
          {loading ? "Creating…" : "Create Account"}
        </button>
      </form>

      <div className="auth__divider">or</div>

      <div className="auth__providers">
        <GoogleSignInButton
          label="Sign up with Google"
          disabled={loading}
          onError={setError}
          onBusyChange={setGoogleBusy}
        />
      </div>

      <div className="auth__links">
        <a
          href="#"
          onClick={(e) => {
            e.preventDefault();
            onSwitch("login");
          }}
        >
          Back to Login
        </a>
      </div>
    </AuthLayout>
  );
};
