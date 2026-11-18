import { resolve } from "path";
import { defineConfig } from "vite";

// Two pages: index.html = full edition, team.html = features 1-4 only.
// In development (npm run dev) API calls are passed on to the Python server.
export default defineConfig({
  build: { rollupOptions: { input: { full: resolve(__dirname, "index.html"), team: resolve(__dirname, "team.html") } } },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
});
