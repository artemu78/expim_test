import { test, expect } from '@playwright/test';

async function selectPeriod(page, from, to) {
  await page.getByRole('button', { name: 'Обзор' }).click();
  // Apply the period after setting both date bounds.
  await page.getByLabel('Начало периода').fill(from);
  await page.getByLabel('Конец периода').fill(to);
  await page.getByRole('button', { name: 'Применить период' }).click();
}

async function expectTotals(page, values) {
  for (const [label, amount] of Object.entries(values)) {
    await expect(page.getByRole('button', { name: new RegExp('^' + label + ' ' + amount + ',00') })).toBeVisible();
  }
}

const december = {
  Выручка: '6\\s900', Себестоимость: '4\\s000', 'Прочие расходы': '1\\s290',
  Прибыль: '1\\s610', 'Стоимость запасов': '2\\s800',
};

test('control example overview, group totals, period and FIFO drilldown', async ({ page }) => {
  await page.goto('/');
  await selectPeriod(page, '2026-12-01', '2026-12-31');
  await expectTotals(page, december);
  await expect(page.getByRole('row', { name: /Итого 6\s900,00 ₽ 4\s000,00 ₽ 1\s290,00 ₽ 1\s610,00 ₽$/ })).toHaveCount(2);
  for (const [group, profit] of [['Товар А', '850'], ['Товар Б', '760'], ['Ozon', '1\\s410'], ['Wildberries', '200']]) {
    await expect(page.getByRole('button', { name: 'Прибыль — ' + group, exact: true })).toHaveText(new RegExp(profit + ',00'));
  }
  await page.getByRole('button', { name: /^Себестоимость 4\s000,00/ }).click();
  await expect(page.getByRole('row', { name: /Итого -4\s000,00 ₽/ })).toBeVisible();
  await page.getByRole('row').filter({ hasText: '2026-12-05' }).filter({ hasText: 'Себестоимость' }).getByRole('button').click();
  await expect(page.getByRole('heading', { name: 'Списание по партиям (FIFO)' })).toBeVisible();
  const fifo = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Списание по партиям (FIFO)' }) });
  await expect(fifo.locator('tbody tr')).toHaveCount(2);
  await expect(fifo.getByRole('row', { name: /Итого 2 1\s800,00 ₽/ })).toBeVisible();
  await expect(fifo.getByRole('cell', { name: '800,00 ₽', exact: true })).toBeVisible();
  await expect(fifo.getByRole('cell', { name: /1\s000,00 ₽/ })).toBeVisible();
  await selectPeriod(page, '2026-12-06', '2026-12-06');
  await expectTotals(page, { Выручка: '1\\s500', Себестоимость: '1\\s000', 'Прочие расходы': '300', Прибыль: '200', 'Стоимость запасов': '4\\s000' });
  await expect(page.getByRole('row', { name: /Итого 1\s500,00 ₽ 1\s000,00 ₽ 300,00 ₽ 200,00 ₽$/ })).toHaveCount(2);

  const reports = [
    ['Выручка', '1 500,00', 1], ['Себестоимость', '-1 000,00', 1],
    ['Прочие расходы', '-300,00', 3], ['Комиссия', '-150,00', 1],
    ['Логистика', '-50,00', 1], ['Реклама', '-100,00', 1],
    ['Прибыль', '200,00', 5], ['Маржинальность', '200,00', 5],
    ['Стоимость запасов', '4 000,00', 2],
  ];
  for (const [label, amount, count] of reports) {
    const metric = page.locator('.metric-grid').getByRole('button', { name: new RegExp('^' + label + ' ') });
    await metric.press('Enter');
    const heading = page.getByRole('heading', { name: 'Детализация — ' + label, exact: true });
    await expect(heading).toBeFocused();
    await expect(heading).toBeInViewport();
    const report = page.locator('section').filter({ has: heading });
    await expect(report.locator('tbody tr')).toHaveCount(count);
    await expect(report.locator('tfoot')).toContainText(amount + ' ₽');
    if (label === 'Маржинальность') await expect(report).toContainText('13,33 %');
    await report.getByRole('button', { name: 'Закрыть' }).click();
    await expect(metric).toBeFocused();
  }
});

test('switching directly between sales in the cost report shows the selected FIFO allocations', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  await selectPeriod(page, '2026-12-01', '2026-12-31');
  await page.getByRole('button', { name: /^Себестоимость 4\s000,00/ }).click();
  await page.getByRole('button', { name: '№ 1', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Продажа № 1, строка № 1' })).toBeVisible();
  await page.getByRole('button', { name: '№ 2', exact: true }).click();
  expect(errors).toEqual([]);
  await expect(page.getByRole('heading', { name: 'Продажа № 2, строка № 2' })).toBeVisible();
  await expect(page.getByRole('row', { name: /Итого 1 1\s000,00 ₽/ })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Обзор' })).toBeVisible();
});

test('new receipt and sale persist after reloading the application', async ({ page, request }) => {
  const product = (await (await request.get('/api/products')).json()).find(row => row.name === 'Товар А');
  const warehouse = (await (await request.get('/api/warehouses')).json())[0];
  await page.goto('/');
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByLabel('Склад приёмки').selectOption(String(warehouse.id));
  await page.getByLabel('Исходная дата').fill('2027-01-02');
  await page.getByLabel('Дата проводки').fill('2027-01-02');
  await page.getByLabel('Товар 1').selectOption(String(product.id));
  await page.getByLabel('Количество 1').fill('2');
  await page.getByLabel('Цена закупки, ₽ 1').fill('1100');
  await page.getByRole('button', { name: 'Провести поступление' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Поступление проведено' })).toBeVisible();
  await page.getByRole('button', { name: 'Продажи', exact: true }).click();
  await page.getByLabel('Склад продажи').selectOption(String(warehouse.id));
  await page.getByLabel('Площадка').selectOption({ label: 'Ozon' });
  await page.getByLabel('Исходная дата').fill('2027-01-03');
  await page.getByLabel('Дата проводки').fill('2027-01-03');
  await page.getByLabel('Товар 1').selectOption(String(product.id));
  await page.getByLabel('Количество 1').fill('2');
  await page.getByLabel('Цена продажи, ₽ 1').fill('1500');
  await page.getByRole('button', { name: 'Провести продажу' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Продажа проведена' })).toBeVisible();
  await page.reload();
  await selectPeriod(page, '2027-01-01', '2027-01-31');
  await expectTotals(page, { Выручка: '3\\s000', Себестоимость: '2\\s100', Прибыль: '900', 'Стоимость запасов': '2\\s900' });
});

test('insufficient stock leaves documents and finance unchanged', async ({ page, request }) => {
  const product = (await (await request.get('/api/products')).json()).find(row => row.name === 'Товар Б');
  const warehouse = (await (await request.get('/api/warehouses')).json())[0];
  const paths = ['sales', 'financial-operations', 'financial-report?date_from=2026-12-01&date_to=2026-12-31'];
  async function snapshot() {
    return Promise.all(paths.map(async path => (await request.get('/api/' + path)).json()));
  }
  const before = await snapshot();
  await page.goto('/');
  await page.getByRole('button', { name: 'Операции' }).click();
  await page.getByRole('button', { name: 'Продажи', exact: true }).click();
  await page.getByLabel('Склад продажи').selectOption(String(warehouse.id));
  await page.getByLabel('Площадка').selectOption({ label: 'Ozon' });
  await page.getByLabel('Исходная дата').fill('2026-12-08');
  await page.getByLabel('Дата проводки').fill('2026-12-08');
  await page.getByLabel('Товар 1').selectOption(String(product.id));
  await page.getByLabel('Количество 1').fill('4');
  await page.getByLabel('Цена продажи, ₽ 1').fill('1200');
  await page.getByRole('button', { name: 'Провести продажу' }).click();
  await expect(page.getByRole('alert')).toContainText('Недостаточно товара');
  expect(await snapshot()).toEqual(before);
  await selectPeriod(page, '2026-12-01', '2026-12-31');
  await expectTotals(page, december);
});
