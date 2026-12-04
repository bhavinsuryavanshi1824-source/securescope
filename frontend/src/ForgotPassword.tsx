import { useState, type FormEvent } from "react";

import { AuthLayout } from "./components/AuthLayout";
import { errorMessage } from "./api";
import { supabase, isSupabaseConfigured, SUPABASE_SETUP_MESSAGE } from "./supabase";

export const ForgotPassword = ({ onSwitch }: { onSwitch: (view: string) => void }) => {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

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
      const { error: err } = await supabase.auth.resetPasswordForEmail(email, {
        redirectTo: `${window.location.origin}/reset-confirm`,
      });
      if (err) throw err;
      setMessage("Check your email for a reset link.");
    } catch (e: unknown) {
      setError(errorMessage(e, "Could not send the reset link. Please try again."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout
      title="Forgot Password"
      subtitle="Enter your email address and we will send you a link to choose a new password."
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
        <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={loading}>
          {loading ? "Sending…" : "Send Reset Link"}
        </button>
      </form>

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
