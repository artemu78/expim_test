import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Receipts, Stock } from './Inventory';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const products = [{ id: 1, name: 'А' }, { id: 2, name: 'Б' }];
const warehouses = [{ id: 1, name: 'Склад' }];
const success = (data) => ({ ok: true, json: async () => data });

test('multi-line receipt submits exact kopecks, preserves failed form, and shows saved document', async () => {
  let payload;
  let attempt = 0;
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    if (url === '/api/products') return success(products);
    if (url === '/api/warehouses') return success(warehouses);
    if (options.method === 'POST') {
      payload = JSON.parse(options.body);
      if (++attempt === 1) return { ok: false, json: async () => ({ detail: 'Склад не найден.' }) };
      return success({ ...payload, id: 1, lines: payload.lines.map((line, index) => ({ ...line, id: index + 1 })) });
    }
    return success([]);
  }));
  const user = userEvent.setup();
  render(<Receipts />);
  await user.selectOptions(await screen.findByLabelText('Склад приёмки'), '1');
  await user.selectOptions(screen.getByLabelText('Товар 1'), '1');
  await user.type(screen.getByLabelText('Цена закупки, ₽ 1'), '800.01');
  await user.click(screen.getByRole('button', { name: 'Добавить строку' }));
  await user.selectOptions(screen.getByLabelText('Товар 2'), '2');
  await user.clear(screen.getByLabelText('Количество 2'));
  await user.type(screen.getByLabelText('Количество 2'), '5');
  await user.type(screen.getByLabelText('Цена закупки, ₽ 2'), '600');
  await user.click(screen.getByRole('button', { name: 'Провести поступление' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Склад не найден');
  expect(screen.getByLabelText('Цена закупки, ₽ 1').value).toBe('800.01');
  await user.click(screen.getByRole('button', { name: 'Провести поступление' }));
  expect(await screen.findByRole('heading', { name: 'Поступление № 1' })).toBeTruthy();
  expect(payload.lines).toEqual([
    { product_id: 1, quantity: 1, unit_cost_kopecks: 80001 },
    { product_id: 2, quantity: 5, unit_cost_kopecks: 60000 },
  ]);
});

test('stock displays empty result for a historical date', async () => {
  const request = vi.fn(async (url) => {
    if (url === '/api/products') return success(products);
    if (url === '/api/warehouses') return success(warehouses);
    return success({ total_value_kopecks: 0, products: [] });
  });
  vi.stubGlobal('fetch', request);
  render(<Stock />);
  expect(await screen.findByText('На выбранную дату остатков нет.')).toBeTruthy();
  expect(request.mock.calls.some(([url]) => url.includes('stock-balances?warehouse_id=1&as_of='))).toBe(true);
});
