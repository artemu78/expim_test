import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Catalog from './Catalog';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('creates a product and displays API errors on invalid mapping', async () => {
  const products = [];
  const endpoints = {
    products,
    warehouses: [],
    marketplaces: [{ id: 1, code: 'ozon', name: 'Ozon' }],
    'product-marketplace-mappings': [],
  };
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    const endpoint = url.replace('/api/', '');
    if (options.method === 'POST') {
      if (endpoint === 'products') {
        products.push({ id: 1, ...JSON.parse(options.body) });
        return { ok: true, json: async () => products[0] };
      }
      return { ok: false, json: async () => ({ detail: 'Внешний идентификатор занят.' }) };
    }
    return { ok: true, json: async () => endpoints[endpoint] };
  }));
  const user = userEvent.setup();
  render(<Catalog />);
  const productInput = await screen.findByLabelText('Название товара');
  await user.type(productInput, 'Товар A');
  await user.click(within(productInput.closest('section')).getByRole('button', { name: 'Добавить' }));
  expect(await screen.findByRole('cell', { name: 'Товар A' })).toBeTruthy();
  await user.selectOptions(screen.getByLabelText('Товар', { exact: true }), '1');
  await user.selectOptions(screen.getByLabelText('Площадка'), '1');
  await user.type(screen.getByLabelText('Внешний идентификатор'), 'sku');
  await user.click(screen.getByRole('button', { name: 'Добавить соответствие' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Внешний идентификатор занят');
});
