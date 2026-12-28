import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { themes } from './themes';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

/** Adds an employee through the API and returns the id. */
async function addEmployee(page: Page, name: string) {
  const response = await page.request.post('/api/employee', { data: { id: 0, name, age: 30, state: 'TX', country: 'USA', department: 2, gender: 2 } });
  return (await response.json() as { id: number }).id;
}

/** The page's HTML without the parts that may differ: picker state and anti-forgery tokens. */
const markup = (page: Page) => page.evaluate(() => {
  const copy = document.body.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('[name=__RequestVerificationToken]').forEach(item => item.remove());
  copy.querySelectorAll('option[selected]').forEach(item => item.removeAttribute('selected'));
  return copy.innerHTML;
});

test.describe('without JavaScript', () => {
  test.use({ javaScriptEnabled: false });

  test('an employee can be created, changed and deleted, and the theme can be picked', async ({ page }) => {
    const name = `Garden ${Date.now()}`;
    await page.goto('/Garden');
    await page.getByLabel('Theme', { exact: true }).selectOption('sketchy');
    await button(page, 'Apply').click();
    await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', 'sketchy');
    await page.getByRole('link', { name: '+ Add employee', exact: true }).click();
    await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', 'sketchy');
    await button(page, 'Save employee').click();
    for (const error of ['Name is required.', 'Age is required.', 'State is required.', 'Country is required.', 'Choose a department.'])
      await expect(page.getByText(error, { exact: true })).toBeVisible();
    await expect(page.getByLabel('Full name', { exact: true })).toHaveAttribute('aria-describedby', 'Name-error');
    await page.getByLabel('Full name', { exact: true }).fill(name);
    await page.getByLabel('State / region', { exact: true }).fill('TX');
    await page.getByLabel('Country', { exact: true }).fill('USA');
    await page.getByLabel('Age', { exact: true }).fill('30');
    await page.getByLabel('Department', { exact: true }).selectOption('2');
    await button(page, 'Save employee').click();
    await expect(page.getByText('Employee created.', { exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Edit', exact: true }).click();
    await page.getByLabel('Age', { exact: true }).fill('44');
    await button(page, 'Save employee').click();
    await expect(page.getByText('Employee updated.', { exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Delete', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Delete employee?', exact: true })).toBeVisible();
    await button(page, 'Delete employee').click();
    await expect(page.getByText('Employee deleted.', { exact: true })).toBeVisible();
  });
});

test('deleting opens a dialog that closes with Escape and returns focus', async ({ page }) => {
  const name = `Dialog ${Date.now()}`;
  await page.goto(`/Garden/Employees/Details/${await addEmployee(page, name)}`);
  const link = page.getByRole('link', { name: 'Delete', exact: true });
  await link.click();
  await expect(page.getByRole('dialog', { name: 'Delete employee?' })).toContainText(name);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(link).toBeFocused();
  await link.click();
  await button(page, 'Delete employee').click();
  await expect(page.getByText('Employee deleted.', { exact: true })).toBeVisible();
  await expect(page).toHaveURL(/\/Garden\/Employees$/);
});

test('picking a theme keeps typed text and carries over to React', async ({ page }) => {
  await page.goto('/Garden/Employees/Create?theme=brite');
  await page.getByLabel('Full name', { exact: true }).fill('Half typed');
  for (const theme of ['make-bold-tailwind', 'sketchy']) {
    await page.getByLabel('Theme', { exact: true }).selectOption(theme);
    await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', theme);
    await expect(page.locator('link[data-theme]')).toHaveCount(1);
  }
  await expect(page.getByLabel('Full name', { exact: true })).toHaveValue('Half typed');
  await button(page, 'Dark mode').click();
  await page.goto('/react/');
  await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', 'sketchy');
  await expect(button(page, 'Light mode')).toBeVisible();
});

test('every theme gets the same accessible HTML, in contract classes, on small screens too', async ({ page }) => {
  test.setTimeout(90_000);
  const contract = await (await page.request.get('/_content/WebSpark.Bootswatch/themes/spk-contract.json')).json() as { classes: Record<string, string[]> };
  const allowed = new Set(Object.values(contract.classes).flat());
  const id = await addEmployee(page, 'Aa Garden Markup');
  // The list changes while other tests run, so its rows are compared by the class check only.
  const pages = ['', '/Create', `/Edit/${id}`, `/Details/${id}`, `/Delete/${id}`, '/Details/999999'];
  const first: string[] = [];
  for (const theme of themes) {
    for (const [index, path] of pages.entries()) {
      const where = `${theme} ${path || 'list'}`;
      await page.goto(`/Garden/Employees${path}?theme=${theme}`);
      if (path === '/Create') await button(page, 'Save employee').click();
      await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', theme);
      const used = await page.evaluate(() => [...document.body.querySelectorAll('[class]')].flatMap(item => [...item.classList]));
      expect([...new Set(used)].filter(name => !allowed.has(name)), where).toEqual([]);
      if (path) {
        first[index] ??= await markup(page);
        expect(await markup(page), where).toBe(first[index]);
      }
      for (const mode of ['light', 'dark']) {
        await page.evaluate(value => document.documentElement.setAttribute('data-bs-theme', value), mode);
        await page.evaluate(() => Promise.all(document.getAnimations().map(item => item.finished.catch(() => undefined))));
        const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
        expect(result.violations.map(item => `${item.id}: ${item.nodes.map(node => node.html).join(' ')}`), `${where} ${mode}`).toEqual([]);
        if (index < 4) await page.screenshot({ path: `test-results/shots/garden-${theme}-${index}-${mode}.png`, fullPage: true });
      }
      await page.setViewportSize({ width: 360, height: 800 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), where).toBeLessThanOrEqual(0);
      if (index < 2) await page.screenshot({ path: `test-results/shots/garden-${theme}-${index}-small.png`, fullPage: true });
      await page.setViewportSize({ width: 1280, height: 720 });
    }
  }
  await page.request.delete(`/api/employee/${id}`);
});
