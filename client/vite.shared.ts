import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwind from '@tailwindcss/vite';

/** Creates an isolated document build with the .NET application as its only API destination. */
export function createDemoConfig(design: 'bootstrap' | 'tailwind' | 'directory', configUrl: string) {
  return defineConfig({
    root: fileURLToPath(new URL('.', configUrl)),
    base: `/react/${design}/`,
    plugins: [react(), ...(design === 'tailwind' ? [tailwind()] : [])],
    build: {
      outDir: fileURLToPath(new URL(`../UISampleSpark.UI/wwwroot/react/${design}`, import.meta.url)),
      emptyOutDir: true,
    },
    server: {
      port: { bootstrap: 5173, tailwind: 5174, directory: 5175 }[design],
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
