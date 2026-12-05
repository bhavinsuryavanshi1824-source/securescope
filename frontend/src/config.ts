// Base URL of the FastAPI backend.
//
// Empty means "same origin": the Vite dev server proxies /api, /scans and
// /jobs to the backend (see vite.config.ts), so the browser never has to
// reach another host. Set VITE_API_BASE_URL when the API is served from a
// different origin, for example in a production build.
export const API = import.meta.env.VITE_API_BASE_URL ?? "";
