import { useState } from 'react'
import { useApi } from '../api'
import { BarList } from '../components/charts'
import { Card, Load } from '../components/ui'
import { formatMetric } from '../format'

const EXAMPLES = ['Top 5 products by profit this month', 'Which hour is busiest?', 'How did Dairy sell last week?',
  'Lowest margin category in the last 30 days', 'What should I reorder?', 'Forecast for Snacks', 'What is bought with Green Tea?']

export default function Ask() {
  const [text, setText] = useState('')
  const [question, setQuestion] = useState('')
  const request = useApi(question && `/ask?q=${encodeURIComponent(question)}`)
  const ask = (q) => { setText(q); setQuestion(q.trim()); if (q.trim() === question) request.reload() }
  return (
    <Card title="Ask about the shop" note="Ask about revenue, profit, margin, orders, stock, forecasts or what sells together.">
      <form className="ask" onSubmit={(e) => { e.preventDefault(); if (text.trim().length > 1) ask(text) }}>
        <input value={text} onChange={(e) => setText(e.target.value)} maxLength={200} aria-label="Your question" placeholder="Which products made the most profit last week?" />
        <button className="button primary">Ask</button>
      </form>
      <div className="examples">{EXAMPLES.map((q) => <button key={q} onClick={() => ask(q)}>{q}</button>)}</div>
      {question && (
        <div aria-live="polite">
          <Load request={request} lines={3}>
            {(d) => (
              <div className="answer">
                <p>{d.answer}</p>
                {d.understood && <small>Understood as: {d.understood}</small>}
                {d.rows.length > 0 && <BarList rows={d.rows} format={(v) => formatMetric(d.metric, v)} />}
              </div>
            )}
          </Load>
        </div>
      )}
    </Card>
  )
}
