import { useApi } from '../api'
import { Card, Change, Empty, Load, Table } from '../components/ui'
import { fullDate, money, number, percent } from '../format'

export default function Insights({ category }) {
  const pairs = useApi('/bought-together')
  const unusual = useApi('/anomalies')
  return (
    <div className="grid">
      <Card className="full" title="Bought together" note="All categories, last 90 days. Use these to plan shelf placement and combo offers.">
        <Load request={pairs}>
          {(d) => (d.pairs.length ? (
            <Table rows={d.pairs} columns={[
              { key: 'if_bought', label: 'Customers who buy', text: true }, { key: 'also_bought', label: 'Also buy', text: true },
              { key: 'confidence', label: 'How often', format: percent },
              { key: 'lift', label: 'Compared with chance', format: (v) => `${v.toFixed(1)}×` },
              { key: 'orders', label: 'Orders', format: number }]} />
          ) : <Empty>Not enough orders yet to find patterns.</Empty>)}
        </Load>
      </Card>
      <Card className="full" title="Unusual days" note={`${category || 'All categories'}, last 60 days. Compared with the same weekday in the weeks before.`}>
        <Load request={unusual}>
          {(d) => {
            const rows = d.items.filter((r) => !category || r.category === category)
            return rows.length ? (
              <Table rows={rows} columns={[
                { key: 'date', label: 'Day', text: true, format: fullDate }, { key: 'category', label: 'Category', text: true },
                { key: 'revenue', label: 'Revenue', format: money }, { key: 'expected', label: 'Usual', format: money },
                { key: 'change', label: 'Difference', format: (v) => <Change value={v} /> },
                { key: 'festival', label: 'Possible reason', text: true, format: (v) => v || 'Unexplained' }]} />
            ) : <Empty>No unusual days.</Empty>
          }}
        </Load>
      </Card>
    </div>
  )
}
