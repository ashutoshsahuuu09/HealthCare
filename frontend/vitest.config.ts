import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

/**
 * Separate config so `vite build` and `vitest` can evolve independently.
 * jsdom gives us a DOM; API calls are mocked per test file.
 */
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    restoreMocks: true,
    clearMocks: true,
  },
})
