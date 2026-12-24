import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Imports from './Imports';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

test('loads examples, displays import errors and retries the same version with traceable effects', async () => {
  const payload = { sku: 'OZ-DEMO', quantity: 1 };
  const failed = { id: 1, marketplace: 'ozon', external_operation_id: 'DEMO-1', version: 1, status: 'error',
    error: 'Нет соответствия товара.', can_retry: true, posting_date: '2026-12-05', payload, payload_checksum: 'abc' };
  const processed = { ...failed, status: 'processed', can_retry: false, error: null,
    sale: { id: 3, source_date: '2026-12-05', posting_date: '2026-12-05', revenue_kopecks: 150000, cost_kopecks: 80000 },
    stock_movements: [{ id: 1, batch_id: 1, warehouse_id: 1, posting_date: '2026-12-05', quantity_delta: -1 }],
    financial_operations: [{ id: 1, operation_type: 'revenue', sale_line_id: 5, posting_date: '2026-12-05', amount_kopecks: 150000 }] };
  let rows = [];
  const fetch = vi.fn(async (url, options) => {
    if (url === '/api/imports/examples') return { ok: true, json: async () => [{ marketplace: 'ozon', payload }, { marketplace: 'wb', payload: { nm_id: 'WB-DEMO' } }] };
    if (url === '/api/imports' && options.method === 'POST') {
      expect(JSON.parse(options.body)).toEqual({ marketplace: 'ozon', external_operation_id: 'DEMO-1', posting_date: '2026-12-05', payload });
      rows = [failed];
      return { ok: true, json: async () => failed };
    }
    if (url === '/api/imports/1/retry') {
      expect(JSON.parse(options.body)).toEqual({ posting_date: '2026-12-05' });
      rows = [processed];
      return { ok: true, json: async () => processed };
    }
    return { ok: true, json: async () => rows };
  });
  vi.stubGlobal('fetch', fetch);
  const user = userEvent.setup();
  render(<Imports />);
  await waitFor(() => expect(screen.getByLabelText('Имитационный ответ JSON').value).toBe(JSON.stringify(payload, null, 2)));
  await user.selectOptions(screen.getByLabelText('Площадка импорта'), 'wb');
  expect(screen.getByLabelText('Имитационный ответ JSON').value).toBe(JSON.stringify({ nm_id: 'WB-DEMO' }, null, 2));
  await user.selectOptions(screen.getByLabelText('Площадка импорта'), 'ozon');
  await user.click(screen.getByRole('button', { name: 'Запустить импорт' }));
  const row = await screen.findByRole('row', { name: /DEMO-1/ });
  expect(within(row).getByText('Нет соответствия товара.')).toBeTruthy();
  await user.click(within(row).getByRole('button', { name: 'Повторить № 1' }));
  expect(await screen.findByRole('heading', { name: 'Продажа № 3' })).toBeTruthy();
  expect(screen.getByText('Проведено')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Повторить № 1' })).toBeNull();
  expect(screen.getByRole('heading', { name: 'Складские движения' })).toBeTruthy();
  expect(screen.getByRole('heading', { name: 'Финансовые проводки' })).toBeTruthy();
});
