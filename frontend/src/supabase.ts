import { createClient } from '@supabase/supabase-js';

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

export const isSupabaseConfigured = Boolean(supabaseUrl && supabaseAnonKey);

export const SUPABASE_SETUP_MESSAGE =
  'Supabase is not configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env, then restart the dev server.';

// The client is only created when it is configured, so a missing .env shows
// the message above instead of a blank page.
//
// The client is the single place the session lives: it keeps the session in
// localStorage so it survives a reload, refreshes the access token before it
// expires, and picks up the session a confirmation, OAuth or password-reset
// link leaves in the address. Only the anon key is used here; the service role
// key must never reach the browser.
export const supabase = isSupabaseConfigured
  ? createClient(supabaseUrl, supabaseAnonKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
        // The authorization code flow with PKCE: what comes back from an
        // OAuth provider or a password-reset email is a short-lived code that
        // is only useful with a verifier this browser holds, never a token in
        // the address.
        flowType: "pkce",
      },
    })
  : null;

// Whether an external sign-in provider is switched on for the project. The
// settings are public, so the anon key is enough to read them. Returns null
// when the answer cannot be read, so a caller can carry on instead of
// blocking the sign-in.
export async function isProviderEnabled(provider: "google"): Promise<boolean | null> {
  if (!supabaseUrl || !supabaseAnonKey) return null;
  try {
    const base = supabaseUrl.replace(/\/+$/, "");
    const response = await fetch(`${base}/auth/v1/settings`, {
      headers: { apikey: supabaseAnonKey },
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) return null;
    const settings = (await response.json()) as { external?: Record<string, unknown> };
    const enabled = settings?.external?.[provider];
    return typeof enabled === "boolean" ? enabled : null;
  } catch {
    return null;
  }
}
