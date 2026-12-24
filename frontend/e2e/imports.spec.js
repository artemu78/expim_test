import { test, expect } from '@playwright/test';

test('mock Ozon import fails visibly then retries, repeats and traces accounting', async ({ request, page }) => {
  async function create(endpoint, data) {
    const response = await request.post('/api/' + endpoint, { data });
    expect(response.status()).toBe(201);
    return response.json();
  }
  const product = await create('products', { name: 'Товар импорта' });
  const warehouse = await create('warehouses', { name: 'Склад импорта' });
  await create('receipts', { warehouse_id: warehouse.id, source_date: '2026-12-01', posting_date: '2026-12-01',
    lines: [{ product_id: product.id, quantity: 3, unit_cost_kopecks: 80000 }] });
  await page.goto('/');
  await page.getByRole('button', { name: 'Учёт' }).click();
  await expect(page.getByRole('button', { name: 'Запустить импорт' })).toBeEnabled();
  const payload = { operation_date: '2026-12-05', warehouse_id: warehouse.id, sku: 'E2E-OZ', quantity: 1,
    price_kopecks: 150000, commission_kopecks: 20000 };
  await page.getByLabel('Имитационный ответ JSON').fill(JSON.stringify(payload));
  await page.getByLabel('Внешний ID операции').fill('E2E-import');
  await page.getByRole('button', { name: 'Запустить импорт' }).click();
  const row = page.getByRole('row').filter({ hasText: 'E2E-import' });
  await expect(row).toContainText('Нет соответствия товара');
  await create('product-marketplace-mappings', { product_id: product.id, marketplace_id: 1, external_product_id: 'E2E-OZ' });
  await row.getByRole('button', { name: /Повторить/ }).click();
  await expect(row).toContainText('Проведено');
  await expect(page.getByRole('heading', { name: /Продажа №/ })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Складские движения' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Финансовые проводки' })).toBeVisible();
  await page.getByRole('button', { name: 'Запустить импорт' }).click();
  await expect(row).toHaveCount(1);
  await expect(page.getByRole('button', { name: 'Запустить импорт' })).toBeEnabled();
  const versions = await (await request.get('/api/imports')).json();
  expect(versions.filter(version => version.external_operation_id === 'E2E-import')).toHaveLength(1);
});
