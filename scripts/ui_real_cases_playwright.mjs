#!/usr/bin/env node
/**
 * Headed Playwright run of the 15 real cases on a running video2solution-ui server.
 * Measures UI submit->terminal-state time and scores output against golden points.
 *
 * Usage:
 *   node scripts/ui_real_cases_playwright.mjs --base http://127.0.0.1:8765 --out data/evals/ui-real-cases.json
 *
 * Notes:
 * - Uses the already-running server (does NOT start/stop it).
 * - Expects golden files: tests/golden/real-*.json (draft points written earlier).
 * - For video cases uses Workflow A (URL). For local files uses Workflow B (file upload).
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import {chromium} from '/usr/lib/node_modules/@playwright/cli/node_modules/playwright-core/index.mjs'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..')
const BASE = arg('--base', 'http://127.0.0.1:8765')
const OUT = arg('--out', path.join(ROOT, 'data/evals/ui-real-cases.json'))
const HEADED = !process.argv.includes('--headless')
const INSTRUCTION = 'Write a short note summarizing the key points.'

function arg(name, def) {
  const i = process.argv.indexOf(name)
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : def
}

const CASES = [
  {id:'real-03-3d-shorts-antigravity', kind:'url', workflow:'A', url:'https://www.youtube.com/watch?v=JmR5zS42Bt8'},
  {id:'real-04-docker-sandboxes', kind:'url', workflow:'A', url:'https://www.youtube.com/watch?v=lOqIh3iZy6U'},
  {id:'real-05-claude-code-playlist', kind:'url', workflow:'A', url:'https://youtube.com/playlist?list=PLdwZyfu3B9tcSIsWzKqQ99lE0ml2v4d0N&si=2Yg9pXPqx-Oz2dXr', playlist:true},
  {id:'real-06-build-sell-claude-code-course', kind:'url', workflow:'A', url:'https://youtu.be/mpALXah_PBg?si=57jrFF1sxz-iTdQ2'},
  {id:'real-07-5-mcp-servers-claude-code', kind:'url', workflow:'A', url:'https://youtube.com/shorts/aX7QAfld7hs?si=XEWMu_Y9Tmjs8mfJ'},
  {id:'real-01-ai-5000-hours', kind:'file', workflow:'B', file:'/home/devbilal/Downloads/12 Lessons from 5,000 Hours Building with AI_ Resource Guide.pdf'},
  {id:'real-08-gamma-proposal-generation', kind:'file', workflow:'B', file:'/home/devbilal/Downloads/Gamma Proposal Generation.json'},
  {id:'real-09-how-rea-works', kind:'file', workflow:'B', file:'/home/devbilal/Downloads/How-REA-Works.html'},
  {id:'real-10-seo-ai-seo-tutorial', kind:'url', workflow:'A', url:'https://youtu.be/Z2aCQ5YKaTU?si=b19qPIcvUEO5iqfL'},
  {id:'real-02-claude-code-best-practices', kind:'file', workflow:'B', file:'/home/devbilal/Downloads/Anthropic Engineer Explains_ The New Way to Use Claude Code.pdf'},
  {id:'real-11-freelancer-working-too-hard', kind:'url', workflow:'A', url:'https://youtube.com/shorts/hZ5QqzbI7mk?si=BPgvQI7dytepBoP4'},
  {id:'real-12-7-ai-engineering-projects', kind:'file', workflow:'B', file:'/home/devbilal/Documents/7_ai_engineering_projects_presentation.html'},
  {id:'real-13-ugc-ads-veo-sora', kind:'file', workflow:'B', file:'/home/devbilal/Downloads/UGC Ads Veo & Sora.json'},
  {id:'real-14-3-inspo-sites-ai-design', kind:'url', workflow:'A', url:'https://youtube.com/shorts/JqBQgq9tLu0?si=R_xPYU0K7AA-XqD6'},
  {id:'real-15-am-3ovxwnhu-unavailable', kind:'url', workflow:'A', url:'https://www.youtube.com/watch?v=Am-3OVXWNHU'},
]

async function loadGolden(id) {
  const p = path.join(ROOT, 'tests/golden', id + '.json')
  return JSON.parse(await fs.readFile(p, 'utf8'))
}

function norm(s) { return String(s || '').toLowerCase() }
function scoreOutput(text, golden) {
  const t = norm(text)
  const facts = golden.expected_facts || []
  const missing = []
  for (const f of facts) {
    const needle = String(f)
    const hit = needle.startsWith('re:') ? new RegExp(needle.slice(3), 'i').test(String(text || '')) : t.includes(norm(needle))
    if (!hit) missing.push(f)
  }
  const forbidden = (golden.forbidden || []).filter(x => t.includes(norm(x)))
  return {
    facts_total: facts.length,
    facts_hit: facts.length - missing.length,
    coverage: facts.length ? (facts.length - missing.length) / facts.length : 0,
    missing,
    forbidden_hits: forbidden,
  }
}

async function api(pathname) {
  const r = await fetch(BASE + pathname)
  return await r.json()
}

async function waitForTerminal(slug, timeoutMs = 10 * 60 * 1000) {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    const data = await api('/api/item?slug=' + encodeURIComponent(slug))
    const st = data?.item?.state || data?.state
    if (['ready', 'failed', 'cancelled'].includes(st)) return {state: st, item: data.item || data}
    await new Promise(r => setTimeout(r, 3000))
  }
  return {state: 'timeout', item: null}
}

async function newestSlugBefore(page) {
  const data = await api('/api/library')
  return new Set((data.items || []).map(i => i.slug || i.name))
}

async function openNewRun(page, workflow) {
  await page.goto(BASE, {waitUntil: 'domcontentloaded'})
  await page.getByRole('button', {name: /New run/i}).click()
  await page.getByRole('radio', {name: workflow === 'A' ? /Video link/i : /My files/i}).check()
}

async function submitCase(page, c) {
  await openNewRun(page, c.workflow)
  if (c.workflow === 'A') {
    await page.locator('#url').fill(c.url)
    if (c.playlist) await page.locator('#isPlaylist').check()
  } else {
    await page.locator('input[type="file"]').setInputFiles(c.file)
  }
  await page.locator('#instr').fill(INSTRUCTION)
  await page.locator('#outputType').selectOption('note')
  const before = await newestSlugBefore(page)
  const t0 = Date.now()
  await page.getByRole('button', {name: /Start run/i}).click()
  // wait for nav/status; capture slug by diffing library
  let slug = null
  for (let i = 0; i < 60; i++) {
    await page.waitForTimeout(2000)
    const data = await api('/api/library')
    const items = data.items || []
    const fresh = items.find(it => !before.has(it.slug || it.name))
    if (fresh) { slug = fresh.slug || fresh.name; break }
    // also accept if URL changed to item page
    const m = page.url().match(/[?&]slug=([^&]+)/)
    if (m) { slug = decodeURIComponent(m[1]); break }
  }
  if (!slug) {
    // fallback: pick most recently touched item matching source
    const data = await api('/api/library')
    const items = (data.items || []).sort((a,b)=>String(b.mtime||'').localeCompare(String(a.mtime||'')))
    slug = items[0]?.slug || items[0]?.name || null
  }
  const term = slug ? await waitForTerminal(slug) : {state:'no-slug', item:null}
  const ms = Date.now() - t0
  return {slug, ms, ...term}
}

async function main() {
  const browser = await chromium.launch({headless: !HEADED})
  const context = await browser.newContext({viewport:{width:1440, height:1000}})
  const page = await context.newPage()
  const results = []
  for (const c of CASES) {
    const golden = await loadGolden(c.id)
    let row = {id: c.id, kind: c.kind, source: c.url || c.file, started_at: new Date().toISOString()}
    try {
      const r = await submitCase(page, c)
      row = {...row, ...r}
      if (r.item?.output_file || r.state === 'ready') {
        const out = await api('/api/output?slug=' + encodeURIComponent(r.slug))
        row.output_chars = (out.text || '').length
        row.quality = scoreOutput(out.text || '', golden)
      } else {
        row.output_chars = 0
        row.quality = scoreOutput('', golden)
      }
      row.error = r.item?.error || null
    } catch (e) {
      row.state = 'error'
      row.error = String(e && e.message || e)
      row.quality = scoreOutput('', golden)
    }
    results.push(row)
    console.log(JSON.stringify({id:row.id, state:row.state, ms:row.ms, coverage:row.quality?.coverage, forbidden:row.quality?.forbidden_hits?.length}))
  }
  await browser.close()
  const summary = {
    base: BASE, headed: HEADED, when: new Date().toISOString(),
    total: results.length,
    ready: results.filter(r=>r.state==='ready').length,
    failed: results.filter(r=>r.state==='failed').length,
    errors: results.filter(r=>!['ready','failed'].includes(r.state)).length,
    avg_coverage: results.reduce((a,r)=>a+(r.quality?.coverage||0),0)/results.length,
    forbidden_hits: results.reduce((a,r)=>a+(r.quality?.forbidden_hits?.length||0),0),
    results,
  }
  await fs.mkdir(path.dirname(OUT), {recursive:true})
  await fs.writeFile(OUT, JSON.stringify(summary, null, 2))
  console.log('WROTE', OUT)
}

main().catch(e => { console.error(e); process.exit(1) })
