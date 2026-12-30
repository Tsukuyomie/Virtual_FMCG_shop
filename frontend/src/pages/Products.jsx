import { useMemo, useState } from 'react'
import { useApi } from '../api'
import { Card, Change, Empty, Load, Table } from '../components/ui'
import { money, number, percent } from '../format'

const COLUMNS = [
  { key: 'product_name', label: 'Product', text: true, format: (v, r) => (
    <>{v}{r.thin_margin && <span className="tag warning">⚠ Sells well, earns little</span>}</>) },
  { key: 'category', label: 'Category', text: true },
  { key: 'units', label: 'Units', format: number },
  { key: 'revenue', label: 'Revenue', format: money },
  { key: 'change', label: 'Change', format: (v) => (v == null ? '–' : <Change value={v} />) },
  { key: 'profit', label: 'Profit', format: money },
  { key: 'margin', label: 'Margin', format: percent },
]

export default function Products({ query }) {
  const request = useApi(`/products?${query}`)
  const [sort, setSort] = useState({ key: 'revenue', down: true })
  const [search, setSearch] = useState('')
  const [thinOnly, setThinOnly] = useState(false)
  const rows = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/)
    return (request.data || [])
      .filter((r) => (!thinOnly || r.thin_margin) && words.every((w) => r.product_name.toLowerCase().includes(w)))
      .sort((a, b) => {
        const [x, y] = [a[sort.key], b[sort.key]]
        if (x == null || y == null) return (x == null) - (y == null)
        return (typeof x === 'string' ? x.localeCompare(y) : x - y) * (sort.down ? -1 : 1)
      })
  }, [request.data, search, sort, thinOnly])
  const onSort = (key) => setSort((s) => ({ key, down: s.key === key ? !s.down : !['product_name', 'category'].includes(key) }))

  return (
    <Card title="Product profitability" note="Profit is price paid minus unit cost. Select a heading to sort.">
      <div className="tools">
        <input type="search" placeholder="Search products" aria-label="Search products" value={search}
          onChange={(e) => setSearch(e.target.value)} />
        <label><input type="checkbox" checked={thinOnly} onChange={(e) => setThinOnly(e.target.checked)} /> Only ones that sell well but earn little</label>
      </div>
      <Load request={request} lines={10}>
        {() => (rows.length ? <Table columns={COLUMNS} rows={rows} rowKey="sku_id" sort={sort} onSort={onSort} />
          : <Empty>No products match.</Empty>)}
      </Load>
    </Card>
  )
}
