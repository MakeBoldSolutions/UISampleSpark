// Builds the trial themes into wwwroot/react/themes and checks each one against contract.json.
// In phase 2 the Bootstrap half moves to the WebSpark.Bootswatch package.
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import postcss from 'postcss';
import * as sass from 'sass';
import { generate } from './bootstrap/generate.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const modules = join(here, '../node_modules');
const output = join(here, '../../UISampleSpark.UI/wwwroot/react/themes');
const structure = readFileSync(join(here, 'bootstrap/structure.css'), 'utf8');
const contract = JSON.parse(readFileSync(join(here, 'contract.json'), 'utf8'));
const compress = css => sass.compileString(css, { syntax: 'css', style: 'compressed' }).css;
const fontFace = (family, weight, url) => `@font-face{font-family:"${family}";font-weight:${weight};font-display:swap;src:url("${url}")}`;
const packaged = '/_content/WebSpark.Bootswatch/themes/fonts';

function makeBold() {
  const folder = join(here, 'bootstrap/make-bold');
  return sass.compileString('@import "variables"; @import "bootstrap/scss/bootstrap"; @import "bootswatch";', {
    url: pathToFileURL(join(folder, 'entry.scss')), loadPaths: [folder, modules], quietDeps: true, silenceDeprecations: ['import'],
  }).css;
}

function tailwind(name) {
  return execFileSync(process.execPath, [join(modules, '@tailwindcss/cli/dist/index.mjs'), '-i', join(here, 'tailwind', name, 'theme.css'), '--minify'],
    { cwd: join(here, '..'), encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
}

const themes = {
  sketchy: () => compress(generate(readFileSync(join(modules, 'bootswatch/dist/sketchy/bootstrap.min.css'), 'utf8'), {
    structure,
    fonts: fontFace('Neucha', 400, `${packaged}/neucha/neucha-latin-400-normal.woff2`)
      + fontFace('Cabin Sketch', 400, `${packaged}/cabin-sketch/cabin-sketch-latin-400-normal.woff2`),
  })),
  'make-bold-bootstrap': () => compress(generate(makeBold(), {
    structure,
    fonts: fontFace('Inter Tight', '100 900', '/fonts/InterTight-VariableFont_wght.ttf')
      + fontFace('Be Vietnam Pro', 700, '/fonts/BeVietnamPro-Bold.ttf'),
  })),
  'make-bold-tailwind': () => tailwind('make-bold'),
};

/** Lists the contract tokens and classes that a stylesheet does not define. */
function missing(css) {
  const found = new Set();
  postcss.parse(css).walk(node => {
    if (node.type === 'decl' && node.prop.startsWith('--spk-')) found.add(node.prop);
    if (node.type === 'rule') for (const [name] of node.selector.matchAll(/\.spk-[a-z-]+/g)) found.add(name);
  });
  return [...contract.tokens.map(token => `--spk-${token}`), ...Object.values(contract.classes).flat().map(name => `.${name}`)]
    .filter(name => !found.has(name));
}

rmSync(output, { recursive: true, force: true });
mkdirSync(output, { recursive: true });
for (const [name, build] of Object.entries(themes)) {
  const css = build();
  const gaps = missing(css);
  if (gaps.length) throw new Error(`${name} does not define: ${gaps.join(', ')}`);
  if (/url\(["']?(https?:)?\/\/|@import/.test(css)) throw new Error(`${name} loads a file from another site.`);
  writeFileSync(join(output, `${name}.css`), css);
  console.log(`${name}: ${Math.round(css.length / 1024)} KB`);
}
