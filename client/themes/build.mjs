// Builds each Tailwind theme folder into wwwroot/react/themes. Bootstrap themes come from the
// WebSpark.Bootswatch package, which also holds the list of spk- classes. The .NET tests check it.
import { execFileSync } from 'node:child_process';
import { mkdirSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const output = join(here, '../../UISampleSpark.UI/wwwroot/react');
const cli = join(here, '../node_modules/@tailwindcss/cli/dist/index.mjs');

// Everything in this folder is generated. Clearing it removes files from apps that no longer exist.
rmSync(output, { recursive: true, force: true });
mkdirSync(join(output, 'themes'), { recursive: true });
for (const { name } of readdirSync(here, { withFileTypes: true }).filter(item => item.isDirectory())) {
  const css = execFileSync(process.execPath, [cli, '-i', join(here, name, 'theme.css'), '--minify'],
    { cwd: join(here, '..'), encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  if (/url\(["']?(https?:)?\/\/|@import/.test(css)) throw new Error(`${name} loads a file from another site.`);
  writeFileSync(join(output, 'themes', `${name}.css`), css);
  console.log(`${name}: ${Math.round(css.length / 1024)} KB`);
}
