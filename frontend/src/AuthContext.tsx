import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase, SUPABASE_SETUP_MESSAGE } from "./supabase";
import { setTokenReplacement, UNAUTHORIZED_EVENT } from "./api";
import { AuthContext, type User } from "./auth-context";

// The context and the useAuth hook live in ./auth-context so that this file
// only exports a component.

// A string field of a Supabase metadata object, or undefined when it is
// missing or is not a string.
function textOf(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() ? value : undefined;
}

// An avatar address is only used when it is an https URL, so a provider
// cannot make the app load an image over an insecure connection.
function httpsUrl(value: unknown): string | undefined {
  const text = textOf(value);
  return text && text.startsWith("https://") ? text : undefined;
}

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [session, setSession] = useState<Session | null>(null);
  // True until the stored session has been read, so the login page is not
  // shown to a user who is already signed in. Without a Supabase client there
  // is no session to wait for.
  const [loading, setLoading] = useState(() => supabase !== null);
  // Set when the user signs out, and cleared when they sign in again.
  const signingOut = useRef(false);

  // The Supabase client restores the session it stored and refreshes the
  // access token before it expires. Every change arrives here: the session
  // found on load, a sign-in, a refreshed token and a sign-out.
  useEffect(() => {
    const client = supabase;
    if (!client) return;
    const {
      data: { subscription },
    } = client.auth.onAuthStateChange((_event, next) => {
      if (signingOut.current) {
        // The user asked to sign out. A refresh the client had already
        // started can still finish and store its result; that must not sign
        // the user back in, now or after a reload.
        if (next) void client.auth.signOut({ scope: "local" }).catch(() => undefined);
        return;
      }
      setSession(next);
      setLoading(false);
    });
    return () => subscription.unsubscribe();
  }, []);

  // Signs out on this device and on the server. The screen changes at once;
  // the request to revoke the session follows.
  const endSession = () => {
    const client = supabase;
    signingOut.current = true;
    setSession(null);
    if (!client) return;
    void client.auth
      .signOut()
      // If the server could not be reached, drop the stored session anyway so
      // that a reload does not sign the user back in.
      .then(({ error }) => (error ? client.auth.signOut({ scope: "local" }) : undefined))
      .catch(() => undefined);
  };

  // The backend answered 401 even after a replacement token was tried, so the
  // session cannot be used any more: sign out rather than leave the user on a
  // page where every request fails.
  useEffect(() => {
    const onUnauthorized = () => endSession();
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  // Lets the API client replace a token the backend refused. If the client
  // already holds a newer token it is used; otherwise Supabase is asked for a
  // new one, which fails when the session was revoked.
  useEffect(() => {
    const client = supabase;
    if (!client) return;
    setTokenReplacement(async (refused) => {
      const { data } = await client.auth.getSession();
      const current = data.session?.access_token ?? null;
      if (current && current !== refused) return current;
      const refreshed = await client.auth.refreshSession();
      return refreshed.data.session?.access_token ?? null;
    });
    return () => setTokenReplacement(null);
  }, []);

  const login = async (email: string, password: string) => {
    if (!supabase) throw new Error(SUPABASE_SETUP_MESSAGE);
    signingOut.current = false;
    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw new Error(error.message);
    if (!data.session?.access_token) throw new Error("Login succeeded but no access token returned");
    setSession(data.session);
  };

  const token = session?.access_token ?? null;
  const sessionUser = session?.user;
  const user: User | null = sessionUser
    ? {
        id: sessionUser.id,
        email: sessionUser.email ?? undefined,
        createdAt: sessionUser.created_at ?? undefined,
        lastSignInAt: sessionUser.last_sign_in_at ?? undefined,
        emailConfirmedAt: sessionUser.email_confirmed_at ?? undefined,
        provider: textOf(sessionUser.app_metadata?.provider),
        fullName: textOf(sessionUser.user_metadata?.full_name),
        avatarUrl: httpsUrl(sessionUser.user_metadata?.avatar_url),
      }
    : null;

  return (
    <AuthContext.Provider value={{ user, token, loading, login, logout: endSession }}>
      {children}
    </AuthContext.Provider>
  );
};
