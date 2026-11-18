import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

// Set VITE_PROXY_TARGET (e.g. http://localhost:8001) together with an empty
// VITE_API_URL to have the dev server proxy API calls same-origin. Useful when
// the backend's CORS list does not include this dev server's port.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const target = env.VITE_PROXY_TARGET;
  const proxy = target ? Object.fromEntries(['/sessions', '/health'].map((p) => [p, { target, changeOrigin: true }])) : undefined;
  return {
    plugins: [react()],
    server: { port: 5173, proxy },
    test: {
      environment: 'node',
      include: ['src/**/*.test.{js,jsx}'],
    },
  };
});
