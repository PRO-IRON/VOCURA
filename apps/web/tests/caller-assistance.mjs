import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const base = process.env.VOCURA_WEB_URL ?? 'http://127.0.0.1:5173'
const nurseToken = process.env.VOCURA_FIXTURE_NURSE_TOKEN
assert.ok(nurseToken, 'Set VOCURA_FIXTURE_NURSE_TOKEN for the local synthetic service.')
const health = await fetch(new URL('/healthz', base))
assert.ok(health.ok && (await health.json()).mode === 'fixture', 'Use a seeded fixture service.')

const browser = await chromium.launch({ channel: process.env.VOCURA_BROWSER_CHANNEL || undefined })
try {
  const patient = await browser.newPage()
  const staff = await browser.newPage()
  let firstCall
  // Preserve the real call, scoped cookie and API. Simulate only missing live room details.
  await patient.route('**/api/calls', async route => {
    const response = await route.fetch()
    const call = await response.json()
    firstCall = call.call_id
    await route.fulfill({ response, json: { ...call, mode: 'live', room_url: null, room_token: null } })
  })
  await patient.goto(base)
  await patient.getByRole('button', { name: 'Start chat' }).click()
  await patient.getByText('You can request staff without speaking.', { exact: false }).waitFor()
  await patient.getByRole('button', { name: 'Request staff' }).click()
  await patient.getByRole('status').filter({ hasText: 'Staff alerted' }).waitFor()

  await staff.goto(new URL('/#staff', base).href)
  await staff.getByLabel('Staff access token').fill(nurseToken)
  await staff.getByRole('button', { name: 'Sign in' }).click()
  const firstLabel = 'Caller ' + firstCall.slice(-4).toUpperCase()
  await staff.getByRole('button', { name: new RegExp(firstLabel) }).click()
  const card = staff.getByRole('region', { name: 'Call details' })
  await card.getByRole('heading', { name: firstLabel }).waitFor()

  const other = await browser.newPage()
  await other.goto(base)
  const created = other.waitForResponse(response => response.url().endsWith('/api/calls') && response.status() === 201)
  await other.getByRole('button', { name: 'Start chat' }).click()
  const otherCall = (await (await created).json()).call_id
  await other.getByLabel('Your message').fill('My father has collapsed')
  await other.getByRole('button', { name: 'Send', exact: true }).click()
  const urgentRow = staff.getByRole('button', { name: new RegExp(otherCall.slice(-4) + '.*E2', 'i') })
  await urgentRow.waitFor()
  await card.getByRole('button', { name: 'Acknowledge' }).click()
  await patient.getByRole('status').filter({ hasText: 'Staff accepted' }).waitFor()
  assert.match(await urgentRow.innerText(), /Staff alerted/)
  await patient.getByRole('button', { name: 'End call' }).click()
  await patient.getByRole('status').filter({ hasText: 'Call ended' }).waitFor()
  assert.ok(await patient.getByRole('button', { name: 'Request staff' }).isEnabled())
  console.log('PASS: voice-unavailable caller retained; acknowledgement isolated across concurrent calls.')
} finally {
  await browser.close()
}
