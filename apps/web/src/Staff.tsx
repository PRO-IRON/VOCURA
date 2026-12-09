import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, handoffLabels, label, languageLabels, request, stateLabels, type CallDetail, type Snapshot } from './api'

const eventTypes = [
  'call.started', 'call.ended', 'state.changed', 'turn.final', 'intent.classified', 'tool.called', 'tool.completed',
  'safety.triggered', 'escalation.created', 'escalation.delivered', 'escalation.acknowledged', 'escalation.failed',
  'escalation.resolved', 'escalation.connected', 'appointment.mutated', 'notification.sent', 'knowledge.answered',
  'knowledge.abstained', 'knowledge.conflict',
]
const clock = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', second: '2-digit' })
type Filter = 'All calls' | 'Open handoffs' | 'Appointments updated'

export function Staff() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [detail, setDetail] = useState<CallDetail | null>(null)
  const [stream, setStream] = useState('Connecting')
  const [filter, setFilter] = useState<Filter>('All calls')
  const [token, setToken] = useState('')
  const [needsLogin, setNeedsLogin] = useState(false)
  const [error, setError] = useState('')
  const [actionPending, setActionPending] = useState(false)
  const [revision, setRevision] = useState(0)
  const [detailRevision, setDetailRevision] = useState(0)

  useEffect(() => {
    let events: EventSource | undefined
    let active = true
    let refreshTimer: number | undefined
    let highWater = 0
    const controller = new AbortController()

    function pause(message: string) {
      events?.close()
      setStream(message)
    }

    async function refresh() {
      try {
        const next = await request<Snapshot>('/api/staff/snapshot', undefined, controller.signal)
        if (!active) return
        setNeedsLogin(false)
        setSnapshot(next)
        setError('')
        return next
      } catch (problem) {
        if (!active) return
        if (problem instanceof ApiError && problem.status === 401) {
          setNeedsLogin(true)
          setSnapshot(null)
          setDetail(null)
          pause('Sign-in required')
        } else {
          setError(problem instanceof Error ? problem.message : 'Staff service unavailable.')
          setStream('Offline')
        }
      }
    }

    function scheduleRefresh() {
      window.clearTimeout(refreshTimer)
      refreshTimer = window.setTimeout(() => {
        void refresh()
        setDetailRevision(previous => previous + 1)
      }, 250)
    }

    void refresh().then(initial => {
      if (!active || !initial) return
      highWater = initial.cursor
      events = new EventSource(`/api/staff/events?after=${highWater}`)
      events.onopen = () => { if (active) setStream('Live') }
      events.onerror = () => { if (active) { setStream('Reconnecting'); void refresh() } }
      events.addEventListener('stream.reset', () => {
        pause('Refreshing')
        setRevision(previous => previous + 1)
      })
      eventTypes.forEach(type => events?.addEventListener(type, event => {
        const seq = Number(event.lastEventId)
        if (seq > highWater) {
          highWater = seq
          scheduleRefresh()
        }
      }))
    })

    return () => {
      active = false
      controller.abort()
      events?.close()
      window.clearTimeout(refreshTimer)
    }
  }, [revision])

  useEffect(() => {
    if (!selected || needsLogin) return
    const controller = new AbortController()
    void request<CallDetail>(`/api/staff/calls/${selected}`, undefined, controller.signal)
      .then(setDetail)
      .catch(problem => { if (!controller.signal.aborted) setError(problem.message) })
    return () => controller.abort()
  }, [selected, detailRevision, needsLogin])

  async function login(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      await request('/api/staff/session', { token })
      setToken('')
      setRevision(previous => previous + 1)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Sign-in failed.')
    }
  }

  async function acknowledge(escalationId: string) {
    setActionPending(true)
    setError('')
    try {
      await request(`/api/staff/escalations/${escalationId}/ack`, {})
      setDetailRevision(previous => previous + 1)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Acknowledgement failed.')
    } finally {
      setActionPending(false)
    }
  }

  const calls = [...(snapshot?.calls ?? [])].filter(call => {
    if (filter === 'Open handoffs') return call.handoff && call.handoff.status !== 'RESOLVED'
    if (filter === 'Appointments updated') return call.appointment_updated
    return true
  }).sort((a, b) => Number(b.handoff?.level === 'E2' && b.handoff.status !== 'RESOLVED') -
                    Number(a.handoff?.level === 'E2' && a.handoff.status !== 'RESOLVED'))

  return <section className="staff-workspace">
    <div className="staff-heading">
      <div><h1>Staff console</h1>{snapshot && <p>{label(snapshot.role)}</p>}</div>
      <span className={`status-chip ${stream === 'Live' ? 'live' : ''}`} role="status"><i /> {stream}</span>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {needsLogin && <form className="panel login" onSubmit={login}>
      <h2>Staff sign-in</h2>
      <label htmlFor="staff-token">Staff access token</label>
      <div className="inline-form"><input id="staff-token" type="password" value={token} onChange={event => setToken(event.target.value)} />
        <button className="primary" disabled={!token}>Sign in</button></div>
    </form>}
    {snapshot && <>
      <div className="metrics" aria-label="Call overview">
        <div className="panel metric"><span>Active calls</span><strong>{snapshot.counts.active}</strong></div>
        <div className="panel metric"><span>Open escalations</span><strong>{snapshot.counts.open_escalations}</strong></div>
        <div className="panel metric"><span>Appointments updated</span><strong>{snapshot.counts.completed}</strong></div>
        <div className="panel metric"><span>Average wait</span><strong>—</strong></div>
      </div>
      <div className="staff-grid">
        <section className="panel queue" aria-label="Call queue">
          <h2>Call queue</h2>
          <div className="filters" aria-label="Queue filters">
            {(['All calls', 'Open handoffs', 'Appointments updated'] as Filter[]).map(item =>
              <button key={item} aria-pressed={item === filter} onClick={() => setFilter(item)}>{item}</button>)}
          </div>
          {!calls.length && <p>No calls in this view.</p>}
          <ul className="call-list">
            {calls.map(call => <li key={call.call_id}>
              <button className="call-row" aria-pressed={call.call_id === selected} onClick={() => {
                if (call.call_id !== selected) setDetail(null)
                setSelected(call.call_id)
              }}>
                <span><strong>{call.caller_label}</strong><small>{stateLabels[call.state]} · {languageLabels[call.language]}</small></span>
                {call.handoff ? <span className={`tag ${call.handoff.level === 'E2' ? 'urgent' : ''}`}>{call.handoff.level} · {handoffLabels[call.handoff.status]}</span> :
                  <small>{clock.format(new Date(call.started_at))}</small>}
              </button>
            </li>)}
          </ul>
        </section>
        <section className="panel detail" aria-label="Call details">
          {!detail ? <><h2>Call details</h2><p>{selected ? 'Loading call…' : 'Select a call to view its timeline.'}</p></> : <>
            <h2>{detail.caller_label}</h2>
            {detail.handoff && <div className={`handoff-card ${detail.handoff.level === 'E2' ? 'urgent' : ''}`}>
              <strong>{detail.handoff.level} · {handoffLabels[detail.handoff.status]}</strong>
              <p>{detail.handoff.summary} {detail.handoff.reason && `Reason: ${detail.handoff.reason}.`}</p>
              {detail.handoff.exact_phrase && <blockquote>{detail.handoff.exact_phrase}</blockquote>}
              {snapshot.role !== 'front_desk' && ['QUEUED', 'FALLBACK_OPEN'].includes(detail.handoff.status) &&
                <button disabled={actionPending} onClick={() => void acknowledge(detail.handoff!.id)}>Acknowledge</button>}
            </div>}
            <dl className="fields">
              <div><dt>Stage</dt><dd>{stateLabels[detail.state]}</dd></div>
              <div><dt>Verification</dt><dd>{label(detail.verification)}</dd></div>
              <div><dt>Intent</dt><dd>{detail.intent ? label(detail.intent.toLowerCase()) : '—'}</dd></div>
              {Object.entries(detail.extracted_fields).map(([key, value]) => <div key={key}><dt>{label(key)}</dt><dd>{value}</dd></div>)}
            </dl>
            <h3>Audit timeline</h3>
            <ol className="timeline">
              {detail.timeline.map(event => <li key={event.seq}>
                <time dateTime={event.ts}>{clock.format(new Date(event.ts))}</time>
                <span><strong>{label(event.type)}</strong> {typeof event.data.tool === 'string' && <small>{label(event.data.tool)}</small>}
                  {typeof event.data.status === 'string' && <small> · {label(event.data.status.toLowerCase())}</small>}
                  {typeof event.data.state === 'string' && <small> · {stateLabels[event.data.state]}</small>}</span>
              </li>)}
            </ol>
          </>}
        </section>
      </div>
    </>}
  </section>
}
