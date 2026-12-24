import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Accounting from './Accounting';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

test('shows boundary, refuses failed closure and displays successful closure', async () => {
  let attempts = 0;
  let payload;
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    if (url === '/api/imports' || url === '/api/imports/examples') return { ok: true, json: async () => [] };
    if (url === '/api/accounting') return { ok: true, json: async () => ({ last_closed_date: null }) };
    if (url === '/api/accounting/close') {
      payload = JSON.parse(options.body);
      if (++attempts === 1) return { ok: false, json: async () => ({ detail: 'Закрытие периода невозможно.' }) };
      return { ok: true, json: async () => ({ last_closed_date: payload.close_date }) };
    }
  }));
  const user = userEvent.setup();
  render(<Accounting />);
  expect(await screen.findByText('Период ещё не закрывался')).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Дата закрытия'), { target: { value: '2026-12-31' } });
  await user.click(screen.getByRole('button', { name: 'Закрыть период' }));
  expect(await screen.findByRole('alert')).toBeTruthy();
  expect(screen.getByText('Период ещё не закрывался')).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Закрыть период' }));
  expect(await screen.findByText('2026-12-31')).toBeTruthy();
  expect(await screen.findByRole('status')).toBeTruthy();
  expect(payload).toEqual({ close_date: '2026-12-31' });
});
