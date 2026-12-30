import { useState } from 'react'
import { useApi } from '../api'
import { Card, Choice, Empty, Load, Stat, Table } from '../components/ui'
import { money, number, shopDate } from '../format'

const STATUS = {
  out: ['critical', '✕', 'Out of stock'], urgent: ['serious', '!', 'Will run out'],
  reorder: ['warning', '↻', 'Reorder'], ok: ['good', '✓', 'Fine'],
}
const COLUMNS = [
  { key: 'product_name', label: 'Product', text: true },
  { key: 'status', label: 'Status', text: true, format: (v) => {
    const [tone, icon, text] = STATUS[v]
    return <span className={`tag state ${tone}`}><span aria-hidden="true">{icon}</span> {text}</span>
  } },
  { key: 'on_hand', label: 'In stock', format: number },
  { key: 'daily_demand', label: 'Sells a day', format: (v) => v.toFixed(1) },
  { key: 'days_left', label: 'Days left', format: (v) => (v == null ? '–' : v.toFixed(1)) },
  { key: 'lead_time_days', label: 'Delivery days' },
  { key: 'on_order', label: 'On the way', format: (v, r) => (v ? `${number(v)}, ${shopDate(r.eta)}` : '–') },
  { key: 'order_quantity', label: 'Order now', format: (v) => (v ? <b>{number(v)}</b> : '–') },
  { key: 'order_cost', label: 'Order cost', format: (v) => (v ? money(v) : '–') },
]

export default function Stock({ category }) {
  const request = useApi(`/inventory${category ? `?category=${encodeURIComponent(category)}` : ''}`)
  const [view, setView] = useState('action')
  return (
    <Load request={request} lines={10}>
      {(d) => {
        const rows = view === 'all' ? d.items : d.items.filter((r) => r.status !== 'ok')
        return (
          <>
            <div className="stats">
              <Stat label="Out of stock" value={d.counts.out}><span className="change">products</span></Stat>
              <Stat label="Will run out" value={d.counts.urgent}><span className="change">before a delivery could arrive</span></Stat>
              <Stat label="Sales at risk" value={money(d.at_risk)}><span className="change">before a new order could arrive</span></Stat>
              <Stat label="Suggested orders" value={money(d.order_cost)}><span className="change">at cost</span></Stat>
              <Stat label="Stock value" value={money(d.stock_value)}><span className="change">at cost</span></Stat>
            </div>
            <Card title="Restocking advice" note="Uses each product’s recent sales, next week’s forecast for its category, and how long deliveries take.">
              <div className="tools">
                <Choice label="Products to show" value={view} onChange={setView} options={[['action', 'Needs attention'], ['all', `All ${d.items.length}`]]} />
              </div>
              {rows.length ? <Table columns={COLUMNS} rows={rows} rowKey="sku_id" /> : <Empty>Everything is well stocked.</Empty>}
            </Card>
          </>
        )
      }}
    </Load>
  )
}
