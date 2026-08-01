import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// The app always calls /api relatively. In development Vite proxies that to Django; in the
// Docker image nginx does the same. One code path, and no CORS configuration anywhere.
const proxy = {
  '/api': {
    target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000',
    changeOrigin: true,
  },
};

export default defineConfig({
  plugins: [react()],
  server: { port: Number(process.env.PORT ?? 5173), proxy },
  preview: { port: Number(process.env.PORT ?? 5173), proxy },
});
