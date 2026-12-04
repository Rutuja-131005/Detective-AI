import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./frontend/src/tests/setup.ts'],
    include: ['frontend/src/tests/**/*.test.{ts,tsx}'],
  },
});
