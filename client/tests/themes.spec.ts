import { expect, test, type Page } from '@playwright/test';
import { themes } from './themes';

const ready = (page: Page) => expect(page.getByRole('button', { name: '+ Add employee', exact: true })).toBeEnabled();
const markup = (page: Page) => page.evaluate(() => document.getElementById('root')!.innerHTML);
const applied = (page: Page) => page.evaluate(() => document.getElementById('spk-theme')!.dataset.theme);

// Other tests add employees while this runs, so give this page fixed data.
async function freezeData(page: Page) {
  const people = await (await page.request.get('/api/employee?PageNumber=1&PageSize=12')).text();
  await page.route('**/api/employee?**', route => route.fulfill({ contentType: 'application/json', body: people }));
  const departments = await (await page.request.get('/api/department')).text();
  await page.route('**/api/department**', route => route.fulfill({ contentType: 'application/json', body: departments }));
}

test('every theme gets the same HTML, using only contract classes', async ({ page }) => {
  const contract = await (await page.request.get('/_content/WebSpark.Bootswatch/themes/spk-contract.json')).json() as { classes: Record<string, string[]> };
  const allowed = new Set(Object.values(contract.classes).flat());
  await freezeData(page);
  const pages: string[] = [];
  for (const theme of themes) {
    await page.goto(`/react/?theme=${theme}`);
    await ready(page);
    pages.push(await markup(page));
    const parts = [await page.evaluate(() => [...document.querySelectorAll('#root [class]')].flatMap(item => [...item.classList]))];
    for (const name of ['+ Add employee', 'Manage departments']) {
      await page.getByRole('button', { name, exact: true }).click();
      pages.push(await markup(page));
      parts.push(await page.evaluate(() => [...document.querySelectorAll('#root [class]')].flatMap(item => [...item.classList])));
      await page.keyboard.press('Escape');
    }
    expect([...new Set(parts.flat())].filter(name => !allowed.has(name))).toEqual([]);
    expect(await page.locator('#root [style]').count()).toBe(0);
  }
  for (let first = 3; first < pages.length; first += 3) expect(pages.slice(first, first + 3)).toEqual(pages.slice(0, 3));
});

test('the picker offers every theme, and each shows keyboard focus', async ({ page }) => {
  await page.goto('/react/');
  await ready(page);
  const offered = await page.getByLabel('Theme', { exact: true }).locator('option').evaluateAll(items => items.map(item => (item as HTMLOptionElement).value));
  expect(offered).toEqual(themes);
  for (const theme of themes) {
    await page.goto(`/react/?theme=${theme}`);
    await ready(page);
    for (const control of [page.getByLabel('Search directory', { exact: true }), page.getByLabel('Department filter', { exact: true }), page.getByRole('button', { name: 'Refresh', exact: true })]) {
      await control.focus();
      await page.keyboard.press('Shift+Tab');
      await page.keyboard.press('Tab');
      await expect(control).toBeFocused();
      const outline = await control.evaluate(item => ({ style: getComputedStyle(item).outlineStyle, width: parseFloat(getComputedStyle(item).outlineWidth) }));
      expect(outline.style, theme).not.toBe('none');
      expect(outline.width, theme).toBeGreaterThanOrEqual(2);
    }
  }
});

test('switching themes keeps the page state, and the choice survives a reload', async ({ page }) => {
  const outside: string[] = [];
  page.on('request', request => { if (/^https?:/.test(request.url()) && new URL(request.url()).origin !== 'http://127.0.0.1:5080') outside.push(request.url()); });
  const missing: string[] = [];
  page.on('response', response => { if (response.status() >= 400) missing.push(response.url()); });
  await page.goto('/react/');
  await ready(page);
  await page.getByLabel('Search directory', { exact: true }).fill('a');
  let documents = 0;
  page.on('request', request => { if (request.isNavigationRequest()) documents++; });
  for (const theme of [...themes.slice(1), 'make-bold', 'sketchy']) {
    await page.getByLabel('Theme', { exact: true }).selectOption(theme);
    await expect.poll(() => applied(page)).toBe(theme);
    await expect(page.locator('link[data-theme]')).toHaveCount(1);
    await expect(page.getByLabel('Search directory', { exact: true })).toHaveValue('a');
  }
  expect(documents).toBe(0);
  await page.reload();
  await ready(page);
  expect(await applied(page)).toBe('sketchy');
  await expect(page.getByLabel('Theme', { exact: true })).toHaveValue('sketchy');
  await page.evaluate(() => document.fonts.ready);
  expect(outside).toEqual([]);
  expect(missing).toEqual([]);
});

test('Sketchy keeps its hand-drawn look', async ({ page }) => {
  await page.goto('/react/?theme=sketchy');
  await ready(page);
  const style = await page.evaluate(async () => {
    await document.fonts.ready;
    const read = (selector: string) => getComputedStyle(document.querySelector(selector)!);
    return {
      button: read('.spk-btn--primary').borderTopLeftRadius,
      card: read('.spk-card').borderTopLeftRadius,
      input: read('.spk-input').borderTopLeftRadius,
      heading: read('h1').fontFamily,
      loaded: [...document.fonts].filter(font => font.status === 'loaded').map(font => font.family.replaceAll('"', '')),
    };
  });
  expect(style.button).toBe('255px 25px');
  expect(style.card).toBe('5px 25px');
  expect(style.input).not.toBe('6px');
  expect(style.heading).toContain('Cabin Sketch');
  expect(style.loaded).toEqual(expect.arrayContaining(['Neucha', 'Cabin Sketch']));
});

for (const theme of themes) {
  test(`${theme} fits small screens, keeps table roles and shows the theme`, async ({ page }) => {
    await freezeData(page);
    await page.goto(`/react/?theme=${theme}`);
    await ready(page);
    for (const width of [360, 768, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${width}px`).toBeLessThanOrEqual(0);
      await page.screenshot({ path: `test-results/shots/${theme}-${width}.png`, fullPage: true });
    }
    await expect(page.getByRole('columnheader')).toHaveCount(5);
    expect(await page.getByRole('rowheader').count()).toBeGreaterThan(0);
    await page.getByRole('button', { name: 'Dark mode', exact: true }).click();
    await page.screenshot({ path: `test-results/shots/${theme}-dark.png`, fullPage: true });
    await page.getByRole('button', { name: '+ Add employee', exact: true }).click();
    await page.getByRole('button', { name: 'Save employee', exact: true }).click();
    await page.screenshot({ path: `test-results/shots/${theme}-dialog.png` });
  });
}
