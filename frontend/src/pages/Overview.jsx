import { useEffect, useState } from 'react'
import { useApi } from '../api'
import { BarList, BasketChart, Heatmap, TrendChart } from '../components/charts'
import { Card, Change, Empty, Load, Stat } from '../components/ui'
import { fullDate, hourOf, money, number, percent, shopTime, shopToday } from '../format'

const BEFORE = { today: 'vs same time yesterday', '7d': 'vs week before', '30d': 'vs 30 days before', '90d': 'vs 90 days before' }

function Feed({ live }) {
  const recent = useApi('/recent')
  const seen = new Set(live.map((s) => s.order_id))
  const sales = [...live, ...(recent.data || []).filter((s) => !seen.has(s.order_id))].slice(0, 12)
  return (
    <Load request={recent} lines={8}>
      {() => (sales.length ? (
        <ol className="feed">
          {sales.map((s) => (
            <li key={s.order_id} className={seen.has(s.order_id) ? 'new' : undefined}>
              <time>{shopTime(s.time)}</time>
              <span>{s.items.map((i) => (i.units > 1 ? `${i.units} × ${i.name}` : i.name)).join(', ')}</span>
              <b>{money(s.total)}</b>
            </li>
          ))}
        </ol>
      ) : <Empty>No sales in the last two days.</Empty>)}
    </Load>
  )
}

export default function Overview({ query, range, category, setCategory, live, tick }) {
  const request = useApi(`/overview?${query}`)
  const hours = useApi(`/busy-hours${category ? `?category=${encodeURIComponent(category)}` : ''}`)
  const { reload } = request
  const [first] = useState(tick)
  useEffect(() => { if (tick !== first) reload() }, [tick, first, reload])
  // A day that has just begun would look like a crash, so chart complete days.
  const { unit, points = [] } = request.data?.trend || {}
  const today = unit === 'day' ? points.find((p) => p.slot.startsWith(shopToday())) : null
  const suffix = BEFORE[range] || 'vs period before'

  return (
    <>
      <Load request={request}>
        {({ summary: s }) => (
          <div className="stats">
            <Stat label="Revenue" value={money(s.revenue)}><Change value={s.change.revenue} suffix={suffix} /></Stat>
            <Stat label="Gross profit" value={money(s.profit)}><Change value={s.change.profit} suffix={suffix} /></Stat>
            <Stat label="Margin" value={percent(s.margin)}><Change value={s.change.margin} unit=" pts" suffix={suffix} /></Stat>
            <Stat label="Orders" value={number(s.orders)}><Change value={s.change.orders} suffix={suffix} /></Stat>
            <Stat label="Average order" value={money(s.aov)}><Change value={s.change.aov} suffix={suffix} /></Stat>
          </div>
        )}
      </Load>
      <div className="grid">
        <Card className="wide" title="Revenue" note={unit === 'hour' ? 'By hour, shop time' : `Complete days${today ? `. Today so far: ${money(today.revenue)}` : ''}`}
          table={request.data && {
            rows: request.data.trend.points,
            columns: [{ key: 'slot', label: 'Time', text: true, format: request.data.trend.unit === 'hour' ? hourOf : fullDate },
              { key: 'revenue', label: 'Revenue', format: money }, { key: 'profit', label: 'Profit', format: money },
              { key: 'orders', label: 'Orders', format: number }, { key: 'previous', label: 'Period before', format: money }],
          }}>
          <Load request={request} lines={6}>{(d) => <TrendChart unit={d.trend.unit} points={d.trend.points.filter((p) => p !== today)} />}</Load>
        </Card>
        <Card title="Latest sales" note="New ones appear as they happen"><Feed live={live} /></Card>
        <Card title="Categories" note="Select one to filter the whole page">
          <Load request={request}>
            {(d) => (d.categories.length ? (
              <BarList format={money} selected={category} onSelect={(c) => setCategory(c === category ? '' : c)}
                rows={d.categories.map((c) => ({ name: c.category, value: c.revenue, change: c.change }))} />
            ) : <Empty>No sales in this period yet.</Empty>)}
          </Load>
        </Card>
        <Card title="Busy hours" note="Average orders in each hour, last 4 weeks">
          <Load request={hours}>{(d) => (d.length ? <Heatmap data={d} /> : <Empty>Needs a few days of sales.</Empty>)}</Load>
        </Card>
        <Card title="Basket size" note="Different products per order, all categories"
          table={request.data && { rows: request.data.baskets, columns: [{ key: 'items', label: 'Products' }, { key: 'orders', label: 'Orders', format: number }] }}>
          <Load request={request}>{(d) => <BasketChart data={d.baskets} />}</Load>
        </Card>
      </div>
    </>
  )
}
