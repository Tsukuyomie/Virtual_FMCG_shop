import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { Change } from './ui'
import { fullDate, hourOf, money, number, shortDate, shortMoney } from '../format'

const axis = { axisLine: false, tickLine: false, tick: { fill: 'var(--muted)', fontSize: 12 } }
const margin = { top: 8, right: 8, bottom: 0, left: 0 }

/** Round axis steps such as 0, 50K, 1L instead of 0, 95K, 1.9L. */
function scale(max) {
  const rough = (max || 1) / 4
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= rough)
  const count = Math.ceil((max || 1) / step)
  return { ticks: Array.from({ length: count + 1 }, (_, i) => i * step), domain: [0, count * step] }
}

function Tip({ active, payload, title, lines }) {
  if (!active || !payload?.length) return null
  const point = payload[0].payload
  return (
    <div className="tip">
      <strong>{title(point)}</strong>
      {lines(point).filter(Boolean).map(([name, value, color]) => (
        <div key={name}><span className="key" style={{ background: color || 'transparent' }} />{name}<b>{value}</b></div>
      ))}
    </div>
  )
}

export function Legend({ items }) {
  return (
    <ul className="legend">
      {items.map(([name, color]) => <li key={name}><span className="key" style={{ background: color }} />{name}</li>)}
    </ul>
  )
}

export function TrendChart({ unit, points }) {
  const label = unit === 'hour' ? hourOf : shortDate
  const compare = points.some((p) => p.previous != null)
  const max = Math.max(...points.flatMap((p) => [p.revenue, p.previous || 0]))
  return (
    <>
      {compare && <Legend items={[['This period', 'var(--series-1)'], ['Period before', 'var(--baseline)']]} />}
      <ResponsiveContainer width="100%" height={280}>
        <ComposedChart data={points} margin={margin} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis dataKey="slot" tickFormatter={label} minTickGap={28} {...axis} />
          <YAxis {...scale(max)} tickFormatter={shortMoney} width={56} {...axis} />
          <Tooltip cursor={{ stroke: 'var(--muted)' }} content={<Tip
            title={(p) => (unit === 'hour' ? hourOf(p.slot) : fullDate(p.slot))}
            lines={(p) => [['Revenue', money(p.revenue), 'var(--series-1)'],
              p.previous != null && ['Period before', money(p.previous), 'var(--baseline)'],
              ['Profit', money(p.profit)], ['Orders', number(p.orders)]]} />} />
          {compare && <Line dataKey="previous" stroke="var(--baseline)" strokeWidth={2} dot={false} isAnimationActive={false} />}
          <Area dataKey="revenue" stroke="var(--series-1)" strokeWidth={2} fill="var(--series-1)" fillOpacity={0.1}
            dot={points.length === 1} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </>
  )
}

export function ForecastChart({ history, forecast }) {
  const last = history.at(-1)
  const points = [
    ...history.map((p) => ({ date: p.date, actual: p.revenue })),
    ...forecast.map((p) => ({ date: p.date, expected: p.revenue, range: [p.low, p.high], festival: p.festival })),
  ]
  const max = Math.max(...points.map((p) => p.range?.[1] ?? p.actual))
  // Join the two lines at the last real day.
  points[history.length - 1] = { ...points[history.length - 1], expected: last.revenue, range: [last.revenue, last.revenue], joint: true }
  return (
    <>
      <Legend items={[['Actual', 'var(--series-1)'], ['Forecast', 'var(--series-2)'], ['Likely range', 'var(--series-2-soft)']]} />
      <ResponsiveContainer width="100%" height={320}>
        <ComposedChart data={points} margin={margin} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={32} {...axis} />
          <YAxis {...scale(max)} tickFormatter={shortMoney} width={56} {...axis} />
          <Tooltip cursor={{ stroke: 'var(--muted)' }} content={<Tip title={(p) => fullDate(p.date)}
            lines={(p) => [p.actual != null && ['Actual', money(p.actual), 'var(--series-1)'],
              p.expected != null && !p.joint && ['Forecast', money(p.expected), 'var(--series-2)'],
              p.range && !p.joint && ['Likely range', `${shortMoney(p.range[0])} to ${shortMoney(p.range[1])}`],
              p.festival && ['Festival', p.festival]]} />} />
          <Area dataKey="range" stroke="none" fill="var(--series-2-soft)" fillOpacity={1} isAnimationActive={false} activeDot={false} />
          <Line dataKey="actual" stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line dataKey="expected" stroke="var(--series-2)" strokeWidth={2} dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </>
  )
}

export function BasketChart({ data }) {
  const total = data.reduce((sum, r) => sum + r.orders, 0)
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={margin} accessibilityLayer>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="items" {...axis} />
        <YAxis {...scale(Math.max(...data.map((r) => r.orders)))} tickFormatter={number} width={56} {...axis} />
        <Tooltip cursor={{ fill: 'var(--hover)' }} content={<Tip
          title={(p) => `${p.items} product${p.items > 1 ? 's' : ''}`}
          lines={(p) => [['Orders', number(p.orders), 'var(--series-1)'], ['Share', `${(p.orders / total * 100).toFixed(1)}%`]]} />} />
        <Bar dataKey="orders" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

/** Horizontal bars with their values written out. Rows can be buttons. */
export function BarList({ rows, format, selected, onSelect }) {
  const max = Math.max(...rows.map((r) => r.value), 0) || 1
  return (
    <ul className="bars">
      {rows.map((r) => {
        const Row = onSelect ? 'button' : 'div'
        return (
          <li key={r.name}>
            <Row className="bar-row" {...(onSelect && { onClick: () => onSelect(r.name), 'aria-pressed': selected === r.name })}>
              <span className="bar-name">{r.name}</span>
              <span className="bar-value">{format(r.value)}{r.change !== undefined && <Change value={r.change} />}</span>
              <span className="bar-track"><span className={selected && selected !== r.name ? 'dim' : ''}
                style={{ width: `${Math.max(r.value / max, 0.004) * 100}%` }} /></span>
            </Row>
          </li>
        )
      })}
    </ul>
  )
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function Heatmap({ data }) {
  const at = new Map(data.map((r) => [`${r.weekday}-${r.hour}`, r.orders]))
  const max = Math.max(...data.map((r) => r.orders), 1)
  return (
    <>
      <div className="heatmap-wrap" tabIndex={0} role="group" aria-label="Average orders by weekday and hour, scrollable">
        <div className="heatmap">
          <span />
          {Array.from({ length: 24 }, (_, h) => <span key={h} className="heat-hour">{h % 3 === 0 ? h : ''}</span>)}
          {DAYS.map((day, d) => [
            <span key={day} className="heat-day">{day}</span>,
            ...Array.from({ length: 24 }, (_, h) => {
              const value = at.get(`${d + 1}-${h}`) || 0
              return <span key={`${day}${h}`} className="heat-cell" title={`${day} ${h}:00, about ${number(value)} orders`}
                style={{ '--level': value / max }} />
            }),
          ])}
        </div>
      </div>
      <div className="heat-scale"><span>0</span><i /><span>{number(max)} orders an hour</span></div>
    </>
  )
}
