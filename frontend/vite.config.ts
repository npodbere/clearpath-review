import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// In development, Vite serves the UI and forwards /api to FastAPI.
// In production, FastAPI serves the built UI itself, so it's one service and one URL.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/tests/setup.ts'],
  },
})
