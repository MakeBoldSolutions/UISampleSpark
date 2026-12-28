import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { themes } from './themes';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

/** Adds an employee through the API and returns the id. */
async function addEmployee(page: Page, name: string) {
  const response = await page.request.post('/api/employee', { data: { id: 0, name, age: 30, state: 'TX', country: 'USA', department: 2, gender: 2 } });
  return (await response.json() as { id: number }).id;
}

/** Adds an empty department through the API and returns the id. */
async function addDepartment(page: Page, name: string) {
  const response = await page.request.post('/api/department', { data: { name, description: name } });
  return (await response.json() as { id: number }).id;
}

/** The page's HTML without the parts that may differ: picker state and anti-forgery tokens. */
const markup = (page: Page) => page.evaluate(() => {
  const copy = document.body.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('[name=__RequestVerificationToken]').forEach(item => item.remove());
  // Other tests add departments while this runs.
  copy.querySelector('#Department')?.replaceChildren();
  copy.querySelectorAll('option[selected]').forEach(item => item.removeAttribute('selected'));
  return copy.innerHTML;
});

test.describe('without JavaScript', () => {
  test.use({ javaScriptEnabled: false });

  test('themes follow the system setting', async ({ page }) => {
    for (const theme of themes) {
      const colors: string[] = [];
      for (const colorScheme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme });
        await page.goto(`/Garden?theme=${theme}`);
        colors.push(await page.locator('body').evaluate(body => getComputedStyle(body).backgroundColor));
      }
      const [light, dark] = colors.map(color => Number(/\d+/.exec(color)![0]));
      expect(light, theme).toBeGreaterThan(200);
      expect(dark, theme).toBeLessThan(60);
    }
  });

  test('an employee can be created, changed and deleted, and the theme can be picked', async ({ page }) => {
    const name = `Garden ${Date.now()}`;
    await page.goto('/Garden');
    await page.getByLabel('Theme', { exact: true }).selectOption('sketchy');
    await button(page, 'Apply').click();
    await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', 'sketchy');
    await page.getByRole('link', { name: 'Employees', exact: true }).click();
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
  for (const theme of ['make-bold-cards', 'sketchy']) {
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

test('a theme page switches to its theme', async ({ page }) => {
  await page.goto('/Garden');
  await page.getByRole('link', { name: 'Themes', exact: true }).click();
  await page.getByRole('link', { name: 'Brite', exact: true }).click();
  await expect(page.getByRole('link', { name: 'View on GitHub', exact: true })).toHaveAttribute('href', /thomaspark\/bootswatch/);
  await page.getByRole('link', { name: 'Use this theme', exact: true }).click();
  await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', 'brite');
  await expect(page.getByRole('heading', { name: 'Employees by department', exact: true })).toBeVisible();
});

/** Every garden screen. `live` marks those that list data which other tests change, so their markup is not compared. */
const screens: { name: string; path: string; live?: boolean }[] = [
  { name: 'dashboard', path: '', live: true },
  { name: 'employees', path: '/Employees', live: true },
  { name: 'employee-create', path: '/Employees/Create' },
  { name: 'employee-edit', path: '/Employees/Edit/{employee}' },
  { name: 'employee', path: '/Employees/Details/{employee}' },
  { name: 'employee-delete', path: '/Employees/Delete/{employee}' },
  { name: 'employee-missing', path: '/Employees/Details/999999' },
  { name: 'departments', path: '/Departments', live: true },
  { name: 'department', path: '/Departments/Details/{department}' },
  { name: 'department-missing', path: '/Departments/Details/999999' },
  { name: 'themes', path: '/Themes' },
  { name: 'theme-bootstrap', path: '/Themes/sketchy' },
  { name: 'theme-tailwind', path: '/Themes/make-bold-cards' },
  { name: 'theme-missing', path: '/Themes/none' },
];

test.describe('every theme gets the same accessible HTML, in contract classes, on small screens too', () => {
  test.describe.configure({ mode: 'parallel' });
  // Names without spaces must wrap instead of making the page wider than the screen.
  const long = 'x'.repeat(70);

  for (const screen of screens) test(screen.name, async ({ page }) => {
    test.setTimeout(60_000);
    const contract = await (await page.request.get('/_content/WebSpark.Bootswatch/themes/spk-contract.json')).json() as { classes: Record<string, string[]> };
    const allowed = new Set(Object.values(contract.classes).flat());
    const employee = await addEmployee(page, `Zz${long}`);
    // A new department shows up in every department field, so add one only where it is needed.
    const department = screen.path.includes('{department}') ? await addDepartment(page, `Dept${long}`) : 0;
    const path = screen.path.replace('{employee}', `${employee}`).replace('{department}', `${department}`);
    let first: string | undefined;
    for (const theme of themes) {
      await page.goto(`/Garden${path}?theme=${theme}`);
      if (screen.name === 'employee-create') await button(page, 'Save employee').click();
      await expect(page.locator('#spk-theme')).toHaveAttribute('data-theme', theme);
      const used = await page.evaluate(() => [...document.body.querySelectorAll('[class]')].flatMap(item => [...item.classList]));
      expect([...new Set(used)].filter(name => !allowed.has(name)), theme).toEqual([]);
      if (!screen.live) {
        first ??= await markup(page);
        expect(await markup(page), theme).toBe(first);
      }
      for (const mode of ['light', 'dark']) {
        await page.evaluate(value => document.documentElement.setAttribute('data-bs-theme', value), mode);
        await page.evaluate(() => Promise.all(document.getAnimations().map(item => item.finished.catch(() => undefined))));
        const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
        expect(result.violations.map(item => `${item.id}: ${item.nodes.map(node => node.html).join(' ')}`), `${theme} ${mode}`).toEqual([]);
        await page.screenshot({ path: `test-results/shots/garden-${screen.name}-${theme}-${mode}.png`, fullPage: true });
      }
      await page.setViewportSize({ width: 360, height: 800 });
      await page.screenshot({ path: `test-results/shots/garden-${screen.name}-${theme}-small.png`, fullPage: true });
      expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${theme} overflow`).toBeLessThanOrEqual(0);
      await page.setViewportSize({ width: 1280, height: 720 });
    }
    await page.request.delete(`/api/employee/${employee}`);
    if (department) await page.request.delete(`/api/department/${department}`);
  });
});
