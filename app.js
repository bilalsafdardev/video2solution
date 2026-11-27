// App orchestration: loads data, mounts components, wires actions.
import { $, S, api, post, say, makeWidths } from './components/shared.js'
import { mountIntake } from './components/intake.js'
import { mountLibrary } from './components/library.js'
import { mountReactLibrary } from './components/react-library.js'
import { mountReader } from './components/reader.js'
import { confirmRemove, rerunDialog } from './components/dialogs.js'
import { mountManual } from './components/manual.js'
import { mountTrash } from './components/trash.js'
import { onRefresh, onFinish, jobsRefresh, stopRun, markStarted, setJobStatus } from './components/jobs.js'
import { startLive } from './components/live.js'

const intake = mountIntake($('intake'), {run: runWorkflow})
let library                 // mounted after actions are defined
const reader = mountReader($('reader'), {show})
makeWidths()

const intakeDrawer = $('intakeDrawer'), readerDrawer = $('readerDrawer')
const manualDrawer = $('manualDrawer')
const manual = mountManual($('manual'))
const trashDrawer = $('trashDrawer')
const trash = mountTrash($('trash'))
let activeDrawer = null
const drawerRestoreFocus = new WeakMap()
const FOCUSABLE = 'a[href],button:not(:disabled),input:not(:disabled):not([type="hidden"]),select:not(:disabled),textarea:not(:disabled),[tabindex]:not([tabindex="-1"])'

function openDrawer(drawer, focusTarget, returnFocus=document.activeElement) {
  if (activeDrawer && activeDrawer !== drawer) closeDrawer(activeDrawer, false)
  drawerRestoreFocus.set(drawer, returnFocus)
  drawer.classList.add('open')
  drawer.setAttribute('aria-hidden','false')
  activeDrawer = drawer
  focusTarget.focus()
}
function closeDrawer(drawer, restoreFocus=true) {
  if (!drawer.classList.contains('open')) return
  drawer.classList.remove('open')
  drawer.setAttribute('aria-hidden','true')
  if (activeDrawer === drawer) activeDrawer = null
  const target = drawerRestoreFocus.get(drawer)
  if (restoreFocus && target instanceof HTMLElement && target.isConnected) target.focus()
}
function openIntake() { openDrawer(intakeDrawer, $('closeIntake')) }
function closeIntake() { closeDrawer(intakeDrawer) }
function openReader(returnFocus=document.activeElement) {
  openDrawer(readerDrawer, $('closeReader'), returnFocus)
}
function closeReader() {
  closeDrawer(readerDrawer)
  S.current = null
  reader.setTitle('Reader'); reader.setDoc('Select an item from the library.')
  library && library.render()
}
function openManual() { openDrawer(manualDrawer, $('closeManual')); manual.open() }
function closeManual() { closeDrawer(manualDrawer) }
$('openManual').onclick = openManual
$('closeManual').onclick = closeManual
function openTrash() { openDrawer(trashDrawer, $('closeTrash')); trash.open() }
function closeTrash() { closeDrawer(trashDrawer) }
$('openTrash').onclick = openTrash
$('closeTrash').onclick = closeTrash
$('newRun').onclick = openIntake
$('closeIntake').onclick = closeIntake
$('closeReader').onclick = closeReader
manualDrawer.addEventListener('pointerdown', e => { if (e.target === manualDrawer) closeManual() })
trashDrawer.addEventListener('pointerdown', e => { if (e.target === trashDrawer) closeTrash() })
intakeDrawer.addEventListener('pointerdown', e => { if (e.target === intakeDrawer) closeIntake() })
readerDrawer.addEventListener('pointerdown', e => { if (e.target === readerDrawer) closeReader() })
document.addEventListener('keydown', e => {
  if (!activeDrawer) return
  if (e.key === 'Escape') {
    e.preventDefault()
    closeDrawer(activeDrawer)
    return
  }
  if (e.key !== 'Tab') return
  const focusable = [...activeDrawer.querySelectorAll(FOCUSABLE)]
    .filter(el => el.getClientRects().length > 0)
  if (!focusable.length) { e.preventDefault(); return }
  const first = focusable[0], last = focusable[focusable.length - 1]
  if (e.shiftKey && (document.activeElement === first || document.activeElement === activeDrawer)) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && (document.activeElement === last || document.activeElement === activeDrawer)) {
    e.preventDefault()
    first.focus()
  }
})

async function load() {
  const [lib, docs, badges] = await Promise.all([
    api('/api/library'), api('/api/documents'), api('/api/badges')
  ])
  S.items = lib.items || []
  S.docs = docs.documents || []
  S.badges = badges
  const realItems = S.items.filter(i => !i.synthetic).length
  $('count').textContent = `${realItems} videos · ${S.docs.length} docs`
  library.render()
}

async function show(tab='prompt') {
  if (!S.current) { reader.setTitle('Reader','No item'); reader.setDoc('Select an item from the library.'); return }
  if (tab === 'files') {
    const r = await api('/api/item?slug=' + encodeURIComponent(S.current))
    reader.setFiles(r.files || [])
    return
  }
  const r = await api(`/api/${tab}?slug=` + encodeURIComponent(S.current))
  reader.setDoc(r.ok ? r.text : `No ${tab} yet — ${r.error || 'pending'}`, tab)
}

async function select(slug) {
  const returnFocus = document.activeElement
  S.current = slug
  const item = S.items.find(x => x.slug === slug) || {}
  const kind = [item.workflow && `workflow ${item.workflow}`, item.stage].filter(Boolean).join(' · ')
  reader.setTitle(item.title || slug, kind || 'Item')
  library.render()
  openReader(returnFocus)
  await show(S.activeTab)
}

async function runWorkflow(data) {
  intake.setBusy(true)
  say('Starting workflow…')
  try {
    const fd = new FormData()
    for (const [k,v] of Object.entries(data)) fd.append(k, String(v))
    S.selectedFiles.forEach(f => fd.append('files', f, f.name))
    const r = await api('/api/run', {method:'POST', body:fd})
    if (markStarted(r)) {
      closeIntake()
      const slug = r.slug || (r.result && r.result.slug)
      if (slug) await select(slug)
    }
  } catch(e) { say('Error: ' + e.message, 'err') }
  intake.setBusy(false)
}

const actions = {
  select,
  show,
  cancel: stopRun,
  hide(slug) { S.hiddenVideos.add(slug); if (S.current===slug) { S.current=null; closeReader() } library.render(); show() },
  hidePlaylist(name) { S.hiddenPlaylists.add(name); S.items.filter(i=>i.parent===name).forEach(i=>S.hiddenVideos.add(i.slug)); library.render() },
  showHidden() { S.hiddenVideos.clear(); S.hiddenDocs.clear(); S.hiddenPlaylists.clear(); library.render() },
  group(slug) { const i = S.items.find(x=>x.slug===slug); S.playlist = i?.parent || slug; library.render() },
  filterPlaylist(name) { S.playlist = name; library.render() },
  async rerun(slug, step) {
    const payload = {slug, step}
    if (step === 'prompt' || step === 'all') {
      const item = await api('/api/item?slug=' + encodeURIComponent(slug))
      const choice = await rerunDialog({step, instruction:item.instruction || ''})
      if (!choice) return
      if (Object.prototype.hasOwnProperty.call(choice, 'instruction')) payload.instruction = choice.instruction
    }
    say('Rerunning ' + slug + ' · ' + step)
    markStarted(await post('/api/rerun', payload))
  },
  async rerunBatch(name) {
    const batch = S.items.filter(i => i.parent===name || i.slug===name).map(i=>i.slug)
    if (!batch.length) return
    const first = await api('/api/item?slug=' + encodeURIComponent(batch[0]))
    const choice = await rerunDialog({step:'all', instruction:first.instruction || '', batch:true})
    if (!choice) return
    const payload = {batch, step:'all'}
    if (Object.prototype.hasOwnProperty.call(choice, 'instruction')) payload.instruction = choice.instruction
    say('Rerunning ' + batch.length + ' item(s) in ' + name)
    markStarted(await post('/api/rerun', payload))
  },
  async remove(slug) {
    const ok = await confirmRemove(slug, S.items.find(i=>i.slug===slug)?.is_playlist ? 'playlist' : 'item')
    if (!ok) return
    const r = await post('/api/remove', {slug})
    say(r.ok ? `Removed ${slug} → trash/ (recoverable).` : ('Remove failed: ' + r.error), r.ok?'ok':'err')
    if (S.current===slug) { S.current=null; closeReader() }
    await load(); show()
  },
  async selectDoc(id) {
    const returnFocus = document.activeElement
    const d = S.docs.find(x=>x.id===id)
    if (!d) return
    S.current = id
    reader.setTitle(d.name + ' · ' + d.type)
    openReader(returnFocus)
    const r = await api('/api/document?id=' + encodeURIComponent(id))
    reader.setDoc(r.ok ? r.text : (r.error || 'Document text unavailable.'))
  },
}

// React surface when the vendored builds loaded; vanilla fallback otherwise.
library = (window.React && window.ReactDOM)
  ? mountReactLibrary($('library'), actions)
  : mountLibrary($('library'), actions)

$('stopRun').onclick = () => stopRun()

onRefresh(() => {
  library.render()
  const real = S.items.filter(i => !i.synthetic).length
  $('count').textContent = `${real} videos · ${S.docs.length} docs`
})
onFinish(async v => {
  if (v.state === 'cancelled') {
    setJobStatus('Stopped', 'stopped')
    say('Stopped by you. State was preserved.', 'err')
  }
  else if (v.result?.ok) {
    setJobStatus('Completed', 'done')
    say(`Done: ${v.result.slug || 'workflow'} · ${v.result.prompt_engine || ''}`, 'ok')
    intake.clearFiles()
  } else {
    setJobStatus('Run failed', 'failed')
    say('Failed: ' + (v.result?.reason || v.result?.error || 'unknown error'), 'err')
  }
  await load()
  const slug = v.slug || v.result?.slug
  if (slug) await select(slug)
})

// Initial data load, then live updates (SSE with polling fallback).
library.render()
startLive({onTrash: () => trash.open()})
load()
