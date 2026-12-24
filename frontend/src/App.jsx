import { useState } from 'react';
import Catalog from './Catalog';
import { Receipts, Stock } from './Inventory';

const sections = ['Обзор', 'Операции', 'Остатки', 'Справочники', 'Учёт'];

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
      {section === 'Справочники' ? <Catalog /> : section === 'Операции' ? <Receipts /> : section === 'Остатки' ? <Stock /> : <><h1>{section}</h1><p className="muted">Раздел в разработке.</p></>}
    </main>
  </div>;
}
