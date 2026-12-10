import { incomingAudio, pause } from './audio'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { ApiError, handoffLabels, label, languageLabels, request, stateLabels,
  type Call, type CallDetail, type HandoffStatus, type Role, type Snapshot, type StaffEvent } from './api'
import { Icon } from './icons'

const eventTypes = [
  'call.started', 'call.ended', 'state.changed', 'turn.final', 'intent.classified', 'tool.called', 'tool.completed',
  'safety.triggered', 'escalation.created', 'escalation.delivered', 'escalation.acknowledged', 'escalation.failed',
  'escalation.resolved', 'escalation.connected', 'appointment.mutated', 'notification.sent', 'knowledge.answered',
  'knowledge.abstained', 'knowledge.conflict',
]
const clock = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })
const shortClock = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
type Filter = 'All calls' | 'Open handoffs' | 'Appointments updated'
const OPEN: HandoffStatus[] = ['REQUESTED', 'QUEUED', 'FALLBACK_OPEN', 'ACKNOWLEDGED', 'CONNECTED']
const WAITING: HandoffStatus[] = ['REQUESTED', 'QUEUED', 'FALLBACK_OPEN']
const filterLabels: Record<Filter, string> = { 'All calls': 'All calls', 'Open handoffs': 'Needs staff', 'Appointments updated': 'Appointments' }

const eventLabels: Record<string, string> = {
  'call.started': 'Call started', 'call.ended': 'Call ended', 'state.changed': 'Stage changed', 'turn.final': 'Caller spoke',
  'intent.classified': 'Request understood', 'tool.called': 'Hospital system asked', 'tool.completed': 'Hospital system replied',
  'safety.triggered': 'Safety rule triggered', 'escalation.created': 'Staff requested', 'escalation.delivered': 'Staff alerted',
  'escalation.acknowledged': 'Staff accepted', 'escalation.failed': 'Alert not delivered', 'escalation.resolved': 'Request resolved',
  'escalation.connected': 'Staff connected', 'appointment.mutated': 'Appointment updated', 'notification.sent': 'Notification sent',
  'knowledge.answered': 'Question answered', 'knowledge.abstained': 'Question not answered', 'knowledge.conflict': 'Sources disagreed',
}
function eventTone(type: string) {
  if (type.startsWith('escalation') || type === 'safety.triggered') return 'urgent'
  if (type === 'appointment.mutated' || type === 'notification.sent') return 'success'
  if (type.startsWith('tool') || type.startsWith('knowledge')) return 'system'
  return 'quiet'
}

/* ---- Staff takeover ------------------------------------------------------------------------
   Every takeover action carries the call and escalation the nurse opened, never "the selected
   row" or "the top of the queue", so a queue that reorders mid-click cannot redirect it. */
type Phase = 'idle' | 'requesting' | 'joining' | 'verifying' | 'connected' | 'failed'
type Takeover = { phase: Phase; callId: string; message?: string }
type TakeoverTarget = { callId: string; escalationId: string; callerLabel: string }
type RoomGrant = { attempt: string; call_id: string; room_url: string; room_token: string }

function priority(call: Call) {
  const h = call.handoff
  if (h && OPEN.includes(h.status)) {
    const waiting = WAITING.includes(h.status)
    return h.level === 'E2' ? (waiting ? 0 : 1) : (waiting ? 2 : 3)
  }
  return call.ended_at ? 5 : 4
}
function compareCalls(a: Call, b: Call) {
  const rank = priority(a) - priority(b)
  if (rank) return rank
  const ta = Date.parse(a.started_at), tb = Date.parse(b.started_at)
  return priority(a) <= 3 ? ta - tb : tb - ta  // longest-waiting help first; newest routine first
}
function since(fromIso: string, now: number) {
  const s = Math.max(0, Math.floor((now - Date.parse(fromIso)) / 1000))
  return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${Math.floor(s / 3600)}h ${Math.floor(s / 60) % 60}m`
}

function describe(event: StaffEvent) {
  const d = event.data
  const parts: string[] = []
  if (typeof d.state === 'string') parts.push(stateLabels[d.state] ?? d.state)
  if (typeof d.tool === 'string') parts.push(label(d.tool))
  if (typeof d.status === 'string') parts.push(label(d.status.toLowerCase()))
  if (typeof d.intent === 'string') parts.push(label(d.intent.toLowerCase()))
  if (typeof d.level === 'string' && event.type !== 'escalation.created') parts.push(d.level)
  if (typeof d.category === 'string') parts.push(label(d.category))
  if (typeof d.action === 'string') parts.push(label(d.action))
  return parts.join(', ')
}

/* What a nurse needs first: where the call paused, what triggered it, and anything left unfinished. */
function context(detail: CallDetail) {
  const t = detail.timeline
  const paused = t.find(e => e.type === 'state.changed' && e.data.state === 'S16')
  const pausedAt = typeof paused?.data.previous === 'string' ? stateLabels[paused.data.previous] : undefined
  const at = (type: string) => t.filter(e => e.type === type).at(-1)?.ts
  const open = new Map<string, StaffEvent>()
  let uncertain: string | undefined
  for (const e of t) {
    if (e.type === 'appointment.reconciled') uncertain = undefined
    if (typeof e.data.tool !== 'string') continue
    if (e.type === 'tool.called') open.set(e.data.tool, e)
    if (e.type === 'tool.completed') {
      open.delete(e.data.tool)
      if (typeof e.data.status === 'string' && /timeout|unknown|pending/i.test(e.data.status)) uncertain = e.data.tool
    }
  }
  const pendingTool = uncertain ?? [...open.keys()].at(-1)
  const unclearTurns = t.filter(e => e.type === 'turn.final' && (e.data.text === '' || e.data.empty === true)).length
  return {
    pausedAt, pendingTool, unclearTurns,
    steps: { requested: at('escalation.created'), alerted: at('escalation.delivered'), accepted: at('escalation.acknowledged'),
             connected: at('escalation.connected'), failed: at('escalation.failed'), resolved: at('escalation.resolved') },
  }
}

function HandoffProgress({ status, steps }: { status: HandoffStatus; steps: ReturnType<typeof context>['steps'] }) {
  const rank = { REQUESTED: 0, QUEUED: 1, FALLBACK_OPEN: 1, ACKNOWLEDGED: 2, CONNECTED: 3, RESOLVED: 4 }[status]
  const items: [string, string | undefined][] = [
    ['Requested', steps.requested], ['Alerted', steps.alerted ?? steps.failed], ['Accepted', steps.accepted], ['Connected', steps.connected],
  ]
  return <ol className="handoff-progress" aria-label="Handoff progress">
    {items.map(([name, ts], i) => {
      const state = rank > i ? 'done' : rank === i ? (status === 'FALLBACK_OPEN' && i === 1 ? 'stalled' : 'current') : 'todo'
      return <li key={name} className={state}>
        <span className="dot" aria-hidden="true" />
        <strong>{i === 1 && status === 'FALLBACK_OPEN' ? 'Fallback open' : name}</strong>
        <small>{ts ? shortClock.format(new Date(ts)) : state === 'todo' ? 'Not yet' : state === 'done' ? 'Done' : 'Waiting'}</small>
        <span className="sr-only">{state === 'todo' ? 'not yet' : state === 'done' ? 'done' : 'in progress'}</span>
      </li>
    })}
  </ol>
}

function TakeoverPanel({ target, takeover, onJoin, onCancel, onNoAudio }: {
  target: TakeoverTarget; takeover: Takeover | undefined
  onJoin: () => void; onCancel: () => void; onNoAudio: () => void
}) {
  const phase = takeover?.phase ?? 'idle'
  const who = target.callerLabel
  if (phase === 'idle') return <div className="takeover idle">
    <div>
      <h3>Join the call</h3>
      <p>You will join {who}’s audio. Vocura stays quiet while you are on the call.</p>
    </div>
    <button className="primary" onClick={onJoin}><Icon.Headset size={18} /> Join {who}’s call</button>
  </div>
  if (phase === 'connected') return <div className="takeover connected" role="status">
    <div><h3><Icon.Check size={18} /> Connected to {who}</h3><p>Audio is flowing in both directions. Check that the caller can hear you.</p></div>
    <button className="danger-quiet" onClick={onNoAudio}><Icon.Ear size={18} /> I can’t hear them</button>
  </div>
  if (phase === 'failed') return <div className="takeover failed" role="alert">
    <div>
      <h3><Icon.Alert size={18} /> Couldn’t connect to {who}</h3>
      <p>{takeover?.message ?? 'The audio connection did not complete.'}</p>
      <p>Check the handoff timeline for the latest status and backup route.</p>
    </div>
    <button onClick={onJoin}><Icon.Refresh size={18} /> Try joining again</button>
  </div>
  const order: Phase[] = ['requesting', 'joining', 'verifying']
  const current = order.indexOf(phase)
  return <div className="takeover connecting" role="status" aria-live="polite">
    <div>
      <h3><span className="spinner" aria-hidden="true" /> Connecting to {who}…</h3>
      <ol className="connect-steps">
        {['Audio access issued for this call', 'Joining the call room', 'Checking you can hear each other'].map((step, i) =>
          <li key={step} className={i < current ? 'done' : i === current ? 'current' : 'todo'}>{i < current && <Icon.Check size={14} />}{step}</li>)}
      </ol>
    </div>
    <button className="ghost" onClick={onCancel}>Cancel</button>
  </div>
}

export function Staff() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [detail, setDetail] = useState<CallDetail | null>(null)
  const [stream, setStream] = useState('Connecting')
  const [filter, setFilter] = useState<Filter>('All calls')
  const [token, setToken] = useState('')
  const [needsLogin, setNeedsLogin] = useState(false)
  const [signingIn, setSigningIn] = useState(false)
  const [error, setError] = useState('')
  const [actionPending, setActionPending] = useState(false)
  const [revision, setRevision] = useState(0)
  const [detailRevision, setDetailRevision] = useState(0)
  const [now, setNow] = useState(Date.now())
  const [held, setHeld] = useState<string[] | null>(null)
  const [takeovers, setTakeovers] = useState<Record<string, Takeover>>({})
  const [confirmResolve, setConfirmResolve] = useState<string | null>(null)
  const activeAudio = useRef<AbortController | null>(null)
  const failAudio = useRef<(() => void) | null>(null)
  useEffect(() => () => { failAudio.current?.(); activeAudio.current?.abort() }, [])
  const releaseTimer = useRef<number | undefined>(undefined)
  const joinAttempt = useRef<Record<string, number>>({})
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])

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

  const waitingCount = snapshot?.calls.filter(c => c.handoff && WAITING.includes(c.handoff.status)).length ?? 0
  useEffect(() => {
    function title() {
      document.title = window.location.hash === '#staff'
        ? `${waitingCount ? `(${waitingCount}) ` : ''}Staff console · Vocura` : 'Vocura · Hospital reception'
    }
    title()
    window.addEventListener('hashchange', title)
    return () => window.removeEventListener('hashchange', title)
  }, [waitingCount])

  async function login(event: FormEvent) {
    event.preventDefault()
    setError('')
    setSigningIn(true)
    try {
      await request('/api/staff/session', { token })
      setToken('')
      setRevision(previous => previous + 1)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Sign-in failed.')
    } finally {
      setSigningIn(false)
    }
  }

  async function escalationAction(escalationId: string, action: 'ack' | 'resolve') {
    setActionPending(true)
    setError('')
    try {
      await request(`/api/staff/escalations/${escalationId}/${action}`, {})
      setConfirmResolve(null)
      setDetailRevision(previous => previous + 1)
      // Refresh the queue now rather than waiting for the event stream, so the row matches the detail.
      void request<Snapshot>('/api/staff/snapshot').then(setSnapshot).catch(() => undefined)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : action === 'ack' ? 'Acknowledgement failed.' : 'Could not resolve the request.')
    } finally {
      setActionPending(false)
    }
  }

  function setTakeover(escalationId: string, next: Takeover | null) {
    setTakeovers(previous => {
      const copy = { ...previous }
      if (next) copy[escalationId] = next
      else delete copy[escalationId]
      return copy
    })
  }

  async function joinCall(target: TakeoverTarget) {
    if (activeAudio.current) { setError('Finish the current audio session first.'); return }
    const controller = new AbortController()
    activeAudio.current = controller
    let mediaUrl = ''
    const attempt = (joinAttempt.current[target.escalationId] ?? 0) + 1
    joinAttempt.current[target.escalationId] = attempt
    const stillCurrent = () => joinAttempt.current[target.escalationId] === attempt
    const update = (phase: Phase, message?: string) => { if (stillCurrent()) setTakeover(target.escalationId, { phase, callId: target.callId, message }) }
    update('requesting')
    try {
      // Re-read this exact call. Refuse if its escalation is no longer the one the nurse accepted.
      const fresh = await request<CallDetail>(`/api/staff/calls/${target.callId}`)
      if (fresh.ended_at) throw new Error(`${target.callerLabel} has already hung up. Follow the contact-loss procedure.`)
      if (fresh.handoff?.id !== target.escalationId || fresh.handoff.status !== 'ACKNOWLEDGED')
        throw new Error(`${target.callerLabel}’s request has changed. Review it before joining.`)
      const grant = await request<RoomGrant>(`/api/staff/escalations/${target.escalationId}/room-grant`, {})
      if (grant.call_id !== target.callId) throw new Error('The audio access does not match this call, so you were not joined.')
      if (!stillCurrent()) return
      update('joining')
      if (!grant.attempt) throw new Error('Audio access is incomplete. Please retry.')
      mediaUrl = `/api/staff/calls/${target.callId}/media/${grant.attempt}`
      const { Room, RoomEvent, Track } = await import('livekit-client')
      const room = new Room()
      const players = new Set<HTMLMediaElement>()
      const stop = () => { void room.disconnect(); players.forEach(player => player.remove()) }
      controller.signal.addEventListener('abort', stop, { once: true })
      failAudio.current = () => { controller.abort() }
      try {
        if (controller.signal.aborted) throw new Error('Join cancelled')
        await room.connect(grant.room_url, grant.room_token, { autoSubscribe: false })
        const caller = `caller-${target.callId}`
        const subscribe = () => room.remoteParticipants.get(caller)?.audioTrackPublications.forEach(pub => pub.setSubscribed(true))
        room.on(RoomEvent.TrackPublished, subscribe)
        room.on(RoomEvent.ParticipantConnected, subscribe)
        subscribe()
        await room.startAudio()
        await room.localParticipant.setMicrophoneEnabled(true)
        update('verifying')
        let lastPackets = 0
        let lastProgress = Date.now()
        let player: HTMLMediaElement | undefined
        let reported = false
        while (!controller.signal.aborted) {
          const pub = room.remoteParticipants.get(caller)?.getTrackPublication(Track.Source.Microphone)
          const track = pub?.audioTrack
          if (room.state === 'disconnected') throw new Error('The audio room disconnected.')
          if (track) {
            if (!player) { player = track.attach(); players.add(player); await player.play() }
            const count = await incomingAudio(track, player)
            if (count > lastPackets) {
              lastProgress = Date.now()
              if (lastPackets > 0 && !reported) {
                await request(mediaUrl + '/received', {})
                reported = true
              }
            }
            lastPackets = count
          }
          const current = await request<{ status: HandoffStatus }>(mediaUrl)
          if (current.status === 'CONNECTED') update('connected')
          if (Date.now() - lastProgress > 20000) throw new Error('Caller audio has not arrived.')
          await pause(800)
        }
        throw new Error('Audio session stopped.')
      } finally {
        controller.signal.removeEventListener('abort', stop)
        stop()
      }
    } catch (problem) {
      if (mediaUrl) await request(mediaUrl + '/failed', {}).catch(() => undefined)
      update('failed', problem instanceof Error ? problem.message : 'The audio connection did not complete.')
    }
    finally {
      if (activeAudio.current === controller) activeAudio.current = null
      failAudio.current = null
    }
  }

  function cancelJoin(escalationId: string) {
    activeAudio.current?.abort()
    joinAttempt.current[escalationId] = (joinAttempt.current[escalationId] ?? 0) + 1
    setTakeover(escalationId, null)
  }

  /* Hold the queue order while the pointer is over it, so a row cannot move under a click.
     The hold lifts when the pointer leaves or rests for three seconds. */
  function holdQueue(ids: string[]) {
    setHeld(previous => previous ?? ids)
    window.clearTimeout(releaseTimer.current)
    releaseTimer.current = window.setTimeout(() => setHeld(null), 3000)
  }
  function releaseQueue() {
    window.clearTimeout(releaseTimer.current)
    setHeld(null)
  }

  const sorted = useMemo(() => [...(snapshot?.calls ?? [])].filter(call => {
    if (filter === 'Open handoffs') return call.handoff && call.handoff.status !== 'RESOLVED'
    if (filter === 'Appointments updated') return call.appointment_updated
    return true
  }).sort(compareCalls), [snapshot, filter])
  const calls = held ? [...sorted].sort((a, b) => {
    const ia = held.indexOf(a.call_id), ib = held.indexOf(b.call_id)
    return (ia < 0 ? Infinity : ia) - (ib < 0 ? Infinity : ib)
  }) : sorted
  const heldChanges = held ? calls.filter((call, i) => sorted[i]?.call_id !== call.call_id).length : 0

  const urgent = (snapshot?.calls ?? []).filter(c => c.handoff?.level === 'E2' && WAITING.includes(c.handoff.status) && c.call_id !== selected)
    .sort(compareCalls)
  const role: Role | undefined = snapshot?.role
  const canAct = role === 'nurse' || role === 'supervisor'
  const view = detail && detail.call_id === selected ? detail : null
  const ctx = view ? context(view) : null

  function select(callId: string) {
    if (callId !== selected) { activeAudio.current?.abort(); setDetail(null); setConfirmResolve(null) }
    setSelected(callId)
  }

  if (needsLogin) return <section className="staff-workspace signed-out">
    <form className="signin" onSubmit={login}>
      <span className="signin-icon"><Icon.Lock size={22} /></span>
      <h1>Staff sign-in</h1>
      <p>Sign in to see the call queue and respond to patients who asked for help. Your role decides which call details you can see.</p>
      {error && <p className="notice error" role="alert"><Icon.Alert size={18} /> {error}</p>}
      <label htmlFor="staff-token">Staff access token</label>
      <input id="staff-token" type="password" autoComplete="current-password" value={token} onChange={event => setToken(event.target.value)} />
      <button className="primary" disabled={!token || signingIn}>{signingIn ? 'Signing in…' : 'Sign in'}</button>
      <p className="signin-note"><Icon.Shield size={16} /> Exact caller words are shown to nurses and supervisors only, and each view is audited.</p>
    </form>
  </section>

  return <section className="staff-workspace">
    <header className="console-head">
      <div className="console-title">
        <h1>Staff console</h1>
        {role && <span className="role-chip"><Icon.Person size={16} /> {label(role)}</span>}
      </div>
      <div className="console-status">
        <span className={`stream-chip ${stream === 'Live' ? 'live' : stream === 'Offline' ? 'offline' : ''}`} role="status"><i aria-hidden="true" /> {stream}</span>
        <time className="console-clock">{shortClock.format(new Date(now))} IST</time>
      </div>
    </header>
    {error && <p className="notice error" role="alert"><Icon.Alert size={18} /> {error}</p>}
    {!snapshot && !error && <p className="loading-line">Loading the call queue…</p>}

    {snapshot && <>
      {urgent.length > 0 && <div className="urgent-banner" role="alert">
        <Icon.Alert size={22} />
        <p><strong>{urgent[0].caller_label} needs urgent help</strong>
          <span>{handoffLabels[urgent[0].handoff!.status]}, waiting {since(urgent[0].started_at, now)}{urgent.length > 1 ? `. ${urgent.length - 1} more urgent waiting.` : '.'}</span></p>
        <button onClick={() => select(urgent[0].call_id)}>View call</button>
      </div>}

      <dl className="metrics" aria-label="Call overview">
        <div><dt>Active calls</dt><dd>{snapshot.counts.active}</dd></div>
        <div className={snapshot.counts.open_escalations ? 'attention' : ''}><dt>Open staff requests</dt><dd>{snapshot.counts.open_escalations}</dd></div>
        <div><dt>Appointments updated</dt><dd>{snapshot.counts.completed}</dd></div>
        <div><dt>Average wait</dt><dd title="Wait-time telemetry is not available yet">—</dd></div>
      </dl>

      <div className="staff-grid">
        <section className="queue" aria-label="Call queue">
          <div className="queue-head">
            <h2>Calls <span className="count">{calls.length}</span></h2>
            <div className="filters" role="group" aria-label="Queue filters">
              {(['All calls', 'Open handoffs', 'Appointments updated'] as Filter[]).map(item =>
                <button key={item} aria-pressed={item === filter} onClick={() => setFilter(item)}>{filterLabels[item]}</button>)}
            </div>
          </div>
          <p className={`hold-note ${held ? 'on' : ''}`} aria-hidden={!held}>
            <Icon.Pause size={14} /> Order held while you choose{heldChanges ? `, ${heldChanges} ${heldChanges === 1 ? 'row' : 'rows'} will move` : ''}
          </p>
          {!calls.length && <div className="empty"><p>{filter === 'All calls' ? 'No calls yet. New calls appear here as they arrive.' : 'No calls match this filter.'}</p></div>}
          <ul className="call-list" onPointerMove={() => holdQueue(sorted.map(c => c.call_id))} onPointerLeave={releaseQueue}>
            {calls.map(call => {
              const h = call.handoff
              const open = h && OPEN.includes(h.status)
              const tone = open ? (h.level === 'E2' ? 'urgent' : 'help') : call.ended_at ? 'ended' : 'routine'
              return <li key={call.call_id}>
                <button className={`call-row ${tone}`} aria-pressed={call.call_id === selected} onClick={() => select(call.call_id)}>
                  <span className="row-main">
                    <strong>{call.caller_label}</strong>
                    <span className="row-sub">{call.intent ? label(call.intent.toLowerCase()) : 'Request not known yet'}</span>
                    <span className="row-meta">{stateLabels[call.state] ?? call.state}<span aria-hidden="true">, </span>{languageLabels[call.language]}</span>
                  </span>
                  <span className="row-side">
                    {h ? <span className={`pill ${h.level === 'E2' && open ? 'urgent' : open ? 'help' : 'quiet'} ${h.status === 'FALLBACK_OPEN' ? 'pending' : ''}`}>
                      <b>{h.level}</b> {handoffLabels[h.status]}</span> : null}
                    <small>{call.ended_at ? `Ended ${shortClock.format(new Date(call.ended_at))}` : <><Icon.Clock size={13} /> {since(call.started_at, now)}</>}</small>
                  </span>
                </button>
              </li>
            })}
          </ul>
        </section>

        <section className="detail" aria-label="Call details">
          {!view ? <div className="empty detail-empty">
            <Icon.Headset size={28} />
            <h2>Call details</h2>
            <p>{selected ? 'Loading call…' : 'Select a call to see what happened, what the patient was doing and what to do next.'}</p>
          </div> : <>
            <header className="detail-head">
              <div>
                <h2>{view.caller_label}</h2>
                <p className="detail-meta">
                  <span>{languageLabels[view.language]}</span>
                  <span>Started {clock.format(new Date(view.started_at))}</span>
                  <span>{view.ended_at ? `Ended ${clock.format(new Date(view.ended_at))}` : `On call ${since(view.started_at, now)}`}</span>
                  <span className={`verify ${view.verification === 'verified' ? 'ok' : ''}`}><Icon.Shield size={14} /> {label(view.verification)}</span>
                </p>
              </div>
              {view.ended_at && <span className="pill quiet">Call ended</span>}
            </header>

            {view.handoff && <article className={`handoff-card ${view.handoff.level === 'E2' ? 'urgent' : 'help'} ${view.handoff.status === 'RESOLVED' ? 'resolved' : ''}`}>
              <div className="handoff-top">
                <span className={`level ${view.handoff.level === 'E2' ? 'urgent' : 'help'}`}>{view.handoff.level === 'E2' ? 'E2 urgent' : 'E1 staff requested'}</span>
                <strong className="handoff-status">{handoffLabels[view.handoff.status]}</strong>
              </div>

              <div className="handoff-why">
                <h3>What happened</h3>
                <p>{view.handoff.summary}{ctx?.pausedAt && ` Paused at ${ctx.pausedAt.toLowerCase()}.`}{view.handoff.reason && ` Reason: ${view.handoff.reason}.`}</p>
                {view.handoff.exact_phrase && <blockquote><span className="sr-only">Caller said: </span>“{view.handoff.exact_phrase}”<cite>Caller’s words, transcribed</cite></blockquote>}
                {!canAct && <p className="restricted"><Icon.Lock size={14} /> Exact words are visible to nurses and supervisors.</p>}
              </div>

              {(ctx?.pendingTool || ctx?.unclearTurns || view.ended_at) && <ul className="flags">
                {ctx?.pendingTool && <li className="pending"><Icon.Clock size={16} /> {label(ctx.pendingTool)} outcome pending. Check the hospital record before telling anyone it failed.</li>}
                {!!ctx?.unclearTurns && <li className="pending"><Icon.MicOff size={16} /> {ctx.unclearTurns} speech {ctx.unclearTurns === 1 ? 'attempt' : 'attempts'} produced no usable words.</li>}
                {view.ended_at && OPEN.includes(view.handoff.status) && <li className="urgent"><Icon.PhoneOff size={16} /> Caller disconnected with this request still open. Follow the hospital’s contact-loss procedure before calling back.</li>}
              </ul>}

              <HandoffProgress status={view.handoff.status} steps={ctx!.steps} />

              <div className="next-action">
                <h3>Next step</h3>
                {view.handoff.status === 'RESOLVED' ? <p>This request is resolved. No action needed.</p>
                  : !canAct ? <p>A nurse or supervisor needs to accept this request. Front desk staff can see the queue but cannot accept.</p>
                  : view.handoff.status === 'REQUESTED' ? <p>Waiting for the request to reach the staff queue.</p>
                  : WAITING.includes(view.handoff.status) ? <div className="action-row">
                      <p>Accept this request so the caller knows a person has it. Accepting does not connect the call.</p>
                      <button className="primary" disabled={actionPending} onClick={() => void escalationAction(view.handoff!.id, 'ack')}>
                        <Icon.Check size={18} /> Acknowledge {view.caller_label}</button>
                    </div>
                  : <>
                    {!view.ended_at && ((view.handoff.status === 'ACKNOWLEDGED' || view.handoff.status === 'CONNECTED') && (!view.handoff.owner_role || view.handoff.owned_here)) && <TakeoverPanel
                      target={{ callId: view.call_id, escalationId: view.handoff.id, callerLabel: view.caller_label }}
                      takeover={takeovers[view.handoff.id]}
                      onJoin={() => void joinCall({ callId: view.call_id, escalationId: view.handoff!.id, callerLabel: view.caller_label })}
                      onCancel={() => cancelJoin(view.handoff!.id)}
                      onNoAudio={() => failAudio.current?.()} />}
                    {view.handoff.owner_role && <p>Accepted by {view.handoff.owned_here ? 'you' : 'another ' + label(view.handoff.owner_role)}.</p>}
                    {confirmResolve === view.handoff.id ? <div className="confirm-row">
                      <p>Mark {view.caller_label}’s request as resolved? It will leave the open queue.</p>
                      <button className="primary" disabled={actionPending} onClick={() => void escalationAction(view.handoff!.id, 'resolve')}>Yes, resolve</button>
                      <button className="ghost" onClick={() => setConfirmResolve(null)}>Keep open</button>
                    </div> : <button className="ghost resolve" onClick={() => setConfirmResolve(view.handoff!.id)}>Mark resolved</button>}
                  </>}

              </div>
            </article>}

            {!view.handoff && <p className="calm-note"><Icon.Check size={18} /> No staff action needed. Vocura is handling this call.</p>}

            <section className="facts" aria-label="Call facts">
              <h3>Call facts</h3>
              <dl className="fields">
                <div><dt>Request</dt><dd>{view.intent ? label(view.intent.toLowerCase()) : 'Not known yet'}</dd></div>
                <div><dt>Current stage</dt><dd>{stateLabels[view.state] ?? view.state}</dd></div>
                <div><dt>Identity</dt><dd>{label(view.verification)}</dd></div>
                <div><dt>Appointment</dt><dd>{view.appointment_updated ? 'Updated' : 'No change'}</dd></div>
                {Object.entries(view.extracted_fields).map(([key, value]) => <div key={key}><dt>{label(key)}</dt><dd>{value}</dd></div>)}
              </dl>
            </section>

            <section aria-label="Audit timeline">
              <h3>Audit timeline</h3>
              <ol className="timeline">
                {view.timeline.map(event => <li key={event.seq} className={eventTone(event.type)}>
                  <time dateTime={event.ts}>{clock.format(new Date(event.ts))}</time>
                  <span className="tl-dot" aria-hidden="true" />
                  <span><strong>{eventLabels[event.type] ?? label(event.type)}</strong>{describe(event) && <small>{describe(event)}</small>}</span>
                </li>)}
              </ol>
            </section>
          </>}
        </section>
      </div>
    </>}
  </section>
}
