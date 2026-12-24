import { useEffect, useState } from 'react';
import { api, post } from './api';
import Totals, { sum } from './Totals';

export function today() {
  const local = new Date();
  return [local.getFullYear(), String(local.getMonth() + 1).padStart(2, '0'), String(local.getDate()).padStart(2, '0')].join('-');
}

export function rubles(kopecks) {
  return new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB' }).format(kopecks / 100);
}

export function toKopecks(raw) {
  const [whole, fraction = ''] = raw.split('.');
  return Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
}

function ItemSelect({ label, items, value, onChange }) {
  return <label>{label}<select aria-label={label} required value={value} onChange={(event) => onChange(event.target.value)}>
    <option value="">Выберите</option>
    {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
  </select></label>;
}

export function nameOf(items, id) {
  return items.find((item) => item.id === id)?.name ?? id;
}

function blankLine() {
  return { product_id: '', quantity: '1', price: '' };
}

export function DocumentForm({ products, warehouses, marketplaces, transferring = false, original, onCreate }) {
  const selling = Boolean(marketplaces);
  const [marketplace, setMarketplace] = useState(original ? String(original.marketplace_id ?? '') : '');
  const [warehouse, setWarehouse] = useState(original ? String(original.warehouse_id) : '');
  const [destination, setDestination] = useState('');
  const [sourceDate, setSourceDate] = useState(original?.source_date ?? today());
  const [postingDate, setPostingDate] = useState(original && original.posting_date > today() ? original.posting_date : today());
  const [lines, setLines] = useState(original ? original.lines.map(line => ({ product_id: String(line.product_id), quantity: String(line.quantity), price: String((line.unit_price_kopecks ?? line.unit_cost_kopecks) / 100) })) : [blankLine()]);
  const [saving, setSaving] = useState(false);

  function changeLine(index, field, value) {
    setLines((current) => current.map((line, position) => position === index ? { ...line, [field]: value } : line));
  }

  return <section className="card">
    <h2>{original ? 'Исправленные данные' : transferring ? 'Новое перемещение' : selling ? 'Новая продажа' : 'Новое поступление'}</h2>
    <form className="document-form" onSubmit={async (event) => {
      event.preventDefault();
      setSaving(true);
      try {
        if (await onCreate({
          ...(transferring ? { source_warehouse_id: Number(warehouse), destination_warehouse_id: Number(destination) } : { warehouse_id: Number(warehouse) }),
          ...(selling ? { marketplace_id: Number(marketplace) } : {}),
          ...(!transferring ? { source_date: sourceDate } : {}),
          posting_date: postingDate,
          lines: lines.map((line) => ({
            product_id: Number(line.product_id),
            quantity: Number(line.quantity),
            ...(!transferring ? { [selling ? 'unit_price_kopecks' : 'unit_cost_kopecks']: toKopecks(line.price) } : {}),
          })),
        })) setLines([blankLine()]);
      } finally {
        setSaving(false);
      }
    }}>
      <div className="form-row">
        <ItemSelect label={transferring ? "Склад-источник" : selling ? "Склад продажи" : "Склад приёмки"} items={warehouses} value={warehouse} onChange={setWarehouse} />
        {transferring && <ItemSelect label="Склад назначения" items={warehouses} value={destination} onChange={setDestination} />}
        {selling && <ItemSelect label="Площадка" items={marketplaces} value={marketplace} onChange={setMarketplace} />}
        {!transferring && <label>Исходная дата<input type="date" required readOnly={Boolean(original)} value={sourceDate} onChange={(event) => setSourceDate(event.target.value)} /></label>}
        <label>Дата проводки<input type="date" required min={original?.posting_date ?? (transferring ? undefined : sourceDate)} value={postingDate} onChange={(event) => setPostingDate(event.target.value)} /></label>
      </div>
      {lines.map((line, index) => <div className="form-row" key={index}>
        <ItemSelect label={'Товар ' + (index + 1)} items={products} value={line.product_id} onChange={(value) => changeLine(index, 'product_id', value)} />
        <label>Количество {index + 1}<input type="number" min="1" step="1" required value={line.quantity} onChange={(event) => changeLine(index, 'quantity', event.target.value)} /></label>
        {!transferring && <label>{selling ? 'Цена продажи, ₽' : 'Цена закупки, ₽'} {index + 1}<input inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" required value={line.price} onChange={(event) => changeLine(index, 'price', event.target.value.replace(',', '.'))} /></label>}
        {lines.length > 1 && <button type="button" className="secondary" onClick={() => setLines(lines.filter((_, position) => index !== position))}>Удалить строку {index + 1}</button>}
      </div>)}
      <div className="form-row">
        <button type="button" className="secondary" onClick={() => setLines([...lines, blankLine()])}>Добавить строку</button>
        <button type="submit" disabled={saving}>{saving ? 'Сохранение…' : original ? 'Сторнировать и исправить' : transferring ? 'Провести перемещение' : selling ? 'Провести продажу' : 'Провести поступление'}</button>
      </div>
    </form>
  </section>;
}

function receiptValue(document) {
  return document.lines.reduce((total, line) => total + line.quantity * line.unit_cost_kopecks, 0);
}

export function Receipts() {
  const [products, setProducts] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [receipts, setReceipts] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    Promise.all([api('products'), api('warehouses'), api('receipts')]).then(([items, locations, documents]) => {
      setProducts(items);
      setWarehouses(locations);
      setReceipts(documents);
    }).catch((err) => setError(err.message)).finally(() => setLoading(false));
  }, []);

  async function create(payload) {
    setError('');
    setNotice('');
    try {
      const document = await post('receipts', payload);
      setReceipts((current) => [document, ...current].sort((a, b) => b.posting_date.localeCompare(a.posting_date) || b.id - a.id));
      setSelected(document);
      setNotice('Поступление проведено.');
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  async function select(id) {
    setError('');
    try {
      setSelected(await api('receipts/' + id));
    } catch (err) {
      setError(err.message);
    }
  }

  return <div className="section-stack">
    <h1>Поступления</h1>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {loading ? <p role="status">Загрузка…</p> : <>
      <DocumentForm products={products} warehouses={warehouses} onCreate={create} />
      <section className="card">
        <h2>Документы поступления</h2>
        {receipts.length ? <table>
          <thead><tr><th>Документ</th><th>Исходная дата</th><th>Дата проводки</th><th>Склад</th><th>Стоимость</th></tr></thead>
          <tbody>{receipts.map((document) => <tr key={document.id}>
            <td><button className="secondary" onClick={() => select(document.id)}>№ {document.id}</button></td>
            <td>{document.source_date}</td><td>{document.posting_date}</td>
            <td>{nameOf(warehouses, document.warehouse_id)}</td>
            <td>{rubles(receiptValue(document))}</td>
          </tr>)}</tbody>
          <Totals colSpan={4} values={[rubles(receipts.reduce((total, document) => total + receiptValue(document), 0))]} />
        </table> : <p className="muted">Поступлений пока нет.</p>}
      </section>
      {selected && <section className="card">
        <h2>Поступление № {selected.id}</h2>
        <p>{nameOf(warehouses, selected.warehouse_id)} · {selected.source_date} · проводка {selected.posting_date}</p>
        <table><thead><tr><th>Партия</th><th>Товар</th><th>Количество</th><th>Цена закупки</th><th>Стоимость</th></tr></thead>
          <tbody>{selected.lines.map((line) => <tr key={line.id}>
            <td>№ {line.id}</td><td>{nameOf(products, line.product_id)}</td><td>{line.quantity}</td>
            <td>{rubles(line.unit_cost_kopecks)}</td><td>{rubles(line.quantity * line.unit_cost_kopecks)}</td>
          </tr>)}</tbody>
          <Totals colSpan={2} values={[sum(selected.lines, 'quantity'), null, rubles(receiptValue(selected))]} />
        </table>
      </section>}
    </>}
  </div>;
}

export function Stock() {
  const [products, setProducts] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [warehouse, setWarehouse] = useState('');
  const [asOf, setAsOf] = useState(today);
  const [stock, setStock] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);

  useEffect(() => {
    Promise.all([api('products'), api('warehouses')]).then(([items, locations]) => {
      setProducts(items);
      setWarehouses(locations);
      if (locations.length) setWarehouse(String(locations[0].id));
    }).catch((err) => setError(err.message)).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!warehouse || !asOf) {
      setStock(null);
      setFetching(false);
      return;
    }
    let active = true;
    setFetching(true);
    setError('');
    setStock(null);
    const query = new URLSearchParams({ warehouse_id: warehouse, as_of: asOf });
    api('stock-balances?' + query).then((result) => {
      if (active) setStock(result);
    }).catch((err) => {
      if (active) setError(err.message);
    }).finally(() => {
      if (active) setFetching(false);
    });
    return () => { active = false; };
  }, [warehouse, asOf]);

  return <div className="section-stack">
    <h1>Остатки</h1>
    {error && <p role="alert" className="error">{error}</p>}
    <section className="card">
      <div className="form-row">
        <ItemSelect label="Склад" items={warehouses} value={warehouse} onChange={setWarehouse} />
        <label>На дату<input type="date" required value={asOf} onChange={(event) => setAsOf(event.target.value)} /></label>
      </div>
      {(loading || fetching) && <p role="status">Загрузка…</p>}
      {!loading && !warehouse && <p className="muted">Выберите склад.</p>}
      {stock && <>
        <h2>Стоимость запасов: {rubles(stock.total_value_kopecks)}</h2>
        {stock.products.length ? <table>
          <thead><tr><th>Товар</th><th>Количество</th><th>Стоимость</th></tr></thead>
          <tbody>{stock.products.map((item) => <tr key={item.product_id}>
            <td>{nameOf(products, item.product_id)}</td><td>{item.quantity}</td><td>{rubles(item.value_kopecks)}</td>
          </tr>)}</tbody>
          <Totals values={[sum(stock.products, 'quantity'), rubles(stock.total_value_kopecks)]} />
        </table> : <p className="muted">На выбранную дату остатков нет.</p>}
      </>}
    </section>
    {stock?.products.length > 0 && <section className="card">
      <h2>Остатки по партиям</h2>
      <table><thead><tr><th>Партия</th><th>Поступление</th><th>Товар</th><th>Исходная дата</th><th>Количество</th><th>Цена закупки</th><th>Стоимость</th></tr></thead>
        <tbody>{stock.products.flatMap((item) => item.batches.map((batch) => <tr key={batch.batch_id}>
          <td>№ {batch.batch_id}</td><td>№ {batch.receipt_id}</td><td>{nameOf(products, batch.product_id)}</td>
          <td>{batch.source_date}</td><td>{batch.quantity}</td><td>{rubles(batch.unit_cost_kopecks)}</td><td>{rubles(batch.value_kopecks)}</td>
        </tr>))}</tbody>
        <Totals colSpan={4} values={[sum(stock.products, 'quantity'), null, rubles(stock.total_value_kopecks)]} />
      </table>
    </section>}
  </div>;
}
