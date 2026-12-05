import { useCallback, useEffect, useRef, useState } from "react";

import { API } from "../config";
import {
  createBackendHealthChecker,
  type BackendHealthChecker,
  type BackendHealthState,
} from "./backendHealth";

// Reports whether the backend API answers its health check.
//
// The check starts once when the app opens and runs again when the user comes
// back to the tab or window, or moves to another page, after the last answer
// has gone stale. It never polls on its own.
export function useBackendHealth() {
  const checker = useRef<BackendHealthChecker | null>(null);
  const [state, setState] = useState<BackendHealthState>("checking");

  useEffect(() => {
    const instance = createBackendHealthChecker({ baseUrl: API });
    checker.current = instance;
    // Only the state is kept: a new snapshot that reports the same state
    // (each retry publishes one) does not re-render the app.
    const unsubscribe = instance.subscribe((snapshot) => setState(snapshot.state));
    instance.start();
    return () => {
      unsubscribe();
      instance.dispose();
      checker.current = null;
    };
  }, []);

  // The backend can go to sleep while the app is in the background, so the
  // status is checked again when the user returns to the tab or window.
  useEffect(() => {
    const recheck = () => {
      if (document.visibilityState === "visible") checker.current?.refresh();
    };
    document.addEventListener("visibilitychange", recheck);
    window.addEventListener("focus", recheck);
    window.addEventListener("pageshow", recheck);
    return () => {
      document.removeEventListener("visibilitychange", recheck);
      window.removeEventListener("focus", recheck);
      window.removeEventListener("pageshow", recheck);
    };
  }, []);

  const retry = useCallback(() => checker.current?.retry(), []);
  const refresh = useCallback(() => checker.current?.refresh(), []);

  return { state, retry, refresh };
}
