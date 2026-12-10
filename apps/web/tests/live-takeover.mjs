import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const origin = new URL(process.env.VOCURA_WEB_URL)
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname), 'Use an isolated local live stack.')
const base = origin.origin
assert.equal((await (await fetch(base + '/healthz')).json()).mode, 'live')
const browser = await chromium.launch({channel: process.env.VOCURA_BROWSER_CHANNEL || undefined,
  args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required']})
try {
  const oneWay = process.argv.includes('--one-way')
  const open = async (hash) => {
    const page = await browser.newPage({permissions:['microphone']})
    if (oneWay && hash === '/') {
      await page.addInitScript(() => {
        const peers = []
        const Native = window.RTCPeerConnection
        window.RTCPeerConnection = class extends Native {
          constructor(...args) { super(...args); peers.push(this) }
        }
        window.stopOutboundAudio = async () => {
          const audio = peers.flatMap(peer => peer.getSenders()).filter(sender => sender.track?.kind === 'audio')
          if (!audio.length) throw new Error('Missing published caller audio')
          await Promise.all(audio.map(sender => sender.replaceTrack(null)))
        }
      })
    }
    await page.goto(base + hash)
    return page
  }
  const caller = await open('/')
  const nurse = await open('/#staff')
  await nurse.getByLabel('Staff access token').fill(process.env.VOCURA_FIXTURE_NURSE_TOKEN)
  await nurse.getByRole('button', {name:'Sign in'}).click()
  const created = caller.waitForResponse(r => r.url().endsWith('/api/calls') && r.status() === 201)
  await caller.getByRole('button', {name:'Start call'}).click()
  const callId = (await (await created).json()).call_id
  await caller.getByRole('button', {name:'Type instead'}).click()
  await caller.getByLabel('Your message').fill('my father has collapsed')
  await caller.getByRole('button', {name:'Send',exact:true}).click()
  await caller.getByRole('status').filter({hasText:'Staff alerted'}).waitFor()
  const tag = callId.slice(-4).toUpperCase()
  await nurse.getByRole('button',{name:new RegExp('Caller '+tag+'.*E2')}).click()
  await nurse.getByRole('button',{name:'Acknowledge Caller '+tag}).click()
  await caller.getByRole('status').filter({hasText:'Staff accepted'}).waitFor()
  const second = await open('/#staff')
  await second.getByLabel('Staff access token').fill(process.env.VOCURA_FIXTURE_NURSE_TOKEN)
  await second.getByRole('button',{name:'Sign in'}).click()
  await second.locator('.stream-chip.live').waitFor()
  const escalation = (await (await nurse.request.get(base+'/api/staff/calls/'+callId)).json()).handoff.id
  assert.equal((await second.request.post(base+'/api/staff/escalations/'+escalation+'/room-grant')).status(),409)
  if (oneWay) await caller.evaluate(() => window.stopOutboundAudio())
  await nurse.getByRole('button',{name:'Join Caller '+tag+'’s call'}).click()
  if (!oneWay) {
    await caller.getByRole('status').filter({hasText:'Connected to staff'}).waitFor({timeout:42000})
    await nurse.getByRole('button',{name:'I can’t hear them'}).waitFor()
    await caller.getByRole('button',{name:'I can’t hear staff'}).click()
  }
  await caller.getByRole('status').filter({hasText:'Fallback open'}).waitFor({timeout:45000})
  await caller.getByRole('button',{name:'Please don’t call me back'}).click()
  await caller.getByRole('button',{name:'No callback requested'}).waitFor()
  await caller.getByRole('button',{name:'End call'}).click()
  await caller.getByRole('status').filter({hasText:'Call ended'}).waitFor()
  const detail = await (await nurse.request.get(base+'/api/staff/calls/'+callId)).json()
  assert.equal(detail.handoff.status,'FALLBACK_OPEN')
  assert.equal(detail.extracted_fields.contact_preference,'Do not call back')
  assert.equal(detail.timeline.filter(row=>row.type==='escalation.connected').length,oneWay ? 0 : 1)
  const sides = detail.timeline.filter(row => row.type === 'escalation.audio_received').map(row=>row.data.side).sort()
  assert.deepEqual(sides, oneWay ? ['caller'] : ['caller','staff'])
  console.log(oneWay ? 'PASS one-way WebRTC opened fallback without reporting connected.' : 'PASS real two-way WebRTC, same-call typed escalation, reported audio loss, persisted contact preference.')
} finally { await browser.close() }
