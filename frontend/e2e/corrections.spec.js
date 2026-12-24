import { test, expect } from '@playwright/test';

test('sale correction is atomic, creates history and survives reload', async ({ request, page }) => {
  async function create(endpoint, data) {
    const response = await request.post('/api/' + endpoint, { data });
    expect(response.status()).toBe(201);
    return response.json();
  }
  const product = await create('products', { name: 'Товар исправления' });
  const warehouse = await create('warehouses', { name: 'Склад исправления' });
  await create('receipts', { warehouse_id: warehouse.id, source_date: '2026-12-01', posting_date: '2026-12-01',
    lines: [{ product_id: product.id, quantity: 3, unit_cost_kopecks: 80000 }] });
  const sale = await create('sales', { warehouse_id: warehouse.id, marketplace_id: 1, source_date: '2026-12-02', posting_date: '2026-12-02',
    lines: [{ product_id: product.id, quantity: 2, unit_price_kopecks: 150000 }] });
  await page.goto('/');
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Исправления' }).click();
  await page.getByLabel('Исходная операция').selectOption(String(sale.id));
  await page.getByLabel('Дата проводки').fill('2026-12-05');
  await page.getByLabel('Количество 1').fill('4');
  await page.getByRole('button', { name: 'Сторнировать и исправить' }).click();
  await expect(page.getByRole('alert')).toContainText('Недостаточно товара');
  await page.getByLabel('Количество 1').fill('1');
  await page.getByRole('button', { name: 'Сторнировать и исправить' }).click();
  await expect(page.getByText('Сторно и исправление проведены.')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Сторно финансовых проводок' })).toBeVisible();
  const stock = await (await request.get('/api/stock-balances', { params: { warehouse_id: warehouse.id, as_of: '2026-12-05' } })).json();
  expect(stock.total_value_kopecks).toBe(160000);
  expect(await (await request.get('/api/sales/' + sale.id)).json()).toEqual(sale);
  const corrections = await (await request.get('/api/corrections')).json();
  const correction = corrections.find(c => c.kind === 'sales' && c.original_id === sale.id);
  await page.reload();
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Исправления' }).click();
  await page.getByRole('button', { name: 'Исправление № ' + correction.id, exact: true }).click();
  await expect(page.getByText('Исходная запись № ' + sale.id + ' → исправленная запись № ' + correction.replacement_id, { exact: false })).toBeVisible();
});
