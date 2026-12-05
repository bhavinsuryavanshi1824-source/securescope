import { useAuth } from "./auth-context";

export const Header = () => {
  const { user, logout } = useAuth();
  return (
    <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "12px 20px", borderBottom: `1px solid var(--border)`, background: "var(--bg-panel)" }}>
      <h1 style={{ margin: 0, color: "var(--accent)", fontSize: 20 }}>SecureScope AI</h1>
      {user && (
        <div style={{ color: "var(--muted)", fontSize: 13 }}>
          {user.email || user.id}
          <button onClick={logout} style={{ marginLeft: 12, background: "transparent", border: "none", color: "var(--error)" }}>Logout</button>
        </div>
      )}
    </header>
  );
};
