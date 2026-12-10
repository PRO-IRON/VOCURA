import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { join } from 'node:path'
import { chromium } from 'playwright'

const base = new URL(process.env.VOCURA_WEB_URL ?? 'http://127.0.0.1:5173').origin
const output = process.env.VOCURA_EVIDENCE_DIR ?? '.runtime/dashboard-evidence'
assert.equal((await (await fetch(base + '/healthz')).json()).mode, 'fixture')
await mkdir(output, { recursive: true })
const browser = await chromium.launch({channel: process.env.VOCURA_BROWSER_CHANNEL || undefined})
try {
  const patient = await browser.newPage()
  await patient.goto(base)
  const created = patient.waitForResponse(r=>r.status()===201 && r.url().endsWith('/api/calls'))
  await patient.getByRole('button',{name:'Start chat'}).click()
  const id = (await (await created).json()).call_id
  const label = 'Caller ' + id.slice(-4).toUpperCase()
  async function say(text) {
    const turn = patient.waitForResponse(r=>r.url().endsWith('/fixture-turns'))
    await patient.getByLabel('Your message').fill(text)
    await patient.getByRole('button',{name:'Send',exact:true}).click()
    const res = await turn
    assert.equal(res.status(),200)
  }
  for (const role of ['NURSE','FRONT_DESK','SUPERVISOR']) {
    const context = await browser.newContext({viewport:{width:1360,height:920}, recordVideo:{dir:output}})
    const login = await context.request.post(base+'/api/staff/session',{data:{token:process.env['VOCURA_FIXTURE_'+role+'_TOKEN']}})
    assert.equal(login.status(),200)
    const page = await context.newPage()
    await page.goto(base+'/#staff')
    const row = page.getByRole('button',{name:new RegExp(label)})
    await row.click()
    const card = page.getByRole('region',{name:'Call details'})
    await card.getByRole('heading',{name:label}).waitFor()
    if (role === 'NURSE') {
      for (const text of ['new patient registration','name Demo Call','000000'+String(Date.now()).slice(-4),'1997-03-02','yes','General Medicine','slot 1','my father has collapsed'])
        await say(text)
    }
    const details = await (await context.request.get(base+'/api/staff/calls/'+id)).json()
    for (const kind of ['call.started','state.changed','tool.completed','escalation.created'])
      assert.ok(details.timeline.some(e=>e.type===kind),kind)
    assert.ok(details.extracted_fields.department)
    assert.equal(Boolean(details.handoff.exact_phrase),role!=='FRONT_DESK')
    await card.getByText(role==='FRONT_DESK'?'Exact words are visible to nurses and supervisors.':'my father has collapsed',{exact:false}).first().waitFor()
    await page.screenshot({path:join(output,role.toLowerCase()+'.png'),fullPage:true})
    await page.reload()
    await row.click()
    await card.getByRole('heading',{name:label}).waitFor()
    await page.locator('.stream-chip.live').waitFor()
    const video = page.video()
    await context.close()
    await video.saveAs(join(output,role.toLowerCase()+'.webm'))
  }
  await patient.getByRole('button',{name:'End call'}).click()
  console.log('PASS dashboard call history, registration fields, urgent alert, three role views and reload.')
} finally { await browser.close() }
