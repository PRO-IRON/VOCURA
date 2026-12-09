import type { Room } from 'livekit-client'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { handoffLabels, languageLabels, request, type CallStart, type HandoffStatus, type Language, type Mode, type TurnResult } from './api'

type Caption = { key: string; speaker: string; text: string; interim?: boolean }

export function Caller({ mode }: { mode: Mode | null }) {
  const [language, setLanguage] = useState<Language>('en')
  const [call, setCall] = useState<CallStart | null>(null)
  const [captions, setCaptions] = useState<Caption[]>([])
  const [input, setInput] = useState('')
  const [status, setStatus] = useState('Ready to connect')
  const [handoff, setHandoff] = useState<HandoffStatus | null>(null)
  const [error, setError] = useState('')
  const [connecting, setConnecting] = useState(false)
  const [sending, setSending] = useState(false)
  const [startedAt, setStartedAt] = useState(0)
  const [elapsed, setElapsed] = useState(0)
  const room = useRef<Room | null>(null)
  const audio = useRef<HTMLDivElement>(null)
  const generation = useRef(0)
  const lastHandoff = useRef<HandoffStatus | null>(null)

  useEffect(() => {
    if (!call || !startedAt) return
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - startedAt) / 1000)), 1000)
    return () => window.clearInterval(timer)
  }, [call, startedAt])

  useEffect(() => () => { void room.current?.disconnect() }, [])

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
        if (next.handoff_status && next.handoff_status !== lastHandoff.current) {
          generation.current += 1
          applyTurn(call.mode === 'live' ? { ...next, utterances: [] } : next)
        }
      } catch {
        // A later poll can recover after a transient connection failure.
      } finally {
        pending = false
      }
    }, 1000)
    return () => { window.clearInterval(timer); controller.abort() }
  }, [call])

  async function start(requestStaff = false) {
    setError('')
    setConnecting(true)
    setStatus('Connecting')
    setCaptions([])
    setHandoff(null)
    lastHandoff.current = null
    setElapsed(0)
    const current = ++generation.current
    let session: CallStart | null = null
    try {
      session = await request<CallStart>('/api/calls', { language })
      if (session.mode === 'live' && !requestStaff) {
        if (!session.room_url || !session.room_token) throw new Error('Voice session unavailable')
        const { ConnectionState, Room, RoomEvent, Track } = await import('livekit-client')
        const activeRoom = new Room()
        room.current = activeRoom
        activeRoom.on(RoomEvent.TrackSubscribed, track => {
          if (track.kind === Track.Kind.Audio) audio.current?.append(track.attach())
        })
        activeRoom.on(RoomEvent.TrackUnsubscribed, track => track.detach().forEach(element => element.remove()))
        activeRoom.on(RoomEvent.TranscriptionReceived, (segments, participant) => {
          const speaker = participant?.identity.startsWith('caller-') ? 'You' : 'Vocura'
          segments.forEach(segment => addCaption(speaker, segment.text, `${speaker}-${segment.id}`, !segment.final))
        })
        activeRoom.on(RoomEvent.ConnectionStateChanged, state => {
          if (room.current !== activeRoom) return
          if (state === ConnectionState.Reconnecting) setStatus('Reconnecting')
          if (state === ConnectionState.Connected) setStatus('Listening')
          if (state === ConnectionState.Disconnected) {
            generation.current += 1
            setCall(null)
            setStatus('Disconnected · start a new call')
            void request(`/api/calls/${session?.call_id}/end`, {}).catch(() => {})
          }
        })
        await activeRoom.connect(session.room_url, session.room_token)
        await activeRoom.startAudio()
        await activeRoom.localParticipant.setMicrophoneEnabled(true)
      }
      if (generation.current !== current) return
      setCall(session)
      setStartedAt(Date.now())
      setStatus(session.mode === 'fixture' ? 'Ready for your response' : 'Listening')
      if (session.mode === 'fixture' || requestStaff) addCaption('Vocura', session.disclosure)
      if (requestStaff) applyTurn(await request<TurnResult>(`/api/calls/${session.call_id}/handoff`, {}))
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'The call could not start.')
      setStatus('Connection unavailable')
      if (session) void request(`/api/calls/${session.call_id}/end`, {}).catch(() => {})
      generation.current += 1
      void room.current?.disconnect()
      room.current = null
    } finally {
      setConnecting(false)
    }
  }

  async function send(event: FormEvent) {
    event.preventDefault()
    if (!call || sending || handoff || !input.trim()) return
    const text = input.trim()
    const current = generation.current
    setInput('')
    setError('')
    setSending(true)
    setStatus('Processing your response')
    addCaption('You', text)
    try {
      const result = await request<TurnResult>(`/api/calls/${call.call_id}/fixture-turns`, {
        turn_id: crypto.randomUUID(), text, language,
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

  async function requestStaff() {
    if (!call) return start(true)
    generation.current += 1
    setError('')
    try {
      applyTurn(await request<TurnResult>(`/api/calls/${call.call_id}/handoff`, {}))
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Staff request failed.')
    }
  }

  async function end() {
    if (!call) return
    generation.current += 1
    try {
      await request(`/api/calls/${call.call_id}/end`, {})
    } catch {
      setError('Could not confirm that the server closed the call.')
    } finally {
      await room.current?.disconnect()
      room.current = null
      setCall(null)
      setStatus('Call ended')
    }
  }

  const duration = `${Math.floor(elapsed / 60).toString().padStart(2, '0')}:${(elapsed % 60).toString().padStart(2, '0')}`
  return <section className="caller-layout" aria-label="Patient call">
    <div className="caller-intro">
      <p className="section-name">PATIENT RECEPTION</p>
      <h1>How can we<br />help today?</h1>
      <p>Speak with Vocura, an AI receptionist for appointments, visit updates and staff assistance.</p>
      <span className="status-chip"><i /> {mode === 'fixture' ? 'Synthetic text fixture' : mode === 'live' ? 'Live voice' : 'Checking service'}</span>
    </div>
    <div className="call-panel panel">
      <div className="panel-header">
        <div><h2>Reception call</h2><p role="status">{status}</p></div>
        <span className="duration" aria-label="Call duration">{duration}</span>
      </div>
      <div ref={audio} />
      {!call && <label className="language-control">Call language
        <select value={language} disabled={connecting} onChange={event => setLanguage(event.target.value as Language)}>
          {Object.entries(languageLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>}
      {captions.length > 0 && <div className="captions" role="log" aria-label="Call captions">
        {captions.map(caption => <div className={caption.interim ? 'interim' : ''} key={caption.key}>
          <strong>{caption.speaker}</strong><p>{caption.text}</p>
        </div>)}
      </div>}
      {call?.mode === 'fixture' && !handoff && <form className="inline-form" onSubmit={send}>
        <label className="sr-only" htmlFor="fixture-text">Synthetic caller message</label>
        <input id="fixture-text" maxLength={2000} placeholder="Type a synthetic caller message" value={input}
               onChange={event => setInput(event.target.value)} />
        <button className="primary" disabled={sending || !input.trim()}>Send</button>
      </form>}
      {error && <p role="alert" className="error">{error}</p>}
      <div className="call-actions">
        {!call && <button className="primary" disabled={connecting || !mode} onClick={() => void start()}>
          {captions.length ? 'Reconnect' : 'Start call'}
        </button>}
        <button disabled={connecting || !!handoff || !mode} onClick={() => void requestStaff()}>Request staff</button>
        {call && <button className="danger" onClick={() => void end()}>End call</button>}
      </div>
    </div>
  </section>
}
