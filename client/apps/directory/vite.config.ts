import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

const server = process.env.DOTNET_API_URL ?? 'http://localhost:5080';

/** The .NET app adds the theme to the page. Under the Vite dev server, copy it from the running .NET app. */
const devTheme: Plugin = {
  name: 'spk-dev-theme',
  apply: 'serve',
  async transformIndexHtml(html) {
    const page = await (await fetch(`${server}/react/`)).text();
    const theme = page.match(/<link id="spk-theme"[^>]*>\s*<script id="spk-themes"[\s\S]*?<\/script>/)?.[0];
    if (!theme) throw new Error(`No theme found at ${server}/react/. Start the .NET app first.`);
    return html.replace('<!--spk-theme-->', theme);
  },
};

export default defineConfig({
  root: fileURLToPath(new URL('.', import.meta.url)),
  base: '/react/directory/',
  plugins: [react(), devTheme],
  build: {
    outDir: fileURLToPath(new URL('../../../UISampleSpark.UI/wwwroot/react/directory', import.meta.url)),
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: Object.fromEntries(['/api', '/_content', '/react/themes', '/fonts', '/images']
      .map(path => [path, { target: server, changeOrigin: true }])),
  },
});
