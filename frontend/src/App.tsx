import { Suspense, lazy, useCallback, useState } from "react";

import { LoaderCircle } from "lucide-react";

import { AuthProvider } from "./AuthContext";
import { useAuth } from "./auth-context";
import { OAuthCallback, ResetPassword } from "./AuthRoutes";
import { Backdrop } from "./components/Backdrop";
import { ForgotPassword } from "./ForgotPassword";
import { Login } from "./Login";
import { Register } from "./Register";

// The workspace (shell, pages, charts, animation code) is only downloaded
// once the user is signed in.
const Workspace = lazy(() => import("./Workspace"));

function WorkspaceFallback() {
  return (
    <div className="auth" role="status">
      <div className="auth__status">
        <div className="auth__spinner" aria-hidden="true">
          <LoaderCircle className="spin" />
        </div>
        <p>Loading your workspace…</p>
      </div>
    </div>
  );
}

function RootApp() {
  const { token, loading } = useAuth();
  const [authView, setAuthView] = useState<"login" | "register" | "forgot">("login");
  const [path, setPath] = useState(
    () => window.location.pathname.replace(/\/+$/, "") || "/",
  );

  const navigate = useCallback((to: string) => {
    window.history.replaceState({}, "", to);
    setPath(to);
  }, []);
  const goHome = useCallback(() => navigate("/"), [navigate]);

  // The addresses Supabase returns to after an external sign-in or a
  // password-reset email. Both replace the address with "/" when they are done.
  if (path === "/oauth/callback") return <OAuthCallback onDone={goHome} />;
  if (path === "/reset-confirm") return <ResetPassword onDone={goHome} />;

  if (loading) {
    return (
      <div className="auth" role="status">
        <div className="auth__status">
          <div className="auth__spinner" aria-hidden="true">
            <LoaderCircle className="spin" />
          </div>
          <p>Loading…</p>
        </div>
      </div>
    );
  }

  if (!token) {
    switch (authView) {
      case "register":
        return <Register onSwitch={setAuthView as (v: string) => void} />;
      case "forgot":
        return <ForgotPassword onSwitch={setAuthView as (v: string) => void} />;
      default:
        return <Login onSwitch={setAuthView as (v: string) => void} />;
    }
  }

  return (
    <Suspense fallback={<WorkspaceFallback />}>
      <Workspace />
    </Suspense>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Backdrop />
      <RootApp />
    </AuthProvider>
  );
}
