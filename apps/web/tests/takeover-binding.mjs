import assert from 'node:assert/strict'
import { chromium } from 'playwright'

// Two urgent callers, a queue that reorders under the nurse's pointer, and a Join action that must
// stay bound to the call and escalation the nurse opened. Run against a seeded fixture service.
const base = process.env.VOCURA_WEB_URL ?? 'http://127.0.0.1:5173'
const nurseToken = process.env.VOCURA_FIXTURE_NURSE_TOKEN
assert.ok(nurseToken, 'Set VOCURA_FIXTURE_NURSE_TOKEN for the local synthetic service.')
const health = await fetch(new URL('/healthz', base))
assert.ok(health.ok && (await health.json()).mode === 'fixture', 'Use a seeded fixture service.')

const browser = await chromium.launch({ channel: process.env.VOCURA_BROWSER_CHANNEL || undefined })
const tag = id => id.slice(-4).toUpperCase()

async function urgentCaller(text) {
  const page = await browser.newPage()
  await page.goto(base)
  const created = page.waitForResponse(r => r.url().endsWith('/api/calls') && r.status() === 201)
  await page.getByRole('button', { name: 'Start chat' }).click()
  const id = (await (await created).json()).call_id
  await page.getByLabel('Your message').fill(text)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Staff alerted' }).waitFor()
  return { page, id, label: 'Caller ' + tag(id) }
}

try {
  const a = await urgentCaller('My father has collapsed')
  const b = await urgentCaller('I cannot breathe properly')

  const staff = await browser.newPage()
  await staff.goto(new URL('/#staff', base).href)
  await staff.getByLabel('Staff access token').fill(nurseToken)
  await staff.getByRole('button', { name: 'Sign in' }).click()
  const queue = staff.getByRole('region', { name: 'Call queue' })
  const card = staff.getByRole('region', { name: 'Call details' })
  await queue.getByRole('button', { name: new RegExp(tag(b.id) + '.*E2') }).waitFor()

  // Hold: while the pointer moves over the queue, a new urgent call must not reorder rows under it.
  // Without the hold, an urgent call sorts above the routine call; with it, it waits at the bottom.
  const routine = await browser.newPage()
  await routine.goto(base)
  await routine.getByRole('button', { name: 'Start chat' }).click()
  await routine.getByLabel('Your message').waitFor()
  await staff.waitForTimeout(1500)
  const rows = queue.locator('.call-row')
  const box = await rows.first().boundingBox()
  let moving = true
  const jiggle = (async () => {
    for (let i = 0; moving; i++) { await staff.mouse.move(box.x + 30 + (i % 2) * 6, box.y + 12); await staff.waitForTimeout(300) }
  })()
  await staff.locator('.hold-note.on').waitFor()
  const names = async () => (await rows.allInnerTexts()).map(text => text.split('\n')[0])
  const before = await names()
  const c = await urgentCaller('Severe chest pain right now')
  const cRow = queue.getByRole('button', { name: new RegExp(tag(c.id) + '.*E2') })
  await cRow.waitFor()
  const during = await names()
  moving = false
  await jiggle
  assert.deepEqual(during.slice(0, before.length), before, 'Rows moved under the pointer during the hold')
  assert.equal(during.at(-1), c.label, 'New urgent call should wait at the bottom while the order is held')
  await staff.mouse.move(5, 5)
  await staff.waitForFunction(label => document.querySelector('.call-row')?.closest('ul')?.lastElementChild?.textContent?.includes(label) === false, c.label)

  // Open caller A, acknowledge it, and capture the exact escalation it is bound to.
  await queue.getByRole('button', { name: new RegExp(tag(a.id) + '.*E2') }).click()
  await card.getByRole('heading', { name: a.label }).waitFor()
  await card.getByRole('button', { name: `Acknowledge ${a.label}` }).click()
  await a.page.getByRole('status').filter({ hasText: 'Staff accepted' }).waitFor()
  assert.ok(await b.page.getByRole('status').filter({ hasText: 'Staff alerted' }).isVisible(), 'B was affected by A’s acknowledgement')
  const escalation = await staff.evaluate(async id => (await (await fetch(`/api/staff/calls/${id}`)).json()).handoff.id, a.id)

  // Join: the grant request must name A's escalation even if the queue reorders during the click.
  const grants = []
  await staff.route('**/room-grant', async route => {
    grants.push(route.request().url())
    await route.fulfill({ json: { call_id: a.id, room_url: 'ws://127.0.0.1:1', room_token: 'synthetic' } })
  })
  const join = card.getByRole('button', { name: `Join ${a.label}’s call` })
  await join.waitFor()
  const d = urgentCaller('Someone is unconscious here')
  await join.click()
  await card.getByText(`Couldn’t connect to ${a.label}`).waitFor()
  await d
  assert.equal(grants.length, 1)
  assert.ok(grants[0].includes(`/api/staff/escalations/${escalation}/room-grant`), `Grant was for ${grants[0]}`)
  assert.ok(await a.page.getByRole('status').filter({ hasText: 'Staff accepted' }).isVisible(), 'Caller saw a connection that was not made')

  // Mismatch guard: a grant for another call must not join anything.
  await staff.unroute('**/room-grant')
  await staff.route('**/room-grant', route => route.fulfill({ json: { call_id: b.id, room_url: 'ws://127.0.0.1:1', room_token: 'synthetic' } }))
  await card.getByRole('button', { name: 'Try joining again' }).click()
  await card.getByText('does not match this call', { exact: false }).waitFor()

  console.log(`PASS: queue held under pointer; Join bound to ${a.label} (${escalation}); mismatched grant refused.`)
} finally {
  await browser.close()
}
