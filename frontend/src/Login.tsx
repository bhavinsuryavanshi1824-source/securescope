import React, { useState } from "react";
import { supabase } from "./supabase";
import { useAuth } from "./AuthContext";

export const Login = ({ onSwitch }: { onSwitch: (view: string) => void }) => {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setMessage("");
    try {
      await login(email, password);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleApple = async () => {
    setLoading(true);
    setError("");
    try {
      const { error } = await supabase.auth.signInWithOAuth({
        provider: "apple",
        options: { redirectTo: `${window.location.origin}/oauth/callback` },
      });
      if (error) throw new Error(error.message);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };
  const handleGoogle = async () => {
    setLoading(true);
    setError("");
    try {
      const { error } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: `${window.location.origin}/oauth/callback` },
      });
      if (error) throw new Error(error.message);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card" style={{ maxWidth: 400, margin: "80px auto" }}>
      <h2 style={{ marginBottom: 12, color: "var(--accent)" }}>SecureScope Login</h2>
      <form onSubmit={handleSubmit}>
        <div style={{ marginBottom: 12 }}>
          <input
            placeholder="Email"
            type="email"
            value={email}
            onChange={e => setEmail(e.target.value)}
            required
          />
        </div>
        <div style={{ marginBottom: 12, position: "relative" }}>
          <input
            placeholder="Password"
            type={showPassword ? "text" : "password"}
            value={password}
            onChange={e => setPassword(e.target.value)}
            required
          />
          <button
            type="button"
            onClick={() => setShowPassword(v => !v)}
            style={{
              position: "absolute",
              right: 8,
              top: 8,
              background: "transparent",
              border: "none",
              color: "var(--muted)",
            }}
          >
            {showPassword ? "Hide" : "Show"}
          </button>
        </div>
        {error && <p style={{ color: "var(--error)" }}>{error}</p>}
        {message && <p style={{ color: "var(--success)" }}>{message}</p>}
        <button type="submit" disabled={loading} style={{ width: "100%" }}>
          {loading ? "Logging in…" : "Login"}
        </button>
      </form>
      <div style={{ marginTop: 16, textAlign: "center" }}>
        <button onClick={handleGoogle} disabled={loading} style={{ width: "100%", background: "#4285F4", border: "none" }}>
          {loading ? "Redirecting..." : "Continue with Google"}
        </button>
      </div>
      <div style={{ marginTop: 8, textAlign: "center" }}>
        <button onClick={handleApple} disabled={loading} style={{ width: "100%", background: "#000", border: "none", color: "#fff" }}>
          {loading ? "Redirecting..." : "Continue with Apple"}
        </button>
      </div>
      <div style={{ marginTop: 12, fontSize: 13, color: "var(--muted)", textAlign: "center" }}>
        <a href="#" onClick={e => { e.preventDefault(); onSwitch("register"); }} style={{ color: "var(--accent)", marginRight: 8 }}>
          Create Account
        </a>
        <a href="#" onClick={e => { e.preventDefault(); onSwitch("forgot"); }} style={{ color: "var(--accent)" }}>
          Forgot Password?
        </a>
      </div>
    </div>
  );
};
