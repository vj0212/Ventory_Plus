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

test('manager selects a live forecast and compares matched ordering plans', async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto('/inventory');
  const live = page.getByLabel('Live forecast model for this store');
  await expect(live).toBeEnabled({ timeout: 150_000 });
  await live.selectOption('calendar');
  await expect(page.getByText(/Calendar quantiles use past consumption/)).toBeVisible({ timeout: 30_000 });
  await live.selectOption('poisson');
  await expect(page.getByText(/Poisson regression predicts hourly orders/)).toBeVisible();
  await live.selectOption('lightgbm');
  await expect(live).toHaveValue('lightgbm');

  await page.goto('/planner');
  const days = page.getByTestId('planner-days');
  await days.selectOption('1');
  await page.getByLabel('Demand used for simulated reorders').selectOption('p90');
  await page.getByTestId('btn-run-whatif').click();
  const comparison = page.getByTestId('model-comparison');
  await expect(comparison).toBeVisible({ timeout: 60_000 });
  await expect(comparison.locator('.recharts-bar')).toHaveCount(2);
  await expect(comparison.getByRole('rowheader')).toHaveCount(3);
  await page.getByLabel('Comparison metric').selectOption('stockout_hours');
  await page.getByLabel('Model for the detailed results below').selectOption('poisson');
  await expect(page.getByTestId('whatif-waste')).toBeVisible();
  await days.selectOption('2');
  await expect(comparison).toHaveCount(0);
});
