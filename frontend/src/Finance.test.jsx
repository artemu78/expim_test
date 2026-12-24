import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen, fireEvent } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Finance, { Expenses } from './Finance';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const success = (data) => ({ ok: true, json: async () => data });
const empty = {
  totals: { revenue_kopecks: 0, cost_kopecks: 0, expenses_kopecks: 0, commission_kopecks: 0,
    logistics_kopecks: 0, advertising_kopecks: 0, profit_kopecks: 0, margin_percent: null },
  stock_value_kopecks: 280000, by_product: [], by_marketplace: [], operations: [], stock_batches: [],
};

test('overview shows loading, no operations, margin, period filters and API error', async () => {
  let resolveInitial;
  const initial = new Promise((resolve) => { resolveInitial = resolve; });
  const fetcher = vi.fn().mockReturnValueOnce(initial).mockResolvedValueOnce(success({
    ...empty,
    totals: { ...empty.totals, revenue_kopecks: 150000, profit_kopecks: 20000, margin_percent: 13.33333 },
    operations: [{ id: 8, operation_type: 'revenue', posting_date: '2026-12-06',
      product_name: 'А', marketplace_name: 'WB', amount_kopecks: 150000, sale_line_id: 7, sale_id: 3 }],
  })).mockResolvedValueOnce({ ok: false, json: async () => ({ detail: 'Ошибка отчёта' }) });
  vi.stubGlobal('fetch', fetcher);
  const user = userEvent.setup();
  render(<Finance />);
  expect(screen.getByRole('status').textContent).toContain('Загрузка');
  resolveInitial(success(empty));
  expect(await screen.findByText('Нет финансовых операций за выбранный период.')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Маржинальность —' })).toBeTruthy();
  expect(screen.getByRole('button', { name: /Стоимость запасов 2\s800,00/ })).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Начало периода'), { target: { value: '2026-12-06' } });
  fireEvent.change(screen.getByLabelText('Конец периода'), { target: { value: '2026-12-06' } });
  await user.click(screen.getByRole('button', { name: 'Применить период' }));
  expect(await screen.findByRole('button', { name: /Прибыль 200,00/ })).toBeTruthy();
  expect(fetcher.mock.calls[1][0]).toBe('/api/financial-report?date_from=2026-12-06&date_to=2026-12-06');
  expect(screen.getByRole('button', { name: /Маржинальность 13,33/ })).toBeTruthy();
  await user.click(screen.getByRole('button', { name: /Выручка 1\s500,00/ }));
  expect(screen.getByRole('heading', { name: 'Детализация — Выручка' })).toBeTruthy();
  expect(screen.getByText('№ 8')).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Применить период' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Ошибка отчёта');
});

test('expenses post total amount to selected sale line and display signed amount', async () => {
  const operation = { id: 2, operation_type: 'advertising', source_date: '2026-12-05',
    posting_date: '2026-12-05', sale_line_id: 9, amount_kopecks: -15001 };
  const fetcher = vi.fn().mockResolvedValueOnce(success([])).mockResolvedValueOnce(success([])).mockResolvedValueOnce(success(operation));
  vi.stubGlobal('fetch', fetcher);
  const user = userEvent.setup();
  render(<Expenses sale={{ source_date: '2026-12-05', posting_date: '2026-12-05',
    lines: [{ id: 8, product_id: 1 }, { id: 9, product_id: 2 }] }} products={[{ id: 1, name: 'А' }, { id: 2, name: 'Б' }]} />);
  await screen.findByText('Расходов по строке пока нет.');
  await user.selectOptions(screen.getByLabelText('Строка для расхода'), '9');
  await user.selectOptions(screen.getByLabelText('Вид расхода'), 'advertising');
  await user.type(screen.getByLabelText('Расход на всю строку, ₽'), '150.01');
  await user.click(screen.getByRole('button', { name: 'Провести расход' }));
  expect(await screen.findByText('Расход проведён.')).toBeTruthy();
  expect(screen.getByRole('row', { name: /Итого -150,01/ })).toBeTruthy();
  expect(JSON.parse(fetcher.mock.calls[2][1].body)).toEqual({ operation_type: 'advertising',
    source_date: '2026-12-05', posting_date: '2026-12-05', sale_line_id: 9, amount_kopecks: 15001 });
});
