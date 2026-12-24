import { useEffect, useRef, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { api, post } from './api';
import { nameOf, rubles, today, toKopecks } from './Inventory';
import Totals, { sum } from './Totals';

const operationNames = {
  revenue: 'Выручка', cogs: 'Себестоимость', commission: 'Комиссия',
  logistics: 'Логистика', advertising: 'Реклама',
};
const expenseTypes = ['commission', 'logistics', 'advertising'];

export function Expenses({ sale, products }) {
  const [lineId, setLineId] = useState(String(sale.lines[0].id));
  const [category, setCategory] = useState('commission');
  const [sourceDate, setSourceDate] = useState(sale.source_date);
  const [postingDate, setPostingDate] = useState(sale.posting_date);
  const [amount, setAmount] = useState('');
  const [expenses, setExpenses] = useState(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    let active = true;
    setExpenses(null);
    setError('');
    api('expenses?sale_line_id=' + lineId).then((rows) => {
      if (active) setExpenses(rows);
    }).catch((err) => {
      if (active) setError(err.message);
    });
    return () => { active = false; };
  }, [lineId]);

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setNotice('');
    setError('');
    try {
      const operation = await post('expenses', {
        operation_type: category, sale_line_id: Number(lineId),
        source_date: sourceDate, posting_date: postingDate, amount_kopecks: toKopecks(amount),
      });
      setExpenses((rows) => [...(rows ?? []), operation].sort((a, b) => a.posting_date.localeCompare(b.posting_date) || a.id - b.id));
      setAmount('');
      setNotice('Расход проведён.');
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return <section className="card">
    <h2>Расходы по строке продажи</h2>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <form className="document-form" onSubmit={submit}>
      <div className="form-row">
        <label>Строка для расхода<select value={lineId} disabled={saving} onChange={(event) => {
          setLineId(event.target.value);
          setNotice('');
        }}>
          {sale.lines.map((line, index) => <option key={line.id} value={line.id}>{index + 1}. {nameOf(products, line.product_id)}</option>)}
        </select></label>
        <label>Вид расхода<select value={category} onChange={(event) => setCategory(event.target.value)}>
          {expenseTypes.map((key) => <option key={key} value={key}>{operationNames[key]}</option>)}
        </select></label>
        <label>Дата расхода<input type="date" required value={sourceDate} onChange={(event) => setSourceDate(event.target.value)} /></label>
        <label>Дата проводки расхода<input type="date" required min={sourceDate} value={postingDate} onChange={(event) => setPostingDate(event.target.value)} /></label>
        <label>Расход на всю строку, ₽<input inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" required value={amount} onChange={(event) => setAmount(event.target.value.replace(',', '.'))} /></label>
        <button disabled={saving || expenses === null}>Провести расход</button>
      </div>
    </form>
    {expenses === null ? (!error && <p role="status">Загрузка расходов…</p>) : expenses.length ?
      <table><thead><tr><th>Вид</th><th>Исходная дата</th><th>Дата проводки</th><th>Сумма</th></tr></thead>
        <tbody>{expenses.map((item) => <tr key={item.id}><td>{operationNames[item.operation_type]}</td><td>{item.source_date}</td><td>{item.posting_date}</td><td>{rubles(item.amount_kopecks)}</td></tr>)}</tbody>
        <Totals colSpan={3} values={[rubles(sum(expenses, 'amount_kopecks'))]} />
      </table> : <p className="muted">Расходов по строке пока нет.</p>}
  </section>;
}

const allTypes = Object.keys(operationNames);
const metrics = [
  ['revenue_kopecks', 'Выручка', ['revenue']],
  ['cost_kopecks', 'Себестоимость', ['cogs']],
  ['expenses_kopecks', 'Прочие расходы', expenseTypes],
  ['commission_kopecks', 'Комиссия', ['commission']],
  ['logistics_kopecks', 'Логистика', ['logistics']],
  ['advertising_kopecks', 'Реклама', ['advertising']],
  ['profit_kopecks', 'Прибыль', allTypes],
  ['margin_percent', 'Маржинальность', allTypes],
  ['stock_value_kopecks', 'Стоимость запасов', null],
];

function displayMetric(key, value) {
  if (key === 'margin_percent') {
    return value === null ? '—' : new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 }).format(value) + ' %';
  }
  return rubles(value);
}

function GroupTable({ title, rows, totals, choose }) {
  return <section className="card">
    <h2>{title}</h2>
    {rows.length ? <table>
      <thead><tr><th>Название</th><th>Выручка</th><th>Себестоимость</th><th>Прочие расходы</th><th>Прибыль</th><th>Маржинальность</th></tr></thead>
      <tbody>{rows.map((row) => <tr key={row.id}>
        <td>{row.name}</td><td>{rubles(row.revenue_kopecks)}</td><td>{rubles(row.cost_kopecks)}</td><td>{rubles(row.expenses_kopecks)}</td>
        <td><button className="secondary" aria-label={'Прибыль — ' + row.name} onClick={(event) => choose(row, event.currentTarget)}>{rubles(row.profit_kopecks)}</button></td>
        <td>{displayMetric('margin_percent', row.margin_percent)}</td>
      </tr>)}</tbody>
      <Totals values={[
        rubles(totals.revenue_kopecks), rubles(totals.cost_kopecks),
        rubles(totals.expenses_kopecks), rubles(totals.profit_kopecks), null,
      ]} />
    </table> : <p className="muted">Нет финансовых операций.</p>}
  </section>;
}

function SaleDetail({ selected, lineId }) {
  const line = selected.lines.find((item) => item.id === lineId);
  return <section className="card">
    <h2>Продажа № {selected.id}, строка № {line.id}</h2>
    <p>Исходная дата {selected.source_date} · проводка {selected.posting_date} · количество {line.quantity} · выручка {rubles(line.revenue_kopecks)}</p>
    <h2>Списание по партиям (FIFO)</h2>
    <table><thead><tr><th>Исходная партия</th><th>Количество</th><th>Себестоимость</th></tr></thead>
      <tbody>{line.allocations.map((allocation) => <tr key={allocation.id}><td>№ {allocation.batch_id}</td><td>{allocation.quantity}</td><td>{rubles(allocation.cost_kopecks)}</td></tr>)}</tbody>
      <Totals values={[sum(line.allocations, 'quantity'), rubles(sum(line.allocations, 'cost_kopecks'))]} />
    </table>
  </section>;
}

export default function Finance() {
  const [dateFrom, setDateFrom] = useState(() => today().slice(0, 7) + '-01');
  const [dateTo, setDateTo] = useState(today);
  const [period, setPeriod] = useState(() => ({ date_from: today().slice(0, 7) + '-01', date_to: today() }));
  const [report, setReport] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [detail, setDetail] = useState(null);
  const detailHeading = useRef(null);
  const [selection, setSelection] = useState(null);
  const [saleDetail, setSaleDetail] = useState(null);
  const [saleLoading, setSaleLoading] = useState(false);
  const [saleError, setSaleError] = useState('');

  useEffect(() => {
    let active = true;
    setLoading(true);
    setReport(null);
    setDetail(null);
    setSelection(null);
    setError('');
    api('financial-report?' + new URLSearchParams(period)).then((result) => {
      if (active) setReport(result);
    }).catch((err) => {
      if (active) setError(err.message);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [period]);

  useEffect(() => {
    let active = true;
    setSaleDetail(null);
    setSaleError('');
    setSaleLoading(Boolean(selection));
    if (selection) api('sales/' + selection.sale_id).then((sale) => {
      if (active) setSaleDetail(sale);
    }).catch((err) => {
      if (active) setSaleError(err.message);
    }).finally(() => {
      if (active) setSaleLoading(false);
    });
    return () => { active = false; };
  }, [selection]);

  useEffect(() => {
    if (detail) {
      detailHeading.current.focus({ preventScroll: true });
      detailHeading.current.scrollIntoView?.({ block: 'start' });
    }
  }, [detail]);

  function choose(detail) {
    setDetail(detail);
    setSelection(null);
    setSaleDetail(null);
  }

  function closeDetail() {
    detail.origin.focus();
    choose(null);
  }

  const operations = detail?.filter ? report.operations.filter(detail.filter) : [];

  return <div className="section-stack">
    <h1>Обзор</h1>
    <section className="card"><form onSubmit={(event) => {
      event.preventDefault();
      setPeriod({ date_from: dateFrom, date_to: dateTo });
    }}>
      <label>Начало периода<input type="date" required value={dateFrom} max={dateTo} onChange={(event) => setDateFrom(event.target.value)} /></label>
      <label>Конец периода<input type="date" required value={dateTo} min={dateFrom} onChange={(event) => setDateTo(event.target.value)} /></label>
      <button>Применить период</button>
    </form></section>
    {loading && <p role="status">Загрузка…</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {report && <>
      {!report.operations.length && <p className="muted">Нет финансовых операций за выбранный период.</p>}
      <div className="metric-grid">
        {metrics.map(([key, label, types]) => {
          const amount = key === 'stock_value_kopecks' ? report.stock_value_kopecks : report.totals[key];
          const value = displayMetric(key, amount);
          return <button key={key} className="card metric" aria-expanded={detail?.key === key}
            aria-label={label + ' ' + value}
            onClick={(event) => choose({
              key, title: label, origin: event.currentTarget,
              filter: types && ((op) => types.includes(op.operation_type)),
            })}>
            <span>{label}<ChevronRight aria-hidden="true" size={16} /></span>
            <strong>{value}</strong>
          </button>;
        })}
      </div>
      {detail && <section className="card">
        <div className="detail-header">
          <h2 ref={detailHeading} tabIndex={-1}>Детализация — {detail.title}</h2>
          <button className="secondary" onClick={closeDetail}>Закрыть</button>
        </div>
        {detail.key === 'margin_percent' && <p>
          Прибыль {rubles(report.totals.profit_kopecks)} · Выручка {rubles(report.totals.revenue_kopecks)} ·
          {' '}Маржинальность {displayMetric('margin_percent', report.totals.margin_percent)}
        </p>}
        {detail.key === 'stock_value_kopecks' ? report.stock_batches.length ? <table>
          <thead><tr><th>Партия</th><th>Товар</th><th>Склад</th><th>Количество</th><th>Стоимость</th></tr></thead>
          <tbody>{report.stock_batches.map((batch) => <tr key={batch.warehouse_id + '-' + batch.batch_id}>
            <td>№ {batch.batch_id}</td><td>{batch.product_name}</td><td>{batch.warehouse_name}</td><td>{batch.quantity}</td><td>{rubles(batch.value_kopecks)}</td>
          </tr>)}</tbody>
          <Totals colSpan={3} values={[sum(report.stock_batches, 'quantity'), rubles(report.stock_value_kopecks)]} />
        </table> : <p>Нет остатков.</p> : operations.length ? <table>
          <thead><tr><th>Проводка</th><th>Дата</th><th>Вид</th><th>Товар</th><th>Площадка</th><th>Сумма</th><th>Строка продажи</th></tr></thead>
          <tbody>{operations.map((op) => <tr key={op.id}>
            <td>№ {op.id}</td><td>{op.posting_date}</td><td>{operationNames[op.operation_type]}</td><td>{op.product_name}</td><td>{op.marketplace_name}</td><td>{rubles(op.amount_kopecks)}</td>
            <td><button className="secondary" onClick={() => setSelection(op)}>№ {op.sale_line_id}</button></td>
          </tr>)}</tbody>
          <Totals colSpan={5} values={[rubles(sum(operations, 'amount_kopecks')), null]} />
        </table> : <p>Нет проводок.</p>}
      </section>}
      {saleLoading && <p role="status">Загрузка продажи…</p>}
      {saleError && <p role="alert" className="error">{saleError}</p>}
      {saleDetail && <SaleDetail selected={saleDetail} lineId={selection.sale_line_id} />}
      <GroupTable title="По товарам" rows={report.by_product} totals={report.totals}
        choose={(row, origin) => choose({ title: 'Прибыль — ' + row.name, origin, filter: (op) => op.product_id === row.id })} />
      <GroupTable title="По площадкам" rows={report.by_marketplace} totals={report.totals}
        choose={(row, origin) => choose({ title: 'Прибыль — ' + row.name, origin, filter: (op) => op.marketplace_id === row.id })} />
    </>}
  </div>;
}
