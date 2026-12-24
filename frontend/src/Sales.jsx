import { useEffect, useState } from 'react';
import { api, post } from './api';
import { Expenses } from './Finance';
import { DocumentForm, nameOf, rubles } from './Inventory';
import Totals, { sum } from './Totals';

export default function Sales() {
  const [products, setProducts] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [marketplaces, setMarketplaces] = useState([]);
  const [sales, setSales] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    Promise.all([api('products'), api('warehouses'), api('marketplaces'), api('sales')])
      .then(([items, locations, platforms, documents]) => {
        setProducts(items);
        setWarehouses(locations);
        setMarketplaces(platforms);
        setSales(documents);
      }).catch((err) => setError(err.message)).finally(() => setLoading(false));
  }, []);

  async function create(payload) {
    setError('');
    setNotice('');
    try {
      const document = await post('sales', payload);
      setSales((current) => [document, ...current].sort((a, b) => b.posting_date.localeCompare(a.posting_date) || b.id - a.id));
      setSelected(document);
      setNotice('Продажа проведена.');
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  async function select(id) {
    setError('');
    try {
      setSelected(await api('sales/' + id));
    } catch (err) {
      setError(err.message);
    }
  }

  return <div className="section-stack">
    <h1>Продажи</h1>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {loading ? <p role="status">Загрузка…</p> : <>
      <DocumentForm products={products} warehouses={warehouses} marketplaces={marketplaces} onCreate={create} />
      <section className="card">
        <h2>Документы продажи</h2>
        {sales.length ? <table>
          <thead><tr><th>Документ</th><th>Исходная дата</th><th>Дата проводки</th><th>Площадка</th><th>Склад</th><th>Выручка</th><th>Себестоимость</th></tr></thead>
          <tbody>{sales.map((document) => <tr key={document.id}>
            <td><button className="secondary" onClick={() => select(document.id)}>№ {document.id}</button></td>
            <td>{document.source_date}</td><td>{document.posting_date}</td>
            <td>{nameOf(marketplaces, document.marketplace_id)}</td><td>{nameOf(warehouses, document.warehouse_id)}</td>
            <td>{rubles(document.revenue_kopecks)}</td><td>{rubles(document.cost_kopecks)}</td>
          </tr>)}</tbody>
          <Totals colSpan={5} values={[rubles(sum(sales, 'revenue_kopecks')), rubles(sum(sales, 'cost_kopecks'))]} />
        </table> : <p className="muted">Продаж пока нет.</p>}
      </section>
      {selected && <section className="card">
        <h2>Продажа № {selected.id}</h2>
        <p>{nameOf(marketplaces, selected.marketplace_id)} · {nameOf(warehouses, selected.warehouse_id)} · {selected.source_date} · проводка {selected.posting_date}</p>
        <table>
          <thead><tr><th>Товар</th><th>Количество</th><th>Цена продажи</th><th>Выручка</th><th>Себестоимость</th></tr></thead>
          <tbody>{selected.lines.map((line) => <tr key={line.id}>
            <td>{nameOf(products, line.product_id)}</td><td>{line.quantity}</td><td>{rubles(line.unit_price_kopecks)}</td>
            <td>{rubles(line.revenue_kopecks)}</td><td>{rubles(line.cost_kopecks)}</td>
          </tr>)}</tbody>
          <Totals values={[sum(selected.lines, 'quantity'), null, rubles(selected.revenue_kopecks), rubles(selected.cost_kopecks)]} />
        </table>
        <h2>Списание по партиям (FIFO)</h2>
        <table>
          <thead><tr><th>Строка продажи</th><th>Товар</th><th>Партия</th><th>Количество</th><th>Себестоимость</th></tr></thead>
          <tbody>{selected.lines.flatMap((line, index) => line.allocations.map((allocation) => <tr key={allocation.id}>
            <td>{index + 1}</td><td>{nameOf(products, line.product_id)}</td><td>№ {allocation.batch_id}</td>
            <td>{allocation.quantity}</td><td>{rubles(allocation.cost_kopecks)}</td>
          </tr>))}</tbody>
          <Totals colSpan={3} values={[sum(selected.lines, 'quantity'), rubles(selected.cost_kopecks)]} />
        </table>
      </section>}
      {selected && <Expenses key={selected.id} sale={selected} products={products} />}
    </>}
  </div>;
}
