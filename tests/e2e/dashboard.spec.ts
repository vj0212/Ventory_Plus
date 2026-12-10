import { expect, test } from '@playwright/test';

test('manager switches stores and inspects an airport menu decision', async ({ page, request }) => {
  test.setTimeout(180_000);
  await expect.poll(async () => {
    try {
      const response = await request.get('/api/health', { timeout: 3000 });
      return response.ok() && (await response.json()).booted;
    } catch {
      return false;
    }
  }, { timeout: 150_000, intervals: [1000] }).toBe(true);

  await page.goto('/', { waitUntil: 'domcontentloaded' });
  const store = page.getByRole('combobox', { name: 'Store' });
  await expect(store).toHaveValue('downtown');
  await store.selectOption('airport');
  await page.getByTestId('main-nav').getByRole('link', { name: 'Digital Menu', exact: true }).click();

  // The airport sells the truffle wagyu burger; Downtown Loop does not.
  const card = page.getByTestId('menu-item-truffle_wagyu');
  await expect(card).toBeVisible();
  const reason = card.getByTestId('menu-item-logic-truffle_wagyu');
  await expect(reason.locator('p')).toHaveText(/\S/);
  await page.getByTestId('toggle-algorithm-overlay').getByRole('checkbox').click();
  await expect(reason).toHaveCount(0);
  await page.getByTestId('toggle-algorithm-overlay').getByRole('checkbox').click();
  await expect(reason).toBeVisible();
});
