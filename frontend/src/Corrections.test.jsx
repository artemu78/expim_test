import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Corrections from './Corrections';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

test('correction preserves source date and form on rejection, then shows history', async () => {
  const original = { id: 1, source_date: '2026-12-01', posting_date: '2026-12-01', warehouse_id: 1,
    marketplace_id: 1, lines: [{ id: 1, product_id: 1, quantity: 2, unit_price_kopecks: 15000 }] };
  const replacement = { ...original, id: 2, lines: [{ ...original.lines[0], quantity: 3 }] };
  const correction = { id: 1, kind: 'sales', original_id: 1, replacement_id: 2, posting_date: '2026-12-24',
    stock_reversals: [{ id: 2, reversal_of_id: 1, batch_id: 1, quantity_delta: 2 }], financial_reversals: [] };
  let attempts = 0;
  let payload;
  const response = data => ({ ok: true, json: async () => data });
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    if (url === '/api/products' || url === '/api/warehouses' || url === '/api/marketplaces') return response([{ id: 1, name: 'А' }]);
    if (url === '/api/sales') return response(attempts === 2 ? [original, replacement] : [original]);
    if (url === '/api/corrections') return response(attempts === 2 ? [correction] : []);
    if (url === '/api/sales/1/correct') {
      payload = JSON.parse(options.body);
      if (++attempts === 1) return { ok: false, json: async () => ({ detail: 'Недостаточно товара.' }) };
      return response(correction);
    }
    return response([]);
  }));
  const user = userEvent.setup();
  render(<Corrections />);
  await user.selectOptions(await screen.findByLabelText('Исходная операция'), '1');
  expect(screen.getByLabelText('Исходная дата').readOnly).toBe(true);
  const quantity = screen.getByLabelText('Количество 1');
  await user.clear(quantity); await user.type(quantity, '3');
  await user.click(screen.getByRole('button', { name: 'Сторнировать и исправить' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Недостаточно товара');
  expect(quantity.value).toBe('3');
  await user.click(screen.getByRole('button', { name: 'Сторнировать и исправить' }));
  expect(await screen.findByRole('heading', { name: 'Исправление № 1' })).toBeTruthy();
  expect(screen.getByText(/сторно № 1 · партия № 1/)).toBeTruthy();
  expect(payload.source_date).toBe(original.source_date);
  expect(payload.lines[0].quantity).toBe(3);
});
