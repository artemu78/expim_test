import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Transfers from './Transfers';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('transfer form preserves lines on rejection and displays paired movements and reversal', async () => {
  const operation_id = 'transfer123';
  const movements = [
    { id: 1, batch_id: 7, product_id: 1, warehouse_id: 1, quantity_delta: -2, unit_cost_kopecks: 10000, source_date: '2026-12-01', posting_date: '2026-12-03', operation_id },
    { id: 2, batch_id: 7, product_id: 1, warehouse_id: 2, quantity_delta: 2, unit_cost_kopecks: 10000, source_date: '2026-12-01', posting_date: '2026-12-03', operation_id },
  ];
  let payload;
  let attempt = 0;
  let document;
  const success = (data) => ({ ok: true, json: async () => data });
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    if (url === '/api/products') return success([{ id: 1, name: 'А' }, { id: 2, name: 'Б' }]);
    if (url === '/api/warehouses') return success([{ id: 1, name: 'Первый' }, { id: 2, name: 'Второй' }]);
    if (url.startsWith('/api/stock-balances?')) {
      const params = new URLSearchParams(url.split('?')[1]);
      return success({ warehouse_id: Number(params.get('warehouse_id')), as_of: params.get('as_of'),
        total_value_kopecks: 20000, products: [{ product_id: 1, quantity: 2, value_kopecks: 20000 }] });
    }
    if (options.method === 'POST' && url.endsWith('/reverse')) {
      return success({ ...document, reversal_movements: movements.map((movement) => ({
        ...movement, id: movement.id + 2, operation_id: 'reversal123', quantity_delta: -movement.quantity_delta,
        reversal_of_id: movement.id,
      })) });
    }
    if (options.method === 'POST') {
      payload = JSON.parse(options.body);
      if (++attempt === 1) return { ok: false, json: async () => ({ detail: 'Недостаточно товара.' }) };
      document = { ...payload, operation_id, movements, reversal_movements: [] };
      return success(document);
    }
    return success([]);
  }));
  const user = userEvent.setup();
  render(<Transfers />);
  await user.selectOptions(await screen.findByLabelText('Склад-источник'), '1');
  await user.selectOptions(screen.getByLabelText('Склад назначения'), '1');
  await user.selectOptions(screen.getByLabelText('Товар 1'), '1');
  await user.clear(screen.getByLabelText('Количество 1'));
  await user.type(screen.getByLabelText('Количество 1'), '2');
  await user.click(screen.getByRole('button', { name: 'Добавить строку' }));
  await user.selectOptions(screen.getByLabelText('Товар 2'), '2');
  await user.click(screen.getByRole('button', { name: 'Провести перемещение' }));
  expect((await screen.findByRole('alert')).textContent).toContain('должны различаться');
  await user.selectOptions(screen.getByLabelText('Склад назначения'), '2');
  await user.click(screen.getByRole('button', { name: 'Провести перемещение' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Недостаточно товара');
  expect(screen.getByLabelText('Количество 1').value).toBe('2');
  await user.click(screen.getByRole('button', { name: 'Провести перемещение' }));
  expect(await screen.findByRole('heading', { name: 'Движения перемещения' })).toBeTruthy();
  expect(screen.getByText('+2')).toBeTruthy();
  expect(screen.getByText('-2')).toBeTruthy();
  expect(await screen.findByRole('heading', { name: /^Остатки на/ })).toBeTruthy();
  expect(payload.source_warehouse_id).toBe(1);
  expect(payload.destination_warehouse_id).toBe(2);
  expect(payload.lines).toEqual([{ product_id: 1, quantity: 2 }, { product_id: 2, quantity: 1 }]);
  await user.click(screen.getByRole('button', { name: 'Сторнировать перемещение' }));
  expect(await screen.findByRole('heading', { name: 'Движения сторно' })).toBeTruthy();
  expect(screen.getByText('Сторнировано')).toBeTruthy();
});
