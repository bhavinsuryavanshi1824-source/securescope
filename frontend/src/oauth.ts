import { supabase, isProviderEnabled, SUPABASE_SETUP_MESSAGE } from "./supabase";

// The address the provider returns to after its consent screen. It is built
// from the origin the app is open on, so it is right on localhost and on any
// other development host without a code change. Each origin has to be allowed
// in Supabase Dashboard -> Authentication -> URL Configuration.
export const OAUTH_CALLBACK_PATH = "/oauth/callback";

export function oauthRedirectTo(): string {
  return `${window.location.origin}${OAUTH_CALLBACK_PATH}`;
}

export type OAuthStart = { error: string | null };

// Starts the browser-based sign-in. On success the browser leaves this page
// for the provider, so there is nothing left to show; an error is returned
// only when the flow could not be started.
async function beginGoogleSignIn(): Promise<OAuthStart> {
  if (!supabase) return { error: SUPABASE_SETUP_MESSAGE };
  try {
    // A provider that is switched off makes Supabase answer the browser with
    // a raw error instead of the consent screen. Checking first keeps the
    // user on the form with a message they can act on.
    if ((await isProviderEnabled("google")) === false) {
      return {
        error:
          "Google sign-in is not enabled for this Supabase project yet. " +
          "Sign in with your email and password, or enable the Google provider in the Supabase dashboard.",
      };
    }
    // Supabase creates the account the first time a Google user signs in, so
    // sign-in and sign-up are the same call.
    const { data, error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: oauthRedirectTo() },
    });
    if (error) return { error: error.message };
    if (!data?.url) return { error: "Google sign-in could not be started. Please try again." };
    return { error: null };
  } catch (e) {
    return {
      error: e instanceof Error && e.message ? e.message : "Google sign-in could not be started.",
    };
  }
}

let inFlight: Promise<OAuthStart> | null = null;

// A second click while the first request is still running joins it instead of
// starting a second redirect.
export function startGoogleSignIn(): Promise<OAuthStart> {
  if (!inFlight) {
    inFlight = beginGoogleSignIn().finally(() => {
      inFlight = null;
    });
  }
  return inFlight;
}
