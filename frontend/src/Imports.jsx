import { useEffect, useState } from 'react';
import { api, post } from './api';
import Totals, { sum } from './Totals';

const STATUS = { processed: 'Проведено', error: 'Ошибка', pending: 'Ожидает' };
const MARKETPLACE = { ozon: 'Ozon', wb: 'Wildberries' };
const OPERATION = { revenue: 'Выручка', cogs: 'Себестоимость', commission: 'Комиссия', logistics: 'Логистика', advertising: 'Реклама' };
const rubles = value => new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 2 }).format(value / 100);

function VersionDetails({ version }) {
  return <section className="card">
    <h3>Входящая запись № {version.id}, версия {version.version}</h3>
    <p>Контрольная сумма <code className="checksum">{version.payload_checksum}</code></p>
    <details open><summary>Исходные данные</summary><pre>{JSON.stringify(version.payload, null, 2)}</pre></details>
    {version.error && <p className="error">{version.error}</p>}
    {version.sale && <>
      <h3>Продажа № {version.sale.id}</h3>
      {version.correction && <p>Исправление № {version.correction.id}: продажа № {version.correction.original_id} → № {version.sale.id}.</p>}
      <p>Исходная дата {version.sale.source_date}, дата проводки {version.sale.posting_date}.</p>
      <p>Выручка {rubles(version.sale.revenue_kopecks)} ₽, себестоимость {rubles(version.sale.cost_kopecks)} ₽.</p>
      <h3>Складские движения</h3>
      <table><thead><tr><th>№</th><th>Партия</th><th>Склад</th><th>Дата</th><th>Количество</th><th>Сторно №</th></tr></thead>
        <tbody>{version.stock_movements.map(row => <tr key={row.id}><td>{row.id}</td><td>{row.batch_id}</td><td>{row.warehouse_id}</td><td>{row.posting_date}</td><td>{row.quantity_delta}</td><td>{row.reversal_of_id ?? '—'}</td></tr>)}</tbody>
        <Totals colSpan={4} values={[sum(version.stock_movements, 'quantity_delta'), null]} />
      </table>
      <h3>Финансовые проводки</h3>
      <table><thead><tr><th>№</th><th>Тип</th><th>Строка продажи</th><th>Дата</th><th>Сумма, ₽</th><th>Сторно №</th></tr></thead>
        <tbody>{version.financial_operations.map(row => <tr key={row.id}><td>{row.id}</td><td>{OPERATION[row.operation_type]}</td><td>{row.sale_line_id}</td><td>{row.posting_date}</td><td>{rubles(row.amount_kopecks)}</td><td>{row.reversal_of_id ?? '—'}</td></tr>)}</tbody>
        <Totals colSpan={4} values={[rubles(sum(version.financial_operations, 'amount_kopecks')), null]} />
      </table>
    </>}
  </section>;
}

export default function Imports() {
  const [examples, setExamples] = useState([]);
  const [versions, setVersions] = useState([]);
  const [selected, setSelected] = useState(null);
  const [marketplace, setMarketplace] = useState('ozon');
  const [externalId, setExternalId] = useState('DEMO-1');
  const [postingDate, setPostingDate] = useState('2026-12-05');
  const [payload, setPayload] = useState('');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);

  function loadExample(code, items = examples) {
    setMarketplace(code);
    const example = items.find(item => item.marketplace === code);
    if (example) setPayload(JSON.stringify(example.payload, null, 2));
  }

  useEffect(() => {
    Promise.all([api('imports/examples'), api('imports')]).then(([items, rows]) => {
      setExamples(items);
      setVersions(rows);
      loadExample('ozon', items);
    }).catch(err => setError(err.message));
  }, []);

  async function run(endpoint, data) {
    setPending(true);
    setError('');
    try {
      const version = await post(endpoint, data);
      setSelected(version.id);
      setVersions(await api('imports'));
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }

  function submit(event) {
    event.preventDefault();
    let input;
    try {
      input = JSON.parse(payload);
      if (!input || typeof input !== 'object' || Array.isArray(input)) throw new Error();
    } catch {
      setError('Введите корректный объект JSON.');
      return;
    }
    run('imports', { marketplace, external_operation_id: externalId, posting_date: postingDate, payload: input });
  }

  const detail = versions.find(row => row.id === selected);
  return <>
    <section className="card">
      <h2>Имитационный импорт</h2>
      <p className="muted">Выберите площадку и отредактируйте пример продажи. Укажите ID склада с остатками, внешний ID товара из соответствий и дату проводки в открытом периоде. Суммы в JSON указаны в копейках. Повтор содержимого с тем же внешним ID безопасен.</p>
      <form className="document-form" onSubmit={submit}>
        <div className="form-row">
          <label>Площадка импорта<select value={marketplace} onChange={event => loadExample(event.target.value)}><option value="ozon">Ozon</option><option value="wb">Wildberries</option></select></label>
          <label>Внешний ID операции<input required value={externalId} onChange={event => setExternalId(event.target.value)} /></label>
          <label>Дата проводки импорта<input type="date" required value={postingDate} onChange={event => setPostingDate(event.target.value)} /></label>
        </div>
        <label>Имитационный ответ JSON<textarea rows={10} required value={payload} onChange={event => setPayload(event.target.value)} /></label>
        <div className="form-row"><button disabled={pending || !examples.length}>Запустить импорт</button>
          <button type="button" className="secondary" disabled={pending || !examples.length} onClick={() => loadExample(marketplace)}>Восстановить пример</button></div>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
    </section>
    <section className="card">
      <h2>История импорта</h2>
      {versions.length ? <table><thead><tr><th>Площадка</th><th>Внешний ID</th><th>Версия</th><th>Статус</th><th>Дата проводки</th><th>Действия</th></tr></thead>
        <tbody>{versions.map(row => <tr key={row.id}>
          <td>{MARKETPLACE[row.marketplace]}</td><td>{row.external_operation_id}</td><td>{row.version}</td>
          <td>{STATUS[row.status]}{row.error && <div>{row.error}</div>}</td><td>{row.posting_date}</td>
          <td><button className="secondary" onClick={() => setSelected(row.id)}>Запись № {row.id}</button>{row.can_retry && <button disabled={pending || !postingDate} onClick={() => run(`imports/${row.id}/retry`, { posting_date: postingDate })}>Повторить № {row.id}</button>}</td>
        </tr>)}</tbody></table> : <p>Записей пока нет.</p>}
      <p className="muted">После устранения ошибки укажите дату проводки импорта и нажмите «Повторить» у последней версии. Новое содержимое создаёт новую версию.</p>
    </section>
    {detail && <VersionDetails version={detail} />}
  </>;
}
