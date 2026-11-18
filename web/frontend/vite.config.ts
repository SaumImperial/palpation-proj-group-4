import { resolve } from "path";
import { defineConfig } from "vite";

// In development (npm run dev) API calls are passed on to the Python server.
export default defineConfig({
  build: { rollupOptions: { input: { main: resolve(__dirname, "index.html") } } },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
  // own CSS settings, so the Next.js site's Tailwind setup in the folder above is not picked up
  css: { postcss: {} },
});
