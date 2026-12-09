import assert from 'node:assert/strict'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const base = process.env.VOCURA_WEB_URL ?? 'http://127.0.0.1:5173'
assert.equal((await (await fetch(new URL('/healthz', base))).json()).mode, 'fixture')
const browser = await chromium.launch({ channel: process.env.VOCURA_BROWSER_CHANNEL || undefined })
const failures = []
let polls = 0

async function openPage(hash) {
  const page = await browser.newPage()
  page.on('pageerror', error => failures.push(error.message))
  page.on('response', response => {
    const path = new URL(response.url()).pathname
    if (response.status() >= 500) failures.push(path + ' ' + response.status())
    if (response.ok() && response.request().method() === 'GET' && /^\/api\/calls\/[^/]+$/.test(path)) polls++
  })
  await page.goto(new URL(hash, base).href)
  return page
}

try {
  const callers = []
  const staff = []
  for (let i = 0; i < 2; i++) {
    const caller = await openPage('/#patient')
    await caller.getByRole('button', { name: 'Start chat' }).click()
    await caller.getByLabel('Your message').waitFor()
    callers.push(caller)
    const nurse = await openPage('/#staff')
    await nurse.getByLabel('Staff access token').fill(process.env.VOCURA_FIXTURE_NURSE_TOKEN)
    await nurse.getByRole('button', { name: 'Sign in' }).click()
    await nurse.locator('.stream-chip.live').waitFor()
    staff.push(nurse)
  }
  const started = Date.now()
  let samples = 0
  while (Date.now() - started < 600_000) {
    const before = polls
    await delay(10_000)
    assert.ok(polls > before, 'Caller polling stopped')
    for (const nurse of staff) assert.equal((await nurse.locator('.stream-chip').innerText()).trim(), 'Live')
    assert.deepEqual(failures, [])
    samples++
  }
  for (const caller of callers) await caller.getByRole('button', { name: 'End call' }).click()
  console.log(JSON.stringify({ elapsedSeconds: (Date.now() - started) / 1000, samples, polls, failures }))
} finally {
  await browser.close()
}
