import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { themes } from './themes';

// Every theme must pass the same tests.
for (const design of themes) {
  const address = `/react/?theme=${design}`;
  test.describe(design, () => {
    test.beforeEach(async ({ page }) => {
      await page.goto(address);
      await expect(page.getByRole('button', { name: '+ Add employee', exact: true })).toBeEnabled();
    });

    test('creates, edits, and deletes through the .NET service', async ({ page }) => {
      const apiRequests: string[] = [];
      page.on('request', request => {
        if (['fetch', 'xhr'].includes(request.resourceType())) apiRequests.push(request.url());
      });
      const name = `React ${design} ${Date.now()}`;
      await page.getByLabel('Search directory', { exact: true }).fill(name);
      await page.getByRole('button', { name: '+ Add employee', exact: true }).click();
      const editor = page.getByRole('dialog', { name: 'Add employee', exact: true });
      await editor.getByRole('button', { name: 'Save employee', exact: true }).click();
      await expect(editor.getByText('Name is required.', { exact: true })).toBeVisible();
      await editor.getByLabel('Full name', { exact: true }).fill(name);
      await editor.getByLabel('State / region', { exact: true }).fill('TX');
      await editor.getByLabel('Country', { exact: true }).fill('USA');
      await editor.getByLabel('Age', { exact: true }).fill('30');
      await editor.getByLabel('Department', { exact: true }).selectOption('2');
      await editor.getByRole('button', { name: 'Save employee', exact: true }).click();
      await expect(page.getByText('Employee created.', { exact: true })).toBeVisible();
      await page.getByRole('button', { name: `Edit ${name}`, exact: true }).click();
      const edit = page.getByRole('dialog', { name: 'Edit employee', exact: true });
      await edit.getByLabel('Full name', { exact: true }).fill(`${name} updated`);
      await edit.getByRole('button', { name: 'Save employee', exact: true }).click();
      await expect(page.getByText('Employee updated.', { exact: true })).toBeVisible();
      await page.getByRole('button', { name: `Delete ${name} updated`, exact: true }).click();
      await page.getByRole('dialog').getByRole('button', { name: 'Delete employee', exact: true }).click();
      await expect(page.getByText('Employee deleted.', { exact: true })).toBeVisible();
      await expect(page.getByText('No employees match your search.', { exact: true })).toBeVisible();
      expect(apiRequests.length).toBeGreaterThanOrEqual(3);
      expect(apiRequests.every(url => new URL(url).origin === 'http://127.0.0.1:5080' && new URL(url).pathname.startsWith('/api/'))).toBe(true);
    });

    test('filters, paginates, switches themes, and supports a mobile viewport', async ({ page }) => {
      await page.getByRole('button', { name: 'Next', exact: true }).click();
      await expect(page.getByText(/Page 2 of/)).toBeVisible();
      await page.getByLabel('Department filter', { exact: true }).selectOption('2');
      await expect(page.getByText(/Page 1 of/)).toBeVisible();
      await page.getByLabel('Search directory', { exact: true }).fill('no-such-employee-xyz');
      await expect(page.getByText('No employees match your search.', { exact: true })).toBeVisible();
      await page.getByLabel('Search directory', { exact: true }).fill('');
      await page.getByLabel('Department filter', { exact: true }).selectOption('');
      await page.getByRole('button', { name: 'Dark mode', exact: true }).click();
      await expect(page.getByRole('button', { name: 'Light mode', exact: true })).toBeVisible();
      await page.reload();
      await expect(page.getByRole('button', { name: 'Light mode', exact: true })).toBeVisible();
      await page.getByRole('button', { name: 'Light mode', exact: true }).click();
      await page.setViewportSize({ width: 1440, height: 1080 });
      await page.screenshot({ path: `test-results/${design}-desktop.png`, fullPage: true });
      await page.setViewportSize({ width: 390, height: 844 });
      await expect(page.getByRole('heading', { name: 'Employee directory', exact: true })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await page.screenshot({ path: `test-results/${design}-mobile.png`, fullPage: true });
    });

    test('creates, edits, and deletes departments through .NET', async ({ page }) => {
      await page.getByRole('button', { name: 'Manage departments', exact: true }).click();
      const manager = page.getByRole('dialog', { name: 'Manage departments', exact: true });
      await manager.getByRole('button', { name: 'Save department', exact: true }).click();
      await expect(manager.getByRole('alert')).toContainText('name is required');
      const name = `Team ${design} ${Date.now()}`;
      await manager.getByLabel('Department name', { exact: true }).fill(name);
      await manager.getByLabel('Description', { exact: true }).fill('Shared .NET department');
      await manager.getByRole('button', { name: 'Save department', exact: true }).click();
      await expect(manager.getByText('Department saved.', { exact: true })).toBeVisible();
      await manager.getByRole('button', { name: `Edit department ${name}`, exact: true }).click();
      await manager.getByLabel('Department name', { exact: true }).fill(`${name} updated`);
      await manager.getByRole('button', { name: 'Save department', exact: true }).click();
      await manager.getByRole('button', { name: `Delete department ${name} updated`, exact: true }).click();
      await manager.getByRole('button', { name: 'Confirm delete department', exact: true }).click();
      await expect(manager.getByText('Department deleted.', { exact: true })).toBeVisible();
      await expect(manager.getByRole('button', { name: `Edit department ${name} updated`, exact: true })).toHaveCount(0);
    });

    test('meets automated accessibility checks in both themes and the editors', async ({ page }) => {
      const scan = async () => {
        // Some themes animate even with reduced motion. Measure the final colors, not ones in between.
        await page.evaluate(() => Promise.all(document.getAnimations().map(item => item.finished.catch(() => undefined))));
        return new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
      };
      expect((await scan()).violations).toEqual([]);
      await page.getByRole('button', { name: 'Dark mode', exact: true }).click();
      expect((await scan()).violations).toEqual([]);
      await page.getByRole('button', { name: '+ Add employee', exact: true }).click();
      expect((await scan()).violations).toEqual([]);
      await page.keyboard.press('Escape');
      await page.getByRole('button', { name: 'Manage departments', exact: true }).click();
      expect((await scan()).violations).toEqual([]);
    });

    test('keeps keyboard dialog behavior and handles integration failure locally', async ({ page }) => {
      const add = page.getByRole('button', { name: '+ Add employee', exact: true });
      await add.click();
      await expect(page.getByRole('dialog')).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(page.getByRole('dialog')).toHaveCount(0);
      await expect(add).toBeFocused();
      await page.route('**/api/integrations/joke', route => route.fulfill({
        status: 502, contentType: 'application/problem+json', body: JSON.stringify({ title: 'Integration unavailable' }),
      }));
      await page.getByRole('button', { name: 'Load programming joke', exact: true }).click();
      await expect(page.getByRole('alert')).toContainText('The service is unavailable.');
    });
  });
}

test('every theme reads the same .NET employee data', async ({ page, request }) => {
  // Use an employee that no other test changes.
  const name = `Every Theme ${Date.now()}`;
  const response = await request.post('/api/employee', { data: { id: 0, name, age: 30, state: 'TX', country: 'USA', department: 2, gender: 2 } });
  const { id } = await response.json() as { id: number };
  for (const theme of themes) {
    await page.goto(`/react/?theme=${theme}`);
    await page.getByLabel('Search directory', { exact: true }).fill(name);
    await expect(page.getByRole('button', { name: `Edit ${name}`, exact: true })).toBeVisible();
  }
  await request.delete(`/api/employee/${id}`);
});

test('directory API failures are recoverable without a page reload', async ({ page }) => {
  await page.route('**/api/employee?**', route => route.abort());
  await page.goto('/react/');
  await expect(page.getByRole('alert')).toContainText('Unable to reach the service.');
  await page.unroute('**/api/employee?**');
  await page.getByRole('button', { name: 'Try again', exact: true }).click();
  await expect(page.getByRole('button', { name: '+ Add employee', exact: true })).toBeEnabled();
  await expect(page.getByRole('alert')).toHaveCount(0);
});
