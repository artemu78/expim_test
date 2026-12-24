import { useEffect, useState } from 'react';
import { api, post } from './api';
import { nameOf, rubles, today } from './Inventory';
import Totals, { sum } from './Totals';

function movementValue(movement) {
  return movement.quantity_delta * movement.unit_cost_kopecks;
}

export default function Returns() {
  const [products, setProducts] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [sales, setSales] = useState([]);
  const [returns, setReturns] = useState([]);
  const [corrections, setCorrections] = useState([]);
  const [lineId, setLineId] = useState('');
  const [warehouseId, setWarehouseId] = useState('');
  const [sourceDate, setSourceDate] = useState(today);
  const [postingDate, setPostingDate] = useState(today);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    Promise.all([api('products'), api('warehouses'), api('sales'), api('returns'), api('corrections')])
      .then(([items, locations, documents, returned, corrected]) => {
        setProducts(items);
        setWarehouses(locations);
        setSales(documents);
        setReturns(returned);
        setCorrections(corrected);
      }).catch((err) => setError(err.message)).finally(() => setLoading(false));
  }, []);

  const available = sales.filter(sale => !corrections.some(c => c.kind === 'sales' && c.original_id === sale.id)).flatMap((sale) => sale.lines.map(line => ({
    ...line, saleId: sale.id, saleSourceDate: sale.source_date, salePostingDate: sale.posting_date,
  }))).filter(line => !returns.some(document => document.sale_line_id === line.id));
  const line = available.find(item => String(item.id) === lineId);

  async function create(event) {
    event.preventDefault();
    setError('');
    setNotice('');
    setSaving(true);
    try {
      const document = await post('returns', {
        sale_line_id: Number(lineId), warehouse_id: Number(warehouseId),
        source_date: sourceDate, posting_date: postingDate,
      });
      setReturns(current => [document, ...current].sort((a, b) => b.posting_date.localeCompare(a.posting_date) || b.id - a.id));
      setSelected(document);
      setLineId('');
      setNotice('Возврат проведён.');
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return <div className="section-stack">
    <h1>Возвраты</h1>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {loading ? <p role="status">Загрузка…</p> : <>
      <section className="card">
        <h2>Полный возврат строки продажи</h2>
        <form className="document-form" onSubmit={create}>
          <div className="form-row">
            <label>Строка продажи<select required value={lineId} onChange={event => setLineId(event.target.value)}>
              <option value="">Выберите</option>
              {available.map(item => <option key={item.id} value={item.id}>Продажа № {item.saleId}, строка № {item.id} · {nameOf(products, item.product_id)} · {item.quantity} ед.</option>)}
            </select></label>
            <label>Склад возврата<select required value={warehouseId} onChange={event => setWarehouseId(event.target.value)}>
              <option value="">Выберите</option>
              {warehouses.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select></label>
          </div>
          <div className="form-row">
            <label>Исходная дата<input type="date" required min={line?.saleSourceDate} value={sourceDate} onChange={event => setSourceDate(event.target.value)} /></label>
            <label>Дата проводки<input type="date" required min={line?.salePostingDate > sourceDate ? line.salePostingDate : sourceDate} value={postingDate} onChange={event => setPostingDate(event.target.value)} /></label>
          </div>
          {line && <p>К возврату {line.quantity} ед. · выручка −{rubles(line.revenue_kopecks)} · себестоимость +{rubles(line.cost_kopecks)} в регистре.</p>}
          <p className="muted">Комиссии, логистика и реклама сохраняются.</p>
          <button type="submit" disabled={saving || !available.length}>{saving ? 'Сохранение…' : 'Провести возврат'}</button>
        </form>
        {!available.length && <p>Нет доступных строк продажи для возврата.</p>}
      </section>
      <section className="card">
        <h2>Проведённые возвраты</h2>
        {returns.length ? <table>
          <thead><tr><th>Возврат</th><th>Строка продажи</th><th>Склад</th><th>Дата проводки</th><th>Количество</th></tr></thead>
          <tbody>{returns.map(document => <tr key={document.id}>
            <td><button className="secondary" onClick={() => setSelected(document)}>№ {document.id}</button></td>
            <td>№ {document.sale_line_id}</td><td>{nameOf(warehouses, document.warehouse_id)}</td>
            <td>{document.posting_date}</td><td>{document.quantity}</td>
          </tr>)}</tbody>
          <Totals colSpan={4} values={[sum(returns, 'quantity')]} />
        </table> : <p className="muted">Возвратов пока нет.</p>}
      </section>
      {selected && <section className="card">
        <h2>Возврат № {selected.id}</h2>
        <p>Продажа № {selected.sale_id}, строка № {selected.sale_line_id} · {nameOf(products, selected.product_id)} · {nameOf(warehouses, selected.warehouse_id)}</p>
        <p>Исходная дата {selected.source_date} · Дата проводки {selected.posting_date}</p>
        <h3>Восстановленные партии</h3>
        <table><thead><tr><th>Движение</th><th>Партия</th><th>Количество</th><th>Стоимость</th></tr></thead>
          <tbody>{selected.movements.map(movement => <tr key={movement.id}>
            <td>№ {movement.id}</td><td>№ {movement.batch_id}</td><td>+{movement.quantity_delta}</td>
            <td>{rubles(movementValue(movement))}</td>
          </tr>)}</tbody>
          <Totals colSpan={2} values={[
            sum(selected.movements, 'quantity_delta'),
            rubles(selected.movements.reduce((total, movement) => total + movementValue(movement), 0)),
          ]} />
        </table>
        <h3>Финансовые проводки</h3>
        <table><thead><tr><th>Проводка</th><th>Вид</th><th>Сумма</th></tr></thead>
          <tbody>{selected.financial_operations.map(operation => <tr key={operation.id}>
            <td>№ {operation.id}</td><td>{operation.operation_type === 'revenue' ? 'Выручка' : 'Себестоимость'}</td>
            <td>{rubles(operation.amount_kopecks)}</td>
          </tr>)}</tbody>
          <Totals colSpan={2} values={[rubles(sum(selected.financial_operations, 'amount_kopecks'))]} />
        </table>
      </section>}
    </>}
  </div>;
}
