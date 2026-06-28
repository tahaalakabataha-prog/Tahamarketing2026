import type { ReactNode } from 'react'

type Column<T> = {
  key: string
  label: string
  render: (row: T, rowIndex: number) => ReactNode
}

export function DataTable<T>({ columns, rows, testId }: { columns: Column<T>[]; rows: T[]; testId: string }) {
  return (
    <div className="table-wrap" data-testid={testId}>
      <table className="ui-table">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key} data-testid={`${testId}-head-${column.key}`}>{column.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={`${testId}-row-${rowIndex}`} data-testid={`${testId}-row-${rowIndex}`}>
              {columns.map((column) => (
                <td key={column.key} data-testid={`${testId}-cell-${rowIndex}-${column.key}`}>
                  {column.render(row, rowIndex)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}