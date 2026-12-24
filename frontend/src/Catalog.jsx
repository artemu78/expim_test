import { useEffect, useState } from 'react';
import { api, post } from './api';

const empty = { products: [], warehouses: [], marketplaces: [], mappings: [] };

function NamedList({ title, singular, items, onCreate }) {
  const [name, setName] = useState('');
  return (
    <section className="card">
      <h2>{title}</h2>
      <form onSubmit={async (event) => {
        event.preventDefault();
        if (await onCreate({ name })) setName('');
      }}>
        <label>{singular}<input required value={name} onChange={(event) => setName(event.target.value)} /></label>
        <button type="submit">Добавить</button>
      </form>
      {items.length ? <table><thead><tr><th>ID</th><th>Название</th></tr></thead>
        <tbody>{items.map((item) => <tr key={item.id}><td>{item.id}</td><td>{item.name}</td></tr>)}</tbody>
      </table> : <p className="muted">Пока нет записей.</p>}
    </section>
  );
}

function Mappings({ data, onCreate }) {
  const [product, setProduct] = useState('');
  const [marketplace, setMarketplace] = useState('');
  const [external, setExternal] = useState('');
  return (
    <section className="card wide">
      <h2>Соответствия площадкам</h2>
      <form onSubmit={async (event) => {
        event.preventDefault();
        if (await onCreate({
          product_id: Number(product),
          marketplace_id: Number(marketplace),
          external_product_id: external,
        })) setExternal('');
      }}>
        <label>Товар<select aria-label="Товар" required value={product} onChange={(event) => setProduct(event.target.value)}>
          <option value="">Выберите товар</option>
          {data.products.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <label>Площадка<select aria-label="Площадка" required value={marketplace} onChange={(event) => setMarketplace(event.target.value)}>
          <option value="">Выберите площадку</option>
          {data.marketplaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <label>Внешний идентификатор<input required value={external} onChange={(event) => setExternal(event.target.value)} /></label>
        <button type="submit">Добавить соответствие</button>
      </form>
      {data.mappings.length ? <table><thead><tr><th>Товар</th><th>Площадка</th><th>Внешний ID</th></tr></thead>
        <tbody>{data.mappings.map((item) => <tr key={item.id}>
          <td>{data.products.find((product) => product.id === item.product_id)?.name}</td>
          <td>{data.marketplaces.find((market) => market.id === item.marketplace_id)?.name}</td>
          <td>{item.external_product_id}</td>
        </tr>)}</tbody>
      </table> : <p className="muted">Пока нет соответствий.</p>}
    </section>
  );
}

export default function Catalog() {
  const [data, setData] = useState(empty);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  async function load() {
    const [products, warehouses, marketplaces, mappings] = await Promise.all([
      api('products'), api('warehouses'), api('marketplaces'), api('product-marketplace-mappings'),
    ]);
    setData({ products, warehouses, marketplaces, mappings });
  }
  useEffect(() => {
    load().catch((err) => setError(err.message)).finally(() => setLoading(false));
  }, []);

  async function create(endpoint, payload) {
    setError('');
    try {
      await post(endpoint, payload);
      await load();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  return <>
    <h1>Справочники</h1>
    {error && <p role="alert" className="error">{error}</p>}
    {loading ? <p role="status">Загрузка…</p> : <div className="grid">
      <NamedList title="Товары" singular="Название товара" items={data.products} onCreate={(item) => create('products', item)} />
      <NamedList title="Склады" singular="Название склада" items={data.warehouses} onCreate={(item) => create('warehouses', item)} />
      <Mappings data={data} onCreate={(item) => create('product-marketplace-mappings', item)} />
    </div>}
  </>;
}
