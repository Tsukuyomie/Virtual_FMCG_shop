import { useState } from 'react'

/** Shows data, or an honest explanation of why there isn't any. */
export function Load({ request, children, lines = 4 }) {
  if (request.error) {
    return (
      <div className="notice" role="alert">
        <strong>Couldn’t load this.</strong> {request.error}
        <button className="button" onClick={request.reload}>Try again</button>
      </div>
    )
  }
  if (!request.data) {
    return request.waking ? (
      <div className="notice" role="status">
        <strong>Waking the server.</strong> It sleeps when nobody is visiting, and can take up to a minute to start.
      </div>
    ) : (
      <div className="skeleton" role="status" aria-label="Loading">
        {Array.from({ length: lines }, (_, i) => <span key={i} />)}
      </div>
    )
  }
  return <div className={request.stale ? 'stale' : undefined}>{children(request.data)}</div>
}

/** A panel. Give it `table` to offer the same data as numbers. */
export function Card({ title, note, table, className = '', children }) {
  const [showTable, setShowTable] = useState(false)
  return (
    <section className={`card ${className}`}>
      <header className="card-head">
        <div>
          <h2>{title}</h2>
          {note && <p>{note}</p>}
        </div>
        {table && (
          <button className="link" aria-pressed={showTable} onClick={() => setShowTable(!showTable)}>
            {showTable ? 'Show chart' : 'Show table'}
          </button>
        )}
      </header>
      {table && showTable ? <Table {...table} /> : children}
    </section>
  )
}

/** columns: [{ key, label, format?, text? }]. Text columns are left-aligned. */
export function Table({ columns, rows, sort, onSort, rowKey }) {
  return (
    <div className="table-wrap" tabIndex={0} role="group" aria-label="Table, scrollable">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} className={c.text ? 'text' : undefined}
                aria-sort={sort?.key === c.key ? (sort.down ? 'descending' : 'ascending') : undefined}>
                {onSort && c.sortable !== false
                  ? <button onClick={() => onSort(c.key)}>{c.label}{sort.key === c.key && (sort.down ? ' ↓' : ' ↑')}</button>
                  : c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={rowKey ? r[rowKey] : i}>
              {columns.map((c) => (
                <td key={c.key} className={c.text ? 'text' : undefined}>
                  {c.format ? c.format(r[c.key], r) : r[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Change({ value, unit = '%', suffix = '' }) {
  if (value == null) return <span className="change">No earlier data</span>
  const way = value > 0 ? 'up' : value < 0 ? 'down' : ''
  return (
    <span className={`change ${way}`}>
      {way === 'up' ? '▲' : way === 'down' ? '▼' : '='} {Math.abs(value).toFixed(1)}{unit}{suffix && <em> {suffix}</em>}
    </span>
  )
}

export function Stat({ label, value, children }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {children}
    </div>
  )
}

export function Choice({ label, options, value, onChange }) {
  return (
    <div className="choice" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>
      ))}
    </div>
  )
}

export function Empty({ children }) {
  return <p className="empty">{children}</p>
}
