import { useApi } from '../api'
import { ForecastChart } from '../components/charts'
import { Card, Empty, Load, Stat, Table } from '../components/ui'
import { fullDate, money, percent } from '../format'

const sum = (list) => list.reduce((total, p) => total + p.revenue, 0)

export default function Forecast({ category }) {
  const request = useApi(`/forecast${category ? `?category=${encodeURIComponent(category)}` : ''}`)
  return (
    <Load request={request} lines={10}>
      {(d) => {
        if (!d.ready) {
          return <Card title="Forecast"><Empty>A forecast needs {d.days_needed} full days of sales. There are {d.days_available} so far.</Empty></Card>
        }
        const next = d.forecast.slice(0, 7)
        const best = next.reduce((a, b) => (b.revenue > a.revenue ? b : a))
        return (
          <>
            <div className="stats three">
              <Stat label="Next 7 days, including today" value={money(sum(next))}>
                <span className="change">{money(sum(d.history.slice(-7)))} in the last 7 full days</span></Stat>
              <Stat label="Biggest day" value={fullDate(best.date)}><span className="change">{money(best.revenue)}{best.festival && `, ${best.festival}`}</span></Stat>
              <Stat label="Typical error" value={percent(d.error)}><span className="change">on 4 past weeks it hadn’t seen</span></Stat>
            </div>
            <div className="grid">
              <Card className="full" title={`Revenue forecast${category ? `: ${category}` : ''}`} note="Next 14 days. About 8 in 10 days should fall in the shaded range."
                table={{ rows: d.forecast, columns: [{ key: 'date', label: 'Day', text: true, format: fullDate },
                  { key: 'revenue', label: 'Forecast', format: money }, { key: 'low', label: 'Low', format: money },
                  { key: 'high', label: 'High', format: money }, { key: 'festival', label: 'Festival', text: true, format: (v) => v || '–' }] }}>
                <ForecastChart {...d} />
              </Card>
              <Card className="full" title="Which method won" note="Each method forecast the same 4 past weeks without seeing them. The lowest error is used.">
                <Table rowKey="model" rows={[...d.models].sort((a, b) => a.error - b.error)} columns={[
                  { key: 'model', label: 'Method', text: true, format: (v) => (v === d.model ? <b>{v} (in use)</b> : v) },
                  { key: 'error', label: 'Average error', format: percent }]} />
              </Card>
            </div>
          </>
        )
      }}
    </Load>
  )
}
