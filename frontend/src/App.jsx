import { useState } from 'react';
import Catalog from './Catalog';
import { Receipts, Stock } from './Inventory';
import Sales from './Sales';
import Transfers from './Transfers';
import Returns from './Returns';
import Finance from './Finance';
import Corrections from './Corrections';

const sections = ['Обзор', 'Операции', 'Остатки', 'Справочники', 'Учёт'];

function Operations() {
  const [operation, setOperation] = useState('Поступления');
  return <div className="section-stack">
    <div className="form-row" aria-label="Виды операций">
      {['Поступления', 'Продажи', 'Перемещения', 'Возвраты', 'Исправления'].map((name) => <button key={name}
        className={operation === name ? undefined : 'secondary'} aria-pressed={operation === name}
        onClick={() => setOperation(name)}>{name}</button>)}
    </div>
    {operation === 'Поступления' ? <Receipts /> : operation === 'Продажи' ? <Sales /> : operation === 'Перемещения' ? <Transfers /> : operation === 'Возвраты' ? <Returns /> : <Corrections />}
  </div>;
}

export default function App() {
  const [section, setSection] = useState('Справочники');
  return <div className="layout">
    <aside>
      <div className="brand">expim<span>Управленческий учёт</span></div>
      <nav aria-label="Разделы">
        {sections.map((name) => <button key={name} aria-current={section === name ? 'page' : undefined}
          onClick={() => setSection(name)}>{name}</button>)}
      </nav>
    </aside>
    <main>
      {section === 'Справочники' ? <Catalog /> : section === 'Операции' ? <Operations /> : section === 'Остатки' ? <Stock /> : section === 'Обзор' ? <Finance /> : <><h1>{section}</h1><p className="muted">Раздел в разработке.</p></>}
    </main>
  </div>;
}
