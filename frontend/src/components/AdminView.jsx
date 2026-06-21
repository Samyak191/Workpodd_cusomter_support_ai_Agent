import { useState, useEffect, useCallback } from 'react'
import './AdminView.css'

const STATUS_META = {
  approved: { label: 'Approved', cls: 'green' },
  denied: { label: 'Denied', cls: 'red' },
  escalate: { label: 'Escalated', cls: 'amber' },
}

function decisionMeta(decisionRaw) {
  if (!decisionRaw) return { label: 'Pending', cls: 'amber' }
  const lower = decisionRaw.toLowerCase()
  if (lower.startsWith('approved')) return STATUS_META.approved
  if (lower.startsWith('denied')) return STATUS_META.denied
  return { label: decisionRaw, cls: 'blue' }
}

export default function AdminView() {
  const [refunds, setRefunds] = useState([])
  const [customers, setCustomers] = useState([])
  const [loadingData, setLoadingData] = useState(true)
  const [activeTab, setActiveTab] = useState('refunds')

  // Live trace tester
  const [traceSessionId, setTraceSessionId] = useState(null)
  const [traceInput, setTraceInput] = useState('')
  const [traceLogs, setTraceLogs] = useState([])
  const [traceRunning, setTraceRunning] = useState(false)

  const loadData = useCallback(async () => {
    setLoadingData(true)
    try {
      const [refundsRes, customersRes] = await Promise.all([
        fetch('/admin/refunds'),
        fetch('/admin/customers'),
      ])
      setRefunds(await refundsRes.json())
      setCustomers(await customersRes.json())
    } catch (err) {
      console.error('Failed to load admin data', err)
    } finally {
      setLoadingData(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  async function runTrace() {
    const text = traceInput.trim()
    if (!text || traceRunning) return

    setTraceRunning(true)
    setTraceLogs((prev) => [...prev, { type: 'input', content: text }])

    try {
      const res = await fetch('/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, session_id: traceSessionId }),
      })
      const data = await res.json()
      setTraceSessionId(data.session_id)
      setTraceLogs((prev) => [...prev, ...data.reasoning_logs, { type: 'final', content: data.response }])
      loadData()
    } catch (err) {
      setTraceLogs((prev) => [...prev, { type: 'error', error: 'Request failed: ' + err.message }])
    } finally {
      setTraceRunning(false)
      setTraceInput('')
    }
  }

  return (
    <div className="admin-view">
      <aside className="admin-sidebar">
        <h2 className="admin-title">Admin Dashboard</h2>
        <p className="admin-subtitle">Live agent reasoning &amp; refund records</p>

        <nav className="admin-tabs">
          <button
            className={`admin-tab-btn ${activeTab === 'refunds' ? 'active' : ''}`}
            onClick={() => setActiveTab('refunds')}
          >
            Refund Requests
            <span className="count-pill">{refunds.length}</span>
          </button>
          <button
            className={`admin-tab-btn ${activeTab === 'customers' ? 'active' : ''}`}
            onClick={() => setActiveTab('customers')}
          >
            Customers
            <span className="count-pill">{new Set(customers.map(c => c.customer_id)).size}</span>
          </button>
        </nav>

        <button className="refresh-btn" onClick={loadData} disabled={loadingData}>
          {loadingData ? 'Refreshing…' : 'Refresh data'}
        </button>
      </aside>

      <section className="admin-content">
        {activeTab === 'refunds' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Request</th>
                  <th>Order</th>
                  <th>Customer</th>
                  <th>Product</th>
                  <th>Amount</th>
                  <th>Reason</th>
                  <th>Decision</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {refunds.length === 0 && !loadingData && (
                  <tr><td colSpan={8} className="empty-cell">No refund requests yet. Use the trace tester to generate some.</td></tr>
                )}
                {refunds.map((r) => {
                  const meta = decisionMeta(r.decision)
                  return (
                    <tr key={r.request_id}>
                      <td className="mono faint">{r.request_id}</td>
                      <td className="mono">{r.order_id}</td>
                      <td>{r.customer_name}</td>
                      <td>{r.product}</td>
                      <td className="mono">₹{r.amount.toLocaleString()}</td>
                      <td className="reason-cell">{r.reason}</td>
                      <td><span className={`pill ${meta.cls}`}>{meta.label}</span></td>
                      <td className="mono faint">{new Date(r.created_at).toLocaleString()}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        {activeTab === 'customers' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Customer</th>
                  <th>VIP</th>
                  <th>Order</th>
                  <th>Product</th>
                  <th>Category</th>
                  <th>Amount</th>
                  <th>Status</th>
                  <th>Purchased</th>
                </tr>
              </thead>
              <tbody>
                {customers.map((c, i) => (
                  <tr key={`${c.customer_id}-${c.order_id}-${i}`}>
                    <td>{c.name}</td>
                    <td>{c.is_vip ? <span className="pill amber">VIP</span> : <span className="faint">—</span>}</td>
                    <td className="mono">{c.order_id}</td>
                    <td>{c.product}</td>
                    <td>{c.category}</td>
                    <td className="mono">₹{c.amount.toLocaleString()}</td>
                    <td className="faint">{c.status}</td>
                    <td className="mono faint">{c.purchase_date}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="trace-panel">
          <div className="trace-header">
            <h3>Live Reasoning Trace</h3>
            <p>Send a test message and watch the agent's tool calls and decisions in real time.</p>
          </div>

          <div className="trace-log" aria-live="polite">
            {traceLogs.length === 0 && (
              <p className="trace-empty">No trace yet — send a message below to start a run.</p>
            )}
            {traceLogs.map((log, i) => <TraceLine key={i} log={log} />)}
          </div>

          <div className="trace-input-row">
            <input
              value={traceInput}
              onChange={(e) => setTraceInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && runTrace()}
              placeholder="e.g. Refund for ORD007, jeans don't fit"
            />
            <button onClick={runTrace} disabled={!traceInput.trim() || traceRunning}>
              {traceRunning ? 'Running…' : 'Run'}
            </button>
          </div>
        </div>
      </section>
    </div>
  )
}

function TraceLine({ log }) {
  if (log.type === 'input') {
    return (
      <div className="trace-line input">
        <span className="trace-dot gray" />
        <span className="trace-label">user</span>
        <span className="trace-text">{log.content}</span>
      </div>
    )
  }

  if (log.type === 'final') {
    return (
      <div className="trace-line final">
        <span className="trace-dot green" />
        <span className="trace-label">response</span>
        <span className="trace-text">{log.content}</span>
      </div>
    )
  }

  if (log.type === 'error' || log.type === 'tool_error') {
    return (
      <div className="trace-line error">
        <span className="trace-dot red" />
        <span className="trace-label">{log.type === 'tool_error' ? log.tool_name : 'error'}</span>
        <span className="trace-text">{log.error || log.result}</span>
      </div>
    )
  }

  if (log.type === 'agent') {
    return (
      <div className="trace-line agent">
        <span className="trace-dot blue" />
        <span className="trace-label">agent</span>
        <span className="trace-text">
          {log.tool_calls && log.tool_calls.length > 0
            ? log.tool_calls.map((tc, i) => (
                <span key={i} className="tool-call-chip">
                  {tc.name.replace('tool_', '')}({Object.entries(tc.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(', ')})
                </span>
              ))
            : log.content || '(reasoning step)'}
        </span>
      </div>
    )
  }

  if (log.type === 'tool') {
    return (
      <div className="trace-line tool">
        <span className="trace-dot green" />
        <span className="trace-label">{log.tool_name?.replace('tool_', '')}</span>
        <span className="trace-text mono">{log.result}</span>
      </div>
    )
  }

  return null
}
