import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev server proxies /api to FastAPI so the browser only ever talks to one
// origin (no CORS pre-flight during development, no hardcoded host in the app).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
  },
})
