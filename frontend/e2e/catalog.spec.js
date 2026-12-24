import { test, expect } from '@playwright/test';

test('catalog creation and reload through the real API', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Обзор', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Справочники' }).click();
  const suffix = Date.now();
  const product = 'Товар ' + suffix;
  const warehouse = 'Склад ' + suffix;
  await page.getByLabel('Название товара').fill(product);
  await page.locator('section').filter({ has: page.getByRole('heading', { name: 'Товары' }) })
    .getByRole('button', { name: 'Добавить', exact: true }).click();
  await expect(page.getByRole('cell', { name: product })).toBeVisible();

  await page.getByLabel('Название склада').fill(warehouse);
  await page.locator('section').filter({ has: page.getByRole('heading', { name: 'Склады' }) })
    .getByRole('button', { name: 'Добавить', exact: true }).click();
  await expect(page.getByRole('cell', { name: warehouse })).toBeVisible();

  await page.getByLabel('Товар', { exact: true }).selectOption({ label: product });
  for (const market of ['Ozon', 'Wildberries']) {
    await page.getByLabel('Площадка').selectOption({ label: market });
    await page.getByLabel('Внешний идентификатор').fill(market + suffix);
    await page.getByRole('button', { name: 'Добавить соответствие' }).click();
    await expect(page.getByRole('cell', { name: market + suffix })).toBeVisible();
  }
  await page.getByLabel('Внешний идентификатор').fill('duplicate');
  await page.getByRole('button', { name: 'Добавить соответствие' }).click();
  await expect(page.getByRole('alert')).toContainText('У товара уже есть соответствие');
  await page.reload();
  await page.getByRole('button', { name: 'Справочники' }).click();
  await expect(page.getByRole('table').first().getByRole('cell', { name: product })).toBeVisible();
  await expect(page.getByRole('cell', { name: warehouse })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Ozon' + suffix })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Wildberries' + suffix })).toBeVisible();
});
