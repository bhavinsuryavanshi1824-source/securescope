import React, { useState } from "react";
import { supabase } from "./supabase";

export const Register = ({ onSwitch }: { onSwitch: (view: string) => void }) => {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setMessage("");
    try {
      const { error: err } = await supabase.auth.signUp({ email, password });
      if (err) throw err;
      setMessage("Check your email for a confirmation link.");
    } catch (e:any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card" style={{ maxWidth: 400, margin: "80px auto" }}>
      <h2 style={{ marginBottom: 12, color: "var(--accent)" }}>Create Account</h2>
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
        <div style={{ marginBottom: 12 }}>
          <input
            placeholder="Password"
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            required
          />
        </div>
        {error && <p style={{ color: "var(--error)" }}>{error}</p>}
        {message && <p style={{ color: "var(--success)" }}>{message}</p>}
        <button type="submit" disabled={loading} style={{ width: "100%" }}>
          {loading ? "Creating…" : "Create Account"}
        </button>
      </form>
      <div style={{ marginTop: 12, textAlign: "center", fontSize: 13, color: "var(--muted)" }}>
        <a href="#" onClick={e=>{e.preventDefault();onSwitch('login');}} style={{ color: "var(--accent)" }}>Back to Login</a>
      </div>
    </div>
  );
};
