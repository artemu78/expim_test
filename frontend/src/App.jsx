import { useState } from 'react';
import {
  ArrowLeftRight, BookOpen, ClipboardList, LayoutDashboard, LockKeyhole,
  PackageOpen, PencilLine, ShoppingCart, Undo2, Warehouse,
} from 'lucide-react';
import Catalog from './Catalog';
import { Receipts, Stock } from './Inventory';
import Sales from './Sales';
import Transfers from './Transfers';
import Returns from './Returns';
import Finance from './Finance';
import Corrections from './Corrections';
import Accounting from './Accounting';

const sections = [
  ['Обзор', LayoutDashboard],
  ['Операции', ClipboardList],
  ['Остатки', Warehouse],
  ['Справочники', BookOpen],
  ['Учёт', LockKeyhole],
];

const operations = [
  ['Поступления', PackageOpen],
  ['Продажи', ShoppingCart],
  ['Перемещения', ArrowLeftRight],
  ['Возвраты', Undo2],
  ['Исправления', PencilLine],
];

function Operations() {
  const [operation, setOperation] = useState('Поступления');
  return <div className="section-stack">
    <div className="form-row" role="group" aria-label="Виды операций">
      {operations.map(([name, Icon]) => <button key={name}
        className={operation === name ? undefined : 'secondary'} aria-pressed={operation === name}
        onClick={() => setOperation(name)}>
        <Icon size={18} aria-hidden="true" />{name}
      </button>)}
    </div>
    {operation === 'Поступления' ? <Receipts /> : operation === 'Продажи' ? <Sales /> : operation === 'Перемещения' ? <Transfers /> : operation === 'Возвраты' ? <Returns /> : <Corrections />}
  </div>;
}

export default function App() {
  const [section, setSection] = useState('Обзор');
  return <div className="layout">
    <aside>
      <div className="brand">expim<span>Управленческий учёт</span></div>
      <nav aria-label="Разделы">
        {sections.map(([name, Icon]) => <button key={name} aria-current={section === name ? 'page' : undefined}
          onClick={() => setSection(name)}>
          <Icon size={20} aria-hidden="true" />{name}
        </button>)}
      </nav>
    </aside>
    <main>
      {section === 'Справочники' ? <Catalog /> : section === 'Операции' ? <Operations /> : section === 'Остатки' ? <Stock /> : section === 'Обзор' ? <Finance /> : <Accounting />}
    </main>
  </div>;
}
