import { test, expect } from '@playwright/test';

test('post expense, report period, financial drilldown and FIFO line', async ({ page, request }) => {
  async function create(endpoint, data) {
    const response = await request.post('/api/' + endpoint, { data });
    expect(response.ok()).toBeTruthy();
    return response.json();
  }
  const product = await create('products', { name: 'Товар финансового обзора' });
  const warehouse = await create('warehouses', { name: 'Склад финансового обзора' });
  const receipt = await create('receipts', { warehouse_id: warehouse.id,
    source_date: '2030-12-01', posting_date: '2030-12-01',
    lines: [{ product_id: product.id, quantity: 3, unit_cost_kopecks: 100000 }] });
  const sale = await create('sales', { warehouse_id: warehouse.id, marketplace_id: 1,
    source_date: '2030-12-06', posting_date: '2030-12-06',
    lines: [{ product_id: product.id, quantity: 1, unit_price_kopecks: 150000 }] });
  await page.goto('/');
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Продажи', exact: true }).click();
  await page.getByRole('row').filter({ hasText: 'Склад финансового обзора' }).getByRole('button').click();
  await page.getByLabel('Расход на всю строку, ₽').fill('300');
  await page.getByRole('button', { name: 'Провести расход' }).click();
  await expect(page.getByText('Расход проведён.')).toBeVisible();
  await expect(page.getByRole('row', { name: /Итого -300,00/ })).toBeVisible();
  await page.getByRole('button', { name: 'Обзор' }).click();
  await page.getByLabel('Конец периода').fill('2030-12-06');
  await page.getByLabel('Начало периода').fill('2030-12-06');
  await page.getByRole('button', { name: 'Применить период' }).click();
  await expect(page.getByRole('button', { name: /Прибыль 200,00/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Маржинальность 13,33/ })).toBeVisible();
  await page.getByRole('button', { name: /Прибыль — Товар финансового обзора/ }).click();
  await expect(page.getByRole('heading', { name: 'Детализация — Прибыль — Товар финансового обзора' })).toBeVisible();
  await expect(page.getByRole('row', { name: /Итого 200,00/ })).toBeVisible();
  await page.getByRole('row').filter({ hasText: 'Себестоимость' }).filter({ hasText: 'Товар финансового обзора' }).getByRole('button').click();
  await expect(page.getByRole('heading', { name: 'Продажа № ' + sale.id + ', строка № ' + sale.lines[0].id })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Списание по партиям (FIFO)' })).toBeVisible();
  await expect(page.getByRole('cell', { name: '№ ' + receipt.lines[0].id, exact: true }).last()).toBeVisible();
  await page.getByLabel('Конец периода').fill('2030-12-07');
  await page.getByLabel('Начало периода').fill('2030-12-07');
  await page.getByRole('button', { name: 'Применить период' }).click();
  await expect(page.getByText('Нет финансовых операций за выбранный период.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Маржинальность —' })).toBeVisible();
});
