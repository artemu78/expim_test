import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Returns from './Returns';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('return form retains selection on rejection and displays completed return', async () => {
  const sold = { id: 2, source_date: '2026-12-01', posting_date: '2026-12-01',
    lines: [{ id: 3, quantity: 2, product_id: 1, revenue_kopecks: 30000, cost_kopecks: 16000 }] };
  let attempts = 0;
  let payload;
  const response = data => ({ ok: true, json: async () => data });
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    if (url === '/api/products') return response([{ id: 1, name: 'Товар' }]);
    if (url === '/api/warehouses') return response([{ id: 1, name: 'Первый' }, { id: 2, name: 'Второй' }]);
    if (url === '/api/sales') return response([sold]);
    if (options.method === 'POST') {
      payload = JSON.parse(options.body);
      if (++attempts === 1) return { ok: false, json: async () => ({ detail: 'Ошибка проведения.' }) };
      return response({ ...payload, id: 1, sale_id: 2, product_id: 1, quantity: 2,
        movements: [{ id: 3, batch_id: 9, quantity_delta: 2, unit_cost_kopecks: 8000 }],
        financial_operations: [{ id: 4, operation_type: 'revenue', amount_kopecks: -30000 }] });
    }
    return response([]);
  }));
  const user = userEvent.setup();
  render(<Returns />);
  await user.selectOptions(await screen.findByLabelText('Строка продажи'), '3');
  await user.selectOptions(screen.getByLabelText('Склад возврата'), '2');
  await user.click(screen.getByRole('button', { name: 'Провести возврат' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Ошибка проведения');
  expect(screen.getByLabelText('Строка продажи').value).toBe('3');
  await user.click(screen.getByRole('button', { name: 'Провести возврат' }));
  expect(await screen.findByRole('heading', { name: 'Восстановленные партии' })).toBeTruthy();
  expect(screen.getByText('№ 9')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Провести возврат' }).disabled).toBe(true);
  expect(payload.sale_line_id).toBe(3);
  expect(payload.warehouse_id).toBe(2);
  expect(payload).not.toHaveProperty('quantity');
});
