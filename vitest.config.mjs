import { defineConfig } from "vitest/config";

// Unit tests for the frontend helpers in app/lib (pure TypeScript, no browser needed).
export default defineConfig({
  test: { include: ["app/**/*.test.ts"], environment: "node" },
});
