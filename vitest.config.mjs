import { defineConfig } from 'vitest/config';

// Unit tests for the plain-JS helpers in app/lib (no DOM needed).
export default defineConfig({
  test: {
    environment: 'node',
    include: ['app/**/*.test.{js,jsx}'],
  },
});
