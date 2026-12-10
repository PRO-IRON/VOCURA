import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright'

// Use a synthetic WAV. The browser publishes it as microphone audio into an actual live room.
const [clip, expectation] = process.argv.slice(2)
assert.ok(clip && (!expectation || expectation === '--expect-alert'), 'Pass a synthetic WAV path and optionally --expect-alert.')
const origin = new URL(process.env.VOCURA_WEB_URL ?? 'http://127.0.0.1:5173')
assert.ok(['localhost', '127.0.0.1'].includes(origin.hostname), 'Use a local synthetic service.')
assert.equal((await (await fetch(new URL('/healthz', origin))).json()).mode, 'live')
const audio = (await readFile(clip)).toString('base64')
const browser = await chromium.launch({
  channel: process.env.VOCURA_BROWSER_CHANNEL || undefined,
  args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required'],
})
const page = await browser.newPage({ permissions: ['microphone'] })
try {
  await page.addInitScript(() => {
    const original = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
    navigator.mediaDevices.getUserMedia = async constraints => {
      if (!constraints.audio) return original(constraints)
      const context = new AudioContext()
      const microphone = context.createMediaStreamDestination()
      window.playSyntheticClip = async base64 => {
        await context.resume()
        const source = context.createBufferSource()
        const wav = Uint8Array.from(atob(base64), char => char.charCodeAt(0))
        source.buffer = await context.decodeAudioData(wav.buffer)
        source.connect(microphone)
        source.start()
      }
      return microphone.stream
    }
  })
  await page.goto(origin.href)
  const created = page.waitForResponse(response => response.url().endsWith('/api/calls') && response.status() === 201)
  await page.getByRole('button', {name: 'Start call'}).click()
  const { call_id } = await (await created).json()
  await page.locator('.transcript .theirs:not(.interim)').first().waitFor({timeout: 60000})
  const started = Date.now()
  await page.evaluate(base64 => window.playSyntheticClip(base64), audio)
  const caller = page.locator('.transcript .mine:not(.interim) p').first()
  await caller.waitFor({timeout: 45000})
  const msToCaption = Date.now() - started
  if (expectation) await page.locator('.call-status').filter({hasText: 'Staff alerted'}).waitFor()
  console.log(JSON.stringify({call_id, msToCaption, transcript: await caller.innerText(), status: await page.locator('.call-status').innerText()}))
} finally {
  try {
    const end = page.getByRole('button', {name: 'End call', exact: true})
    if (await end.isVisible()) await end.click()
  } finally {
    await browser.close()
  }
}
