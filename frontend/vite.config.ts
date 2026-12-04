import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The backend the dev server forwards API calls to.
const backend = process.env.VITE_DEV_API_TARGET ?? 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    // The browser only talks to the dev server; API calls are forwarded to
    // FastAPI, so no cross-origin requests or CORS headers are involved.
    proxy: {
      '/api': backend,
      '/scans': backend,
      '/jobs': backend,
      // The backend's health check, which the app uses to tell whether the
      // API is reachable. Matched exactly, so no other path is forwarded.
      '^/health$': backend,
    },
  },
})
