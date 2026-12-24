import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Sales from './Sales';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('sale form submits marketplace, exact amounts and multiple lines; shows failure and saved allocations', async () => {
  let payload;
  let attempt = 0;
  const success = (data) => ({ ok: true, json: async () => data });
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    if (url === '/api/products') return success([{ id: 1, name: 'А' }, { id: 2, name: 'Б' }]);
    if (url === '/api/warehouses') return success([{ id: 1, name: 'Склад' }]);
    if (url === '/api/marketplaces') return success([{ id: 1, name: 'Ozon' }]);
    if (options.method === 'POST') {
      payload = JSON.parse(options.body);
      if (++attempt === 1) return { ok: false, json: async () => ({ detail: 'Недостаточно товара.' }) };
      return success({ ...payload, id: 1, revenue_kopecks: 350001, cost_kopecks: 240000,
        lines: payload.lines.map((line, index) => ({ ...line, id: index + 1,
          revenue_kopecks: line.quantity * line.unit_price_kopecks, cost_kopecks: 120000,
          allocations: [{ id: index + 1, batch_id: index + 7, quantity: line.quantity, cost_kopecks: 120000 }],
        })),
      });
    }
    return success([]);
  }));
  const user = userEvent.setup();
  render(<Sales />);
  await user.selectOptions(await screen.findByLabelText('Склад продажи'), '1');
  await user.selectOptions(screen.getByLabelText('Площадка'), '1');
  await user.selectOptions(screen.getByLabelText('Товар 1'), '1');
  await user.clear(screen.getByLabelText('Количество 1'));
  await user.type(screen.getByLabelText('Количество 1'), '2');
  await user.type(screen.getByLabelText('Цена продажи, ₽ 1'), '1500');
  await user.click(screen.getByRole('button', { name: 'Добавить строку' }));
  await user.selectOptions(screen.getByLabelText('Товар 2'), '2');
  await user.type(screen.getByLabelText('Цена продажи, ₽ 2'), '500.01');
  await user.click(screen.getByRole('button', { name: 'Провести продажу' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Недостаточно товара');
  expect(screen.getByLabelText('Цена продажи, ₽ 2').value).toBe('500.01');
  await user.click(screen.getByRole('button', { name: 'Провести продажу' }));
  expect(await screen.findByRole('heading', { name: 'Продажа № 1' })).toBeTruthy();
  expect(screen.getByText('№ 7')).toBeTruthy();
  expect(payload.marketplace_id).toBe(1);
  expect(payload.lines).toEqual([
    { product_id: 1, quantity: 2, unit_price_kopecks: 150000 },
    { product_id: 2, quantity: 1, unit_price_kopecks: 50001 },
  ]);
});
