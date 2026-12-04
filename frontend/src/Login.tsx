import { useState, type FormEvent } from "react";

import { AuthLayout } from "./components/AuthLayout";
import { GoogleSignInButton } from "./GoogleSignInButton";
import { errorMessage } from "./api";
import { useAuth } from "./auth-context";
import { supabase, isSupabaseConfigured, SUPABASE_SETUP_MESSAGE } from "./supabase";

// Apple sign-in is not part of the first release: the provider is disabled in
// Supabase and the flow has not been tested. The implementation is kept and
// only hidden; set this to true once the Apple provider is configured and
// verified.
const APPLE_SIGN_IN_ENABLED: boolean = false;

export const Login = ({ onSwitch }: { onSwitch: (view: string) => void }) => {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [googleBusy, setGoogleBusy] = useState(false);
  const [message, setMessage] = useState("");

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setMessage("");
    try {
      await login(email, password);
    } catch (e: unknown) {
      setError(errorMessage(e, "Sign-in failed. Please try again."));
    } finally {
      setLoading(false);
    }
  };

  const handleApple = async () => {
    if (!supabase) {
      setError(SUPABASE_SETUP_MESSAGE);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const { error } = await supabase.auth.signInWithOAuth({
        provider: "apple",
        options: { redirectTo: `${window.location.origin}/oauth/callback` },
      });
      if (error) throw new Error(error.message);
    } catch (e: unknown) {
      setError(errorMessage(e, "Sign-in could not be started. Please try again."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout title="SecureScope Login" subtitle="Sign in to your security workspace.">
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
        <div className="field">
          <label className="label" htmlFor="login-password">
            Password
          </label>
          <span className="input-with-action">
            <input
              id="login-password"
              className="input"
              placeholder="Password"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
            <button
              type="button"
              className="input-action"
              onClick={() => setShowPassword((v) => !v)}
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </span>
        </div>
        {!isSupabaseConfigured && <p className="alert alert--error">{SUPABASE_SETUP_MESSAGE}</p>}
        {error && (
          <p className="alert alert--error" role="alert">
            {error}
          </p>
        )}
        {message && <p className="alert alert--success">{message}</p>}
        <button
          type="submit"
          className="btn btn-primary btn-lg btn-block"
          disabled={loading || googleBusy}
        >
          {loading ? "Logging in…" : "Login"}
        </button>
      </form>

      <div className="auth__divider">or</div>

      <div className="auth__providers">
        <GoogleSignInButton
          label="Continue with Google"
          disabled={loading}
          onError={setError}
          onBusyChange={setGoogleBusy}
        />
        {APPLE_SIGN_IN_ENABLED && (
          <button
            type="button"
            className="btn btn-lg btn-block"
            onClick={() => void handleApple()}
            disabled={loading || googleBusy}
          >
            {loading ? "Redirecting..." : "Continue with Apple"}
          </button>
        )}
      </div>

      <div className="auth__links">
        <a
          href="#"
          onClick={(e) => {
            e.preventDefault();
            onSwitch("register");
          }}
        >
          Create Account
        </a>
        <a
          href="#"
          onClick={(e) => {
            e.preventDefault();
            onSwitch("forgot");
          }}
        >
          Forgot Password?
        </a>
      </div>
    </AuthLayout>
  );
};
