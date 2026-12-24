import { test, expect } from '@playwright/test';

test('full return restores original batch on another warehouse and survives reload', async ({ request, page }) => {
  async function create(endpoint, data) {
    const response = await request.post('/api/' + endpoint, { data });
    expect(response.status()).toBe(201);
    return response.json();
  }
  const product = await create('products', { name: 'Товар возврата' });
  const source = await create('warehouses', { name: 'Источник теста возврата' });
  const destination = await create('warehouses', { name: 'Склад теста возврата' });
  const receipt = await create('receipts', {
    warehouse_id: source.id, source_date: '2026-12-01', posting_date: '2026-12-01',
    lines: [{ product_id: product.id, quantity: 3, unit_cost_kopecks: 80000 }],
  });
  const sale = await create('sales', {
    warehouse_id: source.id, marketplace_id: 1, source_date: '2026-12-02', posting_date: '2026-12-02',
    lines: [{ product_id: product.id, quantity: 2, unit_price_kopecks: 150000 }],
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Возвраты' }).click();
  await page.getByLabel('Строка продажи').selectOption(String(sale.lines[0].id));
  await page.getByLabel('Склад возврата').selectOption(String(destination.id));
  await page.getByLabel('Исходная дата').fill('2026-12-03');
  await page.getByLabel('Дата проводки').fill('2026-12-04');
  await page.getByRole('button', { name: 'Провести возврат' }).click();
  await expect(page.getByText('Возврат проведён.')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Восстановленные партии' })).toBeVisible();
  await expect(page.getByRole('cell', { name: '№ ' + receipt.lines[0].id, exact: true }).last()).toBeVisible();
  await expect(page.getByRole('cell', { name: '+2', exact: true })).toBeVisible();
  const stock = await (await request.get('/api/stock-balances', { params: {
    warehouse_id: destination.id, as_of: '2026-12-04',
  } })).json();
  expect(stock.total_value_kopecks).toBe(160000);
  await page.reload();
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Возвраты' }).click();
  await page.getByRole('row').filter({ hasText: 'Склад теста возврата' }).getByRole('button').click();
  await expect(page.getByRole('heading', { name: 'Финансовые проводки' })).toBeVisible();
  await expect(page.getByRole('cell', { name: /-3\s000,00/ })).toBeVisible();
  await expect(page.getByLabel('Строка продажи').locator('option[value="' + sale.lines[0].id + '"]')).toHaveCount(0);
});
