import { useEffect, useState } from 'react';
import { api, post } from './api';
import { DocumentForm, rubles, today, toKopecks } from './Inventory';

const kinds = { sales: 'Продажи', receipts: 'Поступления', expenses: 'Расходы' };
const categories = { commission: 'Комиссия', logistics: 'Логистика', advertising: 'Реклама' };

function ExpenseCorrection({ original, onCreate }) {
  const [amount, setAmount] = useState(String(-original.amount_kopecks / 100));
  const [category, setCategory] = useState(original.operation_type);
  const [postingDate, setPostingDate] = useState(original.posting_date > today() ? original.posting_date : today());
  const [saving, setSaving] = useState(false);
  return <section className="card"><h2>Исправленные данные</h2>
    <form onSubmit={async event => {
      event.preventDefault();
      setSaving(true);
      try {
        await onCreate({ source_date: original.source_date, sale_line_id: original.sale_line_id,
          posting_date: postingDate, operation_type: category, amount_kopecks: toKopecks(amount) });
      } finally { setSaving(false); }
    }}>
      <label>Исходная дата<input type="date" readOnly value={original.source_date} /></label>
      <label>Дата проводки<input type="date" required min={original.posting_date} value={postingDate} onChange={event => setPostingDate(event.target.value)} /></label>
      <label>Вид расхода<select value={category} onChange={event => setCategory(event.target.value)}>
        {Object.entries(categories).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select></label>
      <label>Расход, ₽<input required inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" value={amount} onChange={event => setAmount(event.target.value.replace(',', '.'))} /></label>
      <button disabled={saving}>Сторнировать и исправить</button>
    </form>
  </section>;
}

export default function Corrections() {
  const [data, setData] = useState(null);
  const [kind, setKind] = useState('sales');
  const [selectedId, setSelectedId] = useState('');
  const [selectedCorrection, setSelectedCorrection] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load() {
    const keys = ['products', 'warehouses', 'marketplaces', 'sales', 'receipts', 'expenses', 'corrections', 'financial-operations'];
    const values = await Promise.all(keys.map(key => api(key)));
    setData(Object.fromEntries(keys.map((key, index) => [key, values[index]])));
  }
  useEffect(() => { load().catch(err => setError(err.message)); }, []);

  const available = data ? data[kind].filter(item => !data.corrections.some(c => c.kind === kind && c.original_id === item.id)
    && (kind !== 'expenses' || (!item.reversal_of_id && !data['financial-operations'].some(op => op.reversal_of_id === item.id)))) : [];
  const original = available.find(item => String(item.id) === selectedId);

  async function correct(payload) {
    setError(''); setNotice('');
    try {
      const correction = await post(`${kind}/${selectedId}/correct`, payload);
      setSelectedCorrection(correction);
      setSelectedId('');
      setNotice('Сторно и исправление проведены.');
      await load();
      return true;
    } catch (err) { setError(err.message); return false; }
  }

  return <div className="section-stack"><h1>Исправления</h1>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {data && <>
      <section className="card"><h2>Выберите действующую операцию</h2>
        <label>Вид операции<select value={kind} onChange={event => { setKind(event.target.value); setSelectedId(''); }}>
          {Object.entries(kinds).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select></label>
        <label>Исходная операция<select value={selectedId} onChange={event => setSelectedId(event.target.value)}>
          <option value="">Выберите</option>
          {available.map(item => <option key={item.id} value={item.id}>№ {item.id} · {item.source_date} · {kind === 'expenses' ? categories[item.operation_type] : ''}</option>)}
        </select></label>
      </section>
      {original && (kind === 'expenses' ? <ExpenseCorrection key={selectedId} original={original} onCreate={correct} /> :
        <DocumentForm key={kind + selectedId} products={data.products} warehouses={data.warehouses}
          marketplaces={kind === 'sales' ? data.marketplaces : undefined} original={original} onCreate={correct} />)}
      <section className="card"><h2>История исправлений</h2>
        {data.corrections.length ? <table><thead><tr><th>Вид</th><th>Исходная запись</th><th>Исправленная запись</th><th>Дата проводки</th><th>Детали</th></tr></thead>
          <tbody>{data.corrections.map(c => <tr key={c.id}><td>{kinds[c.kind]}</td><td>№ {c.original_id}</td><td>№ {c.replacement_id}</td><td>{c.posting_date}</td>
            <td><button className="secondary" onClick={() => setSelectedCorrection(c)}>Исправление № {c.id}</button></td></tr>)}</tbody></table> : <p>Исправлений пока нет.</p>}
      </section>
      {selectedCorrection && <section className="card"><h2>Исправление № {selectedCorrection.id}</h2>
        <p>Исходная запись № {selectedCorrection.original_id} → исправленная запись № {selectedCorrection.replacement_id} · {selectedCorrection.posting_date}</p>
        <h3>Сторно складских движений</h3>
        {selectedCorrection.stock_reversals.map(row => <p key={row.id}>Движение № {row.id} · сторно № {row.reversal_of_id} · партия № {row.batch_id} · {row.quantity_delta > 0 ? '+' : ''}{row.quantity_delta} ед.</p>)}
        <h3>Сторно финансовых проводок</h3>
        {selectedCorrection.financial_reversals.map(row => <p key={row.id}>Проводка № {row.id} · сторно № {row.reversal_of_id} · {row.operation_type} · {rubles(row.amount_kopecks)}</p>)}
        <h3>Исходная и исправленная записи</h3>
        {[selectedCorrection.original_id, selectedCorrection.replacement_id].map(id => {
          const item = data[selectedCorrection.kind].find(row => row.id === id);
          return item && <div key={id}><strong>№ {id} · {item.source_date} · {item.posting_date}</strong>
            {item.lines ? item.lines.map(line => <p key={line.id}>Товар № {line.product_id} · {line.quantity} ед. · {rubles(line.unit_price_kopecks ?? line.unit_cost_kopecks)}</p>) : <p>{categories[item.operation_type]} · {rubles(item.amount_kopecks)}</p>}
          </div>;
        })}
      </section>}
    </>}
  </div>;
}
