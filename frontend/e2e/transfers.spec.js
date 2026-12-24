import { test, expect } from '@playwright/test';

test('transfer and reversal show paired movements and both stock balances', async ({ request, page }) => {
  const product = await (await request.post('/api/products', { data: { name: 'Товар перемещения' } })).json();
  const source = await (await request.post('/api/warehouses', { data: { name: 'Источник теста перемещения' } })).json();
  const destination = await (await request.post('/api/warehouses', { data: { name: 'Назначение теста перемещения' } })).json();
  const receipt = await request.post('/api/receipts', { data: {
    warehouse_id: source.id, posting_date: '2026-12-01', source_date: '2026-12-01',
    lines: [{ product_id: product.id, quantity: 3, unit_cost_kopecks: 100000 }],
  } });
  expect(receipt.status()).toBe(201);
  await page.goto('/');
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Перемещения' }).click();
  await page.getByLabel('Склад-источник').selectOption(String(source.id));
  await page.getByLabel('Склад назначения').selectOption(String(destination.id));
  await page.getByLabel('Дата проводки').fill('2026-12-02');
  await page.getByLabel('Товар 1').selectOption(String(product.id));
  await page.getByLabel('Количество 1').fill('4');
  await page.getByRole('button', { name: 'Провести перемещение' }).click();
  await expect(page.getByRole('alert')).toContainText('Недостаточно товара');
  await page.getByLabel('Количество 1').fill('2');
  await page.getByRole('button', { name: 'Провести перемещение' }).click();
  await expect(page.getByRole('heading', { name: 'Движения перемещения' })).toBeVisible();
  await expect(page.getByRole('cell', { name: '-2', exact: true })).toBeVisible();
  await expect(page.getByRole('cell', { name: '+2', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: /Источник теста перемещения · 1\s000,00/ })).toBeVisible();
  await expect(page.getByRole('heading', { name: /Назначение теста перемещения · 2\s000,00/ })).toBeVisible();
  await page.getByLabel('Дата сторно').fill('2026-12-03');
  await page.getByRole('button', { name: 'Сторнировать перемещение' }).click();
  await expect(page.getByRole('heading', { name: 'Движения сторно' })).toBeVisible();
  await expect(page.getByRole('heading', { name: /Источник теста перемещения · 3\s000,00/ })).toBeVisible();
  await expect(page.getByRole('heading', { name: /Назначение теста перемещения · 0,00/ })).toBeVisible();
  await page.reload();
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Перемещения' }).click();
  await expect(page.getByRole('cell', { name: 'Сторнировано' })).toBeVisible();
});
