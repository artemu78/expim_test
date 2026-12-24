export function sum(rows, field) {
  return rows.reduce((total, row) => total + row[field], 0);
}

export default function Totals({ colSpan = 1, values }) {
  return <tfoot><tr>
    <th scope="row" colSpan={colSpan}>Итого</th>
    {values.map((value, index) => <td key={index}>{value}</td>)}
  </tr></tfoot>;
}
