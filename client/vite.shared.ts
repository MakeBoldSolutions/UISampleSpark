import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwind from '@tailwindcss/vite';

/** Creates an isolated document build with the .NET application as its only API destination. */
export function createDemoConfig(design: 'bootstrap' | 'tailwind', configUrl: string) {
  return defineConfig({
    root: fileURLToPath(new URL('.', configUrl)),
    base: `/react/${design}/`,
    plugins: [react(), ...(design === 'tailwind' ? [tailwind()] : [])],
    build: {
      outDir: fileURLToPath(new URL(`../UISampleSpark.UI/wwwroot/react/${design}`, import.meta.url)),
      emptyOutDir: true,
    },
    server: {
      port: design === 'bootstrap' ? 5173 : 5174,
      strictPort: true,
      proxy: {
        '/api': {
          target: process.env.DOTNET_API_URL ?? 'http://localhost:5080',
          changeOrigin: true,
        },
      },
    },
  });
}
