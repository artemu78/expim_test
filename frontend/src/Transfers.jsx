import { useEffect, useState } from 'react';
import { api, post } from './api';
import { DocumentForm, nameOf, rubles, today } from './Inventory';
import Totals, { sum } from './Totals';

function MovementTable({ movements, warehouses, products }) {
  return <table>
    <thead><tr><th>Движение</th><th>Склад</th><th>Товар</th><th>Партия</th><th>Исходная дата</th><th>Дата проводки</th><th>Количество</th><th>Цена закупки</th><th>Сторно движения</th></tr></thead>
    <tbody>{movements.map((movement) => <tr key={movement.id}>
      <td>№ {movement.id}</td><td>{nameOf(warehouses, movement.warehouse_id)}</td>
      <td>{nameOf(products, movement.product_id)}</td><td>№ {movement.batch_id}</td>
      <td>{movement.source_date}</td><td>{movement.posting_date}</td>
      <td>{movement.quantity_delta > 0 ? '+' : ''}{movement.quantity_delta}</td>
      <td>{rubles(movement.unit_cost_kopecks)}</td><td>{movement.reversal_of_id ?? '—'}</td>
    </tr>)}</tbody>
    <Totals colSpan={6} values={[sum(movements, 'quantity_delta'), null, null]} />
  </table>;
}

export default function Transfers() {
  const [products, setProducts] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [transfers, setTransfers] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reversalDate, setReversalDate] = useState(today);
  const [reversing, setReversing] = useState(false);
  const [balances, setBalances] = useState([]);

  useEffect(() => {
    Promise.all([api('products'), api('warehouses'), api('transfers')])
      .then(([items, locations, documents]) => {
        setProducts(items);
        setWarehouses(locations);
        setTransfers(documents);
      }).catch((err) => setError(err.message)).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    setBalances([]);
    if (!selected) return;
    let active = true;
    const asOf = selected.reversal_movements[0]?.posting_date ?? selected.posting_date;
    Promise.all([selected.source_warehouse_id, selected.destination_warehouse_id].map((warehouse_id) =>
      api('stock-balances?' + new URLSearchParams({ warehouse_id, as_of: asOf }))))
      .then((result) => { if (active) setBalances(result); })
      .catch((err) => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [selected]);

  function select(document) {
    setSelected(document);
    setReversalDate(document.posting_date > today() ? document.posting_date : today());
  }

  async function create(payload) {
    setError('');
    setNotice('');
    if (payload.source_warehouse_id === payload.destination_warehouse_id) {
      setError('Склады источника и назначения должны различаться.');
      return false;
    }
    try {
      const document = await post('transfers', payload);
      setTransfers((current) => [document, ...current].sort((a, b) => b.posting_date.localeCompare(a.posting_date)));
      select(document);
      setNotice('Перемещение проведено.');
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  async function reverse(event) {
    event.preventDefault();
    setError('');
    setNotice('');
    setReversing(true);
    try {
      const document = await post('transfers/' + selected.operation_id + '/reverse', { posting_date: reversalDate });
      setTransfers((current) => current.map((item) => item.operation_id === document.operation_id ? document : item));
      select(document);
      setNotice('Перемещение сторнировано.');
    } catch (err) {
      setError(err.message);
    } finally {
      setReversing(false);
    }
  }

  return <div className="section-stack">
    <h1>Перемещения</h1>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {loading ? <p role="status">Загрузка…</p> : <>
      <DocumentForm products={products} warehouses={warehouses} transferring onCreate={create} />
      <section className="card">
        <h2>Проведённые перемещения</h2>
        {transfers.length ? <table>
          <thead><tr><th>Операция</th><th>Дата проводки</th><th>Склад-источник</th><th>Склад назначения</th><th>Сторно</th></tr></thead>
          <tbody>{transfers.map((document) => <tr key={document.operation_id}>
            <td><button className="secondary" onClick={() => select(document)}>{document.operation_id.slice(0, 8)}</button></td>
            <td>{document.posting_date}</td><td>{nameOf(warehouses, document.source_warehouse_id)}</td>
            <td>{nameOf(warehouses, document.destination_warehouse_id)}</td>
            <td>{document.reversal_movements.length ? 'Сторнировано' : '—'}</td>
          </tr>)}</tbody>
        </table> : <p className="muted">Перемещений пока нет.</p>}
      </section>
      {selected && <section className="card">
        <h2>Движения перемещения</h2>
        <p>Операция {selected.operation_id}</p>
        <MovementTable movements={selected.movements} warehouses={warehouses} products={products} />
        {selected.reversal_movements.length ? <>
          <h2>Движения сторно</h2>
          <p>Операция {selected.reversal_movements[0].operation_id}</p>
          <MovementTable movements={selected.reversal_movements} warehouses={warehouses} products={products} />
        </> : <form className="form-row" onSubmit={reverse}>
          <label>Дата сторно<input type="date" required min={selected.posting_date} value={reversalDate} onChange={(event) => setReversalDate(event.target.value)} /></label>
          <button type="submit" disabled={reversing}>{reversing ? 'Сохранение…' : 'Сторнировать перемещение'}</button>
        </form>}
      </section>}
      {balances.length > 0 && <section className="card">
        <h2>Остатки на {balances[0].as_of}</h2>
        {balances.map((stock) => <div key={stock.warehouse_id}>
          <h3>{nameOf(warehouses, stock.warehouse_id)} · {rubles(stock.total_value_kopecks)}</h3>
          {stock.products.length ? <table>
            <thead><tr><th>Товар</th><th>Количество</th><th>Стоимость</th></tr></thead>
            <tbody>{stock.products.map((item) => <tr key={item.product_id}>
              <td>{nameOf(products, item.product_id)}</td><td>{item.quantity}</td><td>{rubles(item.value_kopecks)}</td>
            </tr>)}</tbody>
            <Totals values={[sum(stock.products, 'quantity'), rubles(stock.total_value_kopecks)]} />
          </table> : <p className="muted">Остатков нет.</p>}
        </div>)}
      </section>}
    </>}
  </div>;
}
