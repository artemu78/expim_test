import { test, expect } from '@playwright/test';

test('close period in accounting, reject closed posting and preserve boundary on reload', async ({ request, page }) => {
  async function create(endpoint, data) {
    const response = await request.post('/api/' + endpoint, { data });
    expect(response.status()).toBe(201);
    return response.json();
  }
  // Other browser scenarios share this temporary database and post in December.
  const product = await create('products', { name: 'Товар закрытия' });
  const warehouse = await create('warehouses', { name: 'Склад закрытия' });
  const receipt = { warehouse_id: warehouse.id, source_date: '2026-10-01', posting_date: '2026-10-01',
    lines: [{ product_id: product.id, quantity: 3, unit_cost_kopecks: 80000 }] };
  await create('receipts', receipt);
  const sale = await create('sales', { warehouse_id: warehouse.id, marketplace_id: 1, source_date: '2026-10-02', posting_date: '2026-10-02',
    lines: [{ product_id: product.id, quantity: 2, unit_price_kopecks: 150000 }] });
  await page.goto('/');
  await page.getByRole('button', { name: 'Учёт' }).click();
  await expect(page.getByText('Период ещё не закрывался')).toBeVisible();
  await page.getByLabel('Дата закрытия').fill('2026-10-31');
  await page.getByRole('button', { name: 'Закрыть период' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Период успешно закрыт' })).toBeVisible();
  const rejected = await request.post('/api/receipts', { data: receipt });
  expect(rejected.status()).toBe(409);
  expect((await rejected.json()).detail).toContain('Период закрыт');
  await page.getByRole('button', { name: 'Закрыть период' }).click();
  await expect(page.getByRole('alert')).toContainText('Период закрыт');
  await page.reload();
  await page.getByRole('button', { name: 'Учёт' }).click();
  await expect(page.getByText('2026-10-31', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Исправления' }).click();
  await page.getByLabel('Исходная операция').selectOption(String(sale.id));
  await page.getByLabel('Дата проводки').fill('2026-10-31');
  await page.getByLabel('Количество 1').fill('1');
  await page.getByRole('button', { name: 'Сторнировать и исправить' }).click();
  await expect(page.getByRole('alert')).toContainText('Период закрыт');
  await page.getByLabel('Дата проводки').fill('2026-11-02');
  await page.getByRole('button', { name: 'Сторнировать и исправить' }).click();
  await expect(page.getByText('Сторно и исправление проведены.')).toBeVisible();
  expect(await (await request.get('/api/sales/' + sale.id)).json()).toEqual(sale);
});
