import { useEffect, useState } from 'react';
import { api, post } from './api';
import Imports from './Imports';

export default function Accounting() {
  const [settings, setSettings] = useState(null);
  const [closeDate, setCloseDate] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [pending, setPending] = useState(false);

  useEffect(() => {
    api('accounting').then(setSettings).catch(err => setError(err.message));
  }, []);

  async function closePeriod(event) {
    event.preventDefault();
    setPending(true);
    setError('');
    setSuccess('');
    try {
      const result = await post('accounting/close', { close_date: closeDate });
      setSettings(result);
      setSuccess('Период успешно закрыт.');
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }

  return <div className="section-stack">
    <h1>Учёт</h1>
    <section className="card">
      <h2>Закрытие периода</h2>
      <p>Дата последнего закрытия: <strong>{settings ? settings.last_closed_date ?? 'Период ещё не закрывался' : 'Загрузка…'}</strong></p>
      <p className="muted">Перед закрытием сервер проверяет остатки партий, FIFO и себестоимость. Проводки до выбранной даты включительно будут запрещены.</p>
      <form className="form-row" onSubmit={closePeriod}>
        <label>Дата закрытия
          <input type="date" required value={closeDate} onChange={event => setCloseDate(event.target.value)} />
        </label>
        <button disabled={!settings || pending}>Закрыть период</button>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
      {success && <p role="status">{success}</p>}
    </section>
    <Imports />
  </div>;
}
