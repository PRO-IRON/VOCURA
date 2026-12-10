import { incomingAudio, pause } from './audio'
import type { Room } from 'livekit-client'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { handoffLabels, request, type CallStart, type HandoffStatus, type Language, type Mode, type TurnResult } from './api'
import { Icon } from './icons'

type Caption = { key: string; speaker: string; text: string; interim?: boolean }
type Ended = { seconds: number; handoff: HandoffStatus | null; at: Date }
type TextSize = 'regular' | 'large'

/* Wording that tells callers who actually received their request. The hospital must approve
   this copy (and the emergency number) before use with real callers; see docs/UI_UX.md. */
export const EMERGENCY_NOTE = 'Requesting staff alerts this hospital’s team. It does not send an ambulance. If someone is in danger right now, call 112.'

const helpCopy: Record<HandoffStatus, { title: string; body: string }> = {
  REQUESTED: { title: 'Sending your request', body: 'Your request is on its way to hospital staff.' },
  QUEUED: { title: 'Hospital staff have your request', body: 'Please keep this screen open. A staff member needs to accept it before they can join.' },
  ACKNOWLEDGED: { title: 'A staff member accepted', body: 'They have your request but have not joined this call yet. Keep this screen open.' },
  CONNECTED: { title: 'You are connected to staff', body: 'A staff member is on this call with you now.' },
  FALLBACK_OPEN: { title: 'Still waiting for staff', body: 'A staff audio connection is unavailable. Your request is open for the backup team.' },
  RESOLVED: { title: 'Request closed by staff', body: 'Staff have closed this request. You can ask for help again at any time.' },
}
const helpRank: Record<HandoffStatus, number> = { REQUESTED: 0, QUEUED: 1, FALLBACK_OPEN: 1, ACKNOWLEDGED: 2, CONNECTED: 3, RESOLVED: 3 }
const helpSteps = ['Alert sent to hospital staff', 'A staff member accepts', 'They join your call']
const starters = ['Book an appointment', 'Change my appointment', 'Ask about my visit']

function clockText(seconds: number) {
  return `${Math.floor(seconds / 60).toString().padStart(2, '0')}:${(seconds % 60).toString().padStart(2, '0')}`
}

function VoiceBars({ active }: { active: boolean }) {
  return <span className={`voice-bars ${active ? 'active' : ''}`} aria-hidden="true"><i /><i /><i /><i /></span>
}

function HelpTracker({ status, waited }: { status: HandoffStatus; waited: number }) {
  const rank = helpRank[status]
  const copy = helpCopy[status]
  const tone = status === 'FALLBACK_OPEN' ? 'pending' : status === 'CONNECTED' ? 'success' : 'active'
  return <div className={`help-tracker ${tone}`}>
    <div className="help-headline">
      <h2>{copy.title}</h2>
      {status !== 'RESOLVED' && status !== 'CONNECTED' && <span className="help-wait"><Icon.Clock size={16} /> Waiting {clockText(waited)}</span>}
    </div>
    <p>{copy.body}</p>
    <ol className="help-steps">
      {helpSteps.map((step, i) => {
        const state = rank > i ? 'done' : rank === i ? (status === 'FALLBACK_OPEN' ? 'stalled' : 'current') : 'todo'
        return <li key={step} className={state}>
          <span className="step-marker">{state === 'done' ? <Icon.Check size={14} /> : state === 'stalled' ? <Icon.Clock size={14} /> : null}</span>
          <span>{step}<span className="sr-only">{state === 'done' ? ', done' : state === 'todo' ? ', not yet' : ', in progress'}</span></span>
        </li>
      })}
    </ol>
  </div>
}

export function Caller({ mode }: { mode: Mode | null }) {
  const initialLanguage: Language = navigator.language.toLowerCase().split('-')[0] === 'hi' ? 'hi' : 'en'
  const language = useRef<Language>(initialLanguage)
  const transcript = useRef<HTMLDivElement>(null)
  const [call, setCall] = useState<CallStart | null>(null)
  const [captions, setCaptions] = useState<Caption[]>([])
  const [input, setInput] = useState('')
  const [status, setStatus] = useState('Ready to connect')
  const [handoff, setHandoff] = useState<HandoffStatus | null>(null)
  const [handoffSince, setHandoffSince] = useState(0)
  const [error, setError] = useState('')
  const [connecting, setConnecting] = useState(false)
  const [requesting, setRequesting] = useState(false)
  const [voiceUnavailable, setVoiceUnavailable] = useState(false)
  const [updatesUnavailable, setUpdatesUnavailable] = useState(false)
  const [sending, setSending] = useState(false)
  const [startedAt, setStartedAt] = useState(0)
  const [now, setNow] = useState(Date.now())
  const [ended, setEnded] = useState<Ended | null>(null)
  const [textSize, setTextSize] = useState<TextSize>(() => localStorage.getItem('vocura-text-size') === 'large' ? 'large' : 'regular')
  const [mediaAttempt, setMediaAttempt] = useState<string | null>(null)
  const [agentReady, setAgentReady] = useState(false)
  const [checkIn, setCheckIn] = useState(false)
  const [typing, setTyping] = useState(false)
  const [noCallback, setNoCallback] = useState(false)
  const room = useRef<Room | null>(null)
  const audio = useRef<HTMLDivElement>(null)
  const generation = useRef(0)
  const lastHandoff = useRef<HandoffStatus | null>(null)

  useEffect(() => {
    if (!call || !startedAt) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [call, startedAt])

  useEffect(() => () => { void room.current?.disconnect() }, [])
  useEffect(() => { localStorage.setItem('vocura-text-size', textSize) }, [textSize])

  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight
  }, [captions, handoff])

  function addCaption(speaker: string, text: string, key: string = crypto.randomUUID(), interim = false) {
    setCaptions(previous => {
      const index = previous.findIndex(caption => caption.key === key)
      const next = { key, speaker, text, interim }
      return index < 0 ? [...previous, next] : previous.map((caption, i) => i === index ? next : caption)
    })
  }

  function applyTurn(turn: TurnResult) {
    turn.utterances.forEach(item => addCaption('Vocura', item.text))
    if (turn.handoff_status) {
      if (!lastHandoff.current) setHandoffSince(Date.now())
      lastHandoff.current = turn.handoff_status
      setHandoff(turn.handoff_status)
    }
    setStatus(turn.handoff_status ? handoffLabels[turn.handoff_status] : 'Ready for your response')
  }

  useEffect(() => {
    if (!call) return
    const controller = new AbortController()
    let pending = false
    const timer = window.setInterval(async () => {
      if (pending) return
      pending = true
      try {
        const next = await request<TurnResult>(`/api/calls/${call.call_id}`, undefined, controller.signal)
        if (controller.signal.aborted) return
        setUpdatesUnavailable(false)
        setMediaAttempt(next.media_attempt ?? null)
        setCheckIn(!!next.check_in)
        if (next.handoff_status && next.handoff_status !== lastHandoff.current) {
          generation.current += 1
          applyTurn(room.current ? { ...next, utterances: [] } : next)
        }
      } catch {
        if (!controller.signal.aborted) setUpdatesUnavailable(true)
      } finally {
        pending = false
      }
    }, 1000)
    return () => { window.clearInterval(timer); controller.abort() }
  }, [call])

  useEffect(() => {
    if (!call || !mediaAttempt || !room.current) return
    const active = room.current
    const controller = new AbortController()
    const url = `/api/calls/${call.call_id}/media/${mediaAttempt}`
    async function monitor() {
      let previous = 0
      let reported = false
      let progress = Date.now()
      while (!controller.signal.aborted) {
        const peer = active.remoteParticipants.get('staff-' + mediaAttempt)
        const track = peer?.getTrackPublication('microphone' as import('livekit-client').Track.Source)?.audioTrack
        const player = track?.attachedElements[0]
        try {
          const count = track && player ? await incomingAudio(track, player) : 0
          if (controller.signal.aborted) return
          if (count > previous) {
            progress = Date.now()
            if (previous > 0 && !reported) {
              await request(url + '/received', {}, controller.signal)
              reported = true
            }
          }
          previous = count
          if (reported && Date.now() - progress > 20000) {
            await request(url + '/failed', {}, controller.signal)
            return
          }
        } catch { /* Retry while this attempt is active. */ }
        await pause(700)
      }
    }
    void monitor()
    return () => controller.abort()
  }, [call, mediaAttempt])

  async function start(requestStaff = false) {
    setError('')
    setConnecting(true)
    setCheckIn(false)
    setTyping(false)
    setNoCallback(false)
    setMediaAttempt(null)
    setAgentReady(false)
    setVoiceUnavailable(false)
    setUpdatesUnavailable(false)
    setStatus('Connecting')
    setCaptions([])
    setHandoff(null)
    setEnded(null)
    lastHandoff.current = null
    const current = ++generation.current
    let session: CallStart | null = null
    try {
      language.current = initialLanguage
      session = await request<CallStart>('/api/calls', { language: language.current })
      if (requestStaff) applyTurn(await request<TurnResult>(`/api/calls/${session.call_id}/handoff`, {}))
      if (session.mode === 'live') {
        if (!session.room_url || !session.room_token) throw new Error('Voice session unavailable')
        const { ConnectionState, Room, RoomEvent, Track } = await import('livekit-client')
        const activeRoom = new Room()
        room.current = activeRoom
        activeRoom.on(RoomEvent.TrackSubscribed, (track, _pub, participant) => {
          if (track.kind !== Track.Kind.Audio || room.current !== activeRoom) return
          audio.current?.append(track.attach())
          if (!participant.identity.startsWith('staff-')) setAgentReady(true)
        })
        activeRoom.on(RoomEvent.TrackUnsubscribed, track => track.detach().forEach(element => element.remove()))
        activeRoom.on(RoomEvent.TranscriptionReceived, (segments, participant) => {
          if (room.current !== activeRoom) return
          const speaker = participant?.identity.startsWith('caller-') ? 'You' : 'Vocura'
          segments.forEach(segment => addCaption(speaker, segment.text, `${speaker}-${segment.id}`, !segment.final))
        })
        activeRoom.on(RoomEvent.ConnectionStateChanged, state => {
          if (room.current !== activeRoom) return
          if (!lastHandoff.current) {
            if (state === ConnectionState.Reconnecting) setStatus('Reconnecting')
            if (state === ConnectionState.Connected) setStatus('Listening')
          }
          if (state === ConnectionState.Disconnected) {
            room.current = null
            setVoiceUnavailable(true)
            if (!lastHandoff.current) setStatus('Voice disconnected')
          }
        })
        await activeRoom.connect(session.room_url, session.room_token)
        await activeRoom.startAudio()
        const mic = await activeRoom.localParticipant.setMicrophoneEnabled(true)
        mic?.track?.mediaStreamTrack.addEventListener('ended', () => {
          if (room.current === activeRoom) { setVoiceUnavailable(true); setTyping(true) }
        }, { once: true })
      }
      if (generation.current !== current) return
      setCall(session)
      setStartedAt(Date.now())
      setNow(Date.now())
      if (!lastHandoff.current) setStatus(session.mode === 'fixture' ? 'Ready for your response' : 'Listening')
      if (session.mode === 'fixture' || requestStaff) addCaption('Vocura', session.disclosure)

    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'The call could not start.')
      setStatus('Connection unavailable')
      const failedRoom = room.current
      room.current = null
      void failedRoom?.disconnect()
      if (session) {
        setCall(session)
        setStartedAt(Date.now())
        setNow(Date.now())
        setVoiceUnavailable(session.mode === 'live')
        setStatus(lastHandoff.current ? handoffLabels[lastHandoff.current] : requestStaff ? 'Staff request unconfirmed' : 'Voice unavailable')
      }
    } finally {
      setConnecting(false)
    }
  }

  async function submitText(raw: string) {
    if (!call || sending || handoff || !raw.trim()) return
    const text = raw.trim()
    if (/[ऀ-ॿ]/u.test(text)) language.current = 'hi'
    else if (/\b(?:mujhe|chahiye|kya|nahi|dawai|saans)\b/i.test(text)) language.current = 'hi-en'
    else if (/\b(?:please|would|what|book|want|need|appointment)\b/i.test(text)) language.current = 'en'
    const current = generation.current
    setInput('')
    setError('')
    setSending(true)
    setStatus('Processing your response')
    addCaption('You', text)
    try {
      const result = await request<TurnResult>(`/api/calls/${call.call_id}/${call.mode === 'live' ? 'typed-turns' : 'fixture-turns'}`, {
        turn_id: crypto.randomUUID(), text, language: language.current,
      })
      if (current === generation.current) applyTurn(result)
    } catch (problem) {
      if (current === generation.current) {
        setError(problem instanceof Error ? problem.message : 'The response could not be sent.')
        setStatus('Send failed')
      }
    } finally {
      setSending(false)
    }
  }

  function send(event: FormEvent) {
    event.preventDefault()
    void submitText(input)
  }

  async function requestStaff() {
    if (!call) return start(true)
    const current = ++generation.current
    setRequesting(true)
    setError('')
    try {
      const result = await request<TurnResult>(`/api/calls/${call.call_id}/handoff`, {})
      if (current === generation.current) applyTurn(result)
    } catch (problem) {
      if (current === generation.current) setError(problem instanceof Error ? problem.message : 'Staff request failed.')
    } finally {
      setRequesting(false)
    }
  }

  async function end() {
    if (!call) return
    generation.current += 1
    const summary: Ended = { seconds: Math.max(0, Math.floor((Date.now() - startedAt) / 1000)), handoff: lastHandoff.current, at: new Date() }
    try {
      await request(`/api/calls/${call.call_id}/end`, {})
    } catch {
      setError('Could not confirm that the server closed the call.')
    } finally {
      const endedRoom = room.current
      room.current = null
      await endedRoom?.disconnect()
      setCall(null)
      setHandoff(null)
      setVoiceUnavailable(false)
      setEnded(summary)
      setStatus('Call ended')
    }
  }

  const elapsed = startedAt ? Math.max(0, Math.floor((now - startedAt) / 1000)) : 0
  const waited = handoffSince ? Math.max(0, Math.floor((now - handoffSince) / 1000)) : 0
  const startLabel = mode === 'fixture' ? 'Start chat' : 'Start call'
  const listening = status === 'Listening' && agentReady && !voiceUnavailable
  const statusTone = handoff === 'FALLBACK_OPEN' || voiceUnavailable || error ? 'pending'
    : handoff === 'CONNECTED' ? 'success' : handoff ? 'help' : 'calm'
  const lastAssistant = captions.reduce((found, caption, i) => caption.speaker === 'Vocura' ? i : found, -1)
  const callerSpoke = captions.some(caption => caption.speaker === 'You')
  const staffButton = <button className={`staff-button ${handoff ? 'requested' : ''}`}
                              disabled={connecting || requesting || !!handoff || !mode} onClick={() => void requestStaff()}>
    {handoff ? <Icon.Check /> : <Icon.Person />}
    {handoff ? 'Staff requested' : requesting ? 'Sending request…' : 'Request staff'}
  </button>

  return <section className="caller-layout" aria-label="Patient call" data-text={textSize}>
    <div ref={audio} className="sr-only" />
    {!call ? <div className="welcome">
      <div className="welcome-main">
        <div className={`welcome-mark ${connecting ? 'busy' : ''}`} aria-hidden="true"><VoiceBars active={connecting} /></div>
        {ended ? <>
          <h1>Your call has ended</h1>
          <p className="lede">
            {ended.handoff && ended.handoff !== 'RESOLVED'
              ? 'Your request for staff was recorded before the call ended. Hospital staff can still see it.'
              : 'Thank you for calling. You can start again whenever you need to.'}
          </p>
          <dl className="ended-facts">
            <div><dt>Status</dt><dd role="status">{status}</dd></div>
            <div><dt>Length</dt><dd>{clockText(ended.seconds)}</dd></div>
            {ended.handoff && <div><dt>Staff request</dt><dd>{handoffLabels[ended.handoff]}</dd></div>}
          </dl>
        </> : <>
          <h1>How can we help today?</h1>
          <p className="lede">Book or change an appointment, ask about your visit, or reach a member of hospital staff.</p>
          {status !== 'Ready to connect' && <p className="welcome-status" role="status">{status}</p>}
        </>}
        <button className="primary start-button" disabled={connecting || !mode} onClick={() => void start()}>
          {mode === 'fixture' ? <Icon.Keyboard /> : <Icon.Mic />}
          {connecting ? 'Connecting…' : ended ? (mode === 'fixture' ? 'Start a new chat' : 'Start a new call') : startLabel}
        </button>
        <p className="start-hint">{mode === 'fixture' ? 'Text demo. Please use made-up details, not your own.' :
          mode === 'live' ? 'Speak in English, Hindi or a mix of both. Your browser will ask to use the microphone.' :
          'Checking that reception is available…'}</p>
        {error && <p role="alert" className="notice error"><Icon.Alert size={18} /> {error}</p>}
      </div>

      <aside className="staff-route" aria-label="Talk to a person">
        <span className="route-icon"><Icon.Headset size={24} /></span>
        <div>
          <h2>Rather talk to a person?</h2>
          <p>Hospital staff will be alerted straight away. You don’t need to explain why.</p>
        </div>
        {staffButton}
      </aside>

      <ul className="capabilities" aria-label="What Vocura can help with">
        <li><Icon.Calendar /><div><strong>Appointments</strong><span>Book, move or cancel a visit</span></div></li>
        <li><Icon.Question /><div><strong>Your visit</strong><span>Timings, location, queue and reports status</span></div></li>
        <li><Icon.Keyboard /><div><strong>Speak or type</strong><span>English, हिन्दी or Hinglish. No setup needed</span></div></li>
      </ul>
      <p className="fine-print"><Icon.Shield size={16} /> Vocura is an automated receptionist. It cannot give medical advice. {EMERGENCY_NOTE}</p>
    </div> : <div className="conversation">
      <div className="convo-main">
        <header className="convo-bar">
          <div className="presence">
            <span className="presence-mark"><VoiceBars active={listening} /></span>
            <div><strong>Vocura</strong><span>Automated receptionist</span></div>
          </div>
          <div className="convo-meta">
            <p className={`call-status ${statusTone}`} role="status"><i aria-hidden="true" />{status}</p>
            <time className="duration" aria-label="Call duration">{clockText(elapsed)}</time>
            <button className="ghost text-size" aria-pressed={textSize === 'large'}
                    onClick={() => setTextSize(size => size === 'large' ? 'regular' : 'large')}>
              <Icon.Text size={18} /><span className="label-text">Larger text</span>
            </button>
          </div>
        </header>

        <div ref={transcript} className="transcript" role="log" aria-label="Call captions">
          {captions.length === 0 && <p className="transcript-empty">{listening ? 'Go ahead and speak. Your words will appear here as captions.' : 'Captions will appear here.'}</p>}
          {captions.map((caption, i) => <div key={caption.key}
              className={`caption ${caption.speaker === 'You' ? 'mine' : 'theirs'} ${i === lastAssistant ? 'latest' : ''} ${caption.interim ? 'interim' : ''}`}>
            <strong>{caption.speaker}</strong>
            <p>{caption.text}{caption.interim && <span className="sr-only"> (still listening)</span>}</p>
          </div>)}
        </div>

        <div className="convo-foot">
          {call?.mode === 'live' && !agentReady && !handoff && !voiceUnavailable &&
            <p className="notice pending">Waiting for the voice receptionist. You can type or request staff now.</p>}
          {call && voiceUnavailable && <p className="notice pending"><Icon.MicOff size={18} />
            <span>Voice is unavailable. {handoff ? 'Staff updates will appear here.' : 'You can request staff without speaking.'}</span></p>}
          {call && updatesUnavailable && <p className="notice pending" role="status"><Icon.Refresh size={18} /> Call updates are unavailable. Retrying…</p>}
          {error && <p role="alert" className="notice error"><Icon.Alert size={18} /> {error}</p>}

          {call.mode === 'fixture' && !handoff && !callerSpoke && <div className="starters" aria-label="Suggested replies">
            {starters.map(text => <button key={text} className="chip" disabled={sending} onClick={() => void submitText(text)}>{text}</button>)}
          </div>}
          {call.mode === 'live' && !handoff && !typing && !voiceUnavailable && <button onClick={() => setTyping(true)}>Type instead</button>}
          {checkIn && !handoff && <p role="status">Take your time. You can type or request staff.</p>}
          {(call.mode === 'fixture' || typing || voiceUnavailable || checkIn) && !handoff && <form className="composer" onSubmit={send}>
            <label className="sr-only" htmlFor="caller-text">Your message</label>
            <input id="caller-text" maxLength={2000} autoFocus autoComplete="off" placeholder="Type your reply…" value={input}
                   onChange={event => setInput(event.target.value)} />
            <button className="primary" disabled={sending || !input.trim()} aria-label="Send"><Icon.Send /><span>Send</span></button>
          </form>}
          {handoff && <p className="paused-note"><Icon.Pause size={18} /> Vocura has paused. Your place in the conversation is kept for staff.</p>}
        </div>
      </div>

      <aside className="help-panel" aria-label="Help from staff">
        {handoff ? <HelpTracker status={handoff} waited={waited} /> : <div className="help-intro">
          <h2>Need a person?</h2>
          <p>Request staff at any time, without explaining why. Your place in the conversation is kept.</p>
        </div>}
        <div className="call-controls">
          {staffButton}
          {mediaAttempt && <button onClick={() => void request(`/api/calls/${call.call_id}/media/${mediaAttempt}/failed`, {}).catch(() => setError('Could not report audio loss. Please retry.'))}>I can’t hear staff</button>}
          {handoff && <button disabled={noCallback} onClick={() => void request(`/api/calls/${call.call_id}/no-callback`, {}).then(() => setNoCallback(true)).catch(() => setError('Could not save contact preference.'))}>{noCallback ? 'No callback requested' : 'Please don’t call me back'}</button>}
          <button className="end-button" onClick={() => void end()}><Icon.PhoneOff /> End call</button>
        </div>
        <p className="fine-print">{EMERGENCY_NOTE}</p>
      </aside>
    </div>}
  </section>
}
