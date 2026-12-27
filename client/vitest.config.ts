import { defineConfig } from 'vitest/config';
export default defineConfig({
  test: {
    environment: 'jsdom',
    include: ['packages/**/*.test.{ts,tsx}'],
    coverage: {
      provider: 'v8', include: ['packages/**/src/**/*.{ts,tsx}'],
      exclude: ['**/*.test.*', '**/index.ts'],
      thresholds: { lines: 75, branches: 65, functions: 75, statements: 75 },
    },
  },
});
