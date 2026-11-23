// Trash drawer: listing, 24 h eligible files, manual selection and a confirming
// purge. Reuses api()/esc() and the modal confirm from dialogs.js.
import { $, esc, api, say } from './shared.js'
import { confirmPurge } from './dialogs.js'

function fmtBytes(n) {
  n = Number(n) || 0
  if (n < 1024) return n + ' B'
  const u = ['KB', 'MB', 'GB']
  let v = n / 1024, i = 0
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++ }
  return v.toFixed(v >= 100 ? 0 : 1) + ' ' + u[i]
}

export function mountTrash(root) {
  // Static template only; rows are rendered from escaped API values below.
  root.innerHTML = `
    <div class="panel-head">
      <h2>Trash</h2>
      <span class="eyebrow">recoverable · 24 h purge</span>
    </div>
    <div class="trash-scroll">
      <div class="trash-summary" id="trashSummary"></div>
      <div class="trash-actions">
        <button class="btn small" id="trashDry" type="button">Dry run</button>
        <button class="btn small danger" id="trashPurge" type="button">Purge now</button>
      </div>
      <div class="eyebrow trash-h">Auto-eligible (24 h rule)</div>
      <div id="trashBig" class="trash-list"></div>
      <div class="eyebrow trash-h">All files — tick to delete now</div>
      <div class="trash-actions">
        <button class="btn small" id="trashAll" type="button">Select all</button>
        <button class="btn small" id="trashNone" type="button">Clear</button>
        <button class="btn small danger" id="trashDel" type="button">Delete selected</button>
      </div>
      <div id="trashFiles" class="trash-list"></div>
      <div class="eyebrow trash-h">Items in trash</div>
      <div id="trashItems" class="trash-list"></div>
    </div>`

  const summary = $('trashSummary'), big = $('trashBig'),
        files = $('trashFiles'), items = $('trashItems')

  const selected = () =>
    [...files.querySelectorAll('.trash-pick:checked')].map(b => b.dataset.path)

  const setDelLabel = () => {
    const n = selected().length
    $('trashDel').textContent = n ? `Delete selected (${n})` : 'Delete selected'
  }

  const fileRow = (f) => {
    // innerHTML is safe here: every API value passes through esc() first.
    const name = esc(String(f.path || '').split('/').pop())
    const meta = `${fmtBytes(f.bytes)} · ${f.age_hours} h` +
      (f.eligible ? ' · auto-eligible' : ' · not auto-eligible')
    const tag = f.eligible ? '<span class="trash-tag">auto</span>' : ''
    return `<label class="trash-row pick">` +
      `<input type="checkbox" class="trash-pick" data-path="${esc(f.path)}" aria-label="Select ${name}">` +
      `<div><span class="trash-name">${name}${tag}</span>` +
      `<span class="trash-meta">${meta}</span></div></label>`
  }

  async function refresh() {
    let d
    try { d = await api('/api/trash') }
    catch (e) { summary.textContent = 'Could not load trash: ' + e.message; return }
    const cfg = d.settings || {}
    summary.innerHTML =
      `<div class="trash-stat"><b>${fmtBytes(d.total_bytes || 0)}</b><span>in trash</span></div>` +
      `<div class="trash-stat"><b>${(d.candidates || []).length}</b><span>auto-eligible</span></div>` +
      `<div class="trash-stat"><b>${(d.items || []).length}</b><span>items</span></div>` +
      `<div class="trash-note">auto purge ${cfg.enabled ? 'on' : 'off'} · ${cfg.max_age_hours} h · ` +
      `≥ ${fmtBytes(cfg.min_bytes || 0)} or media</div>`
    big.innerHTML = (d.candidates || []).length
      ? d.candidates.map(c => `<div class="trash-row">` +
          `<span class="trash-name">${esc(c.path.split('/').pop())}</span>` +
          `<span class="trash-meta">${fmtBytes(c.bytes)} · ${c.age_hours} h · ${esc(c.reason)}</span>` +
        `</div>`).join('')
      : '<div class="trash-empty">No auto-eligible files.</div>'
    const rows = d.files || []
    files.innerHTML = rows.length
      ? rows.map(fileRow).join('')
      : '<div class="trash-empty">Trash has no files.</div>'
    files.querySelectorAll('.trash-pick').forEach(b => { b.onchange = setDelLabel })
    items.innerHTML = (d.items || []).length
      ? d.items.map(i => `<div class="trash-row">` +
          `<span class="trash-name">${esc(i.name)}</span>` +
          `<span class="trash-meta">${i.files} files · ${fmtBytes(i.bytes)}</span>` +
        `</div>`).join('')
      : '<div class="trash-empty">Trash is empty.</div>'
    setDelLabel()
  }

  async function purge(dry) {
    if (!dry) {
      let count = 0
      try { count = (await api('/api/trash')).candidates.length } catch (e) { /* confirm anyway */ }
      if (!(await confirmPurge(count))) return
    }
    const btn = $(dry ? 'trashDry' : 'trashPurge')
    if (btn) { btn.disabled = true; btn.textContent = dry ? 'Checking…' : 'Purging…' }
    try {
      const r = await api('/api/trash/purge', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({confirm: !dry, dry_run: dry}),
      })
      say(dry ? `Dry run: ${r.count} file(s) would be purged.` : `Purged ${r.count} file(s).`)
      await refresh()
    } catch (e) {
      say('Trash action failed: ' + e.message, 'err')
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = dry ? 'Dry run' : 'Purge now' }
    }
  }

  async function purgeSelected() {
    const paths = selected()
    if (!paths.length) { say('Tick at least one file first.', 'err'); return }
    if (!(await confirmPurge(paths.length,
        'selected file(s) will be permanently deleted. This cannot be undone.'))) return
    const btn = $('trashDel')
    btn.disabled = true; btn.textContent = 'Deleting…'
    try {
      const r = await api('/api/trash/purge', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({confirm: true, dry_run: false, paths}),
      })
      const bad = (r.removed || []).filter(x => x.error)
      say(bad.length ? `Deleted ${r.count - bad.length}; ${bad.length} refused.`
                     : `Deleted ${r.count} file(s).`, bad.length ? 'err' : '')
      await refresh()
    } catch (e) {
      say('Delete failed: ' + e.message, 'err')
    } finally {
      btn.disabled = false; setDelLabel()
    }
  }

  $('trashAll').onclick = () => {
    files.querySelectorAll('.trash-pick').forEach(b => { b.checked = true }); setDelLabel()
  }
  $('trashNone').onclick = () => {
    files.querySelectorAll('.trash-pick').forEach(b => { b.checked = false }); setDelLabel()
  }
  $('trashDry').onclick = () => purge(true)
  $('trashPurge').onclick = () => purge(false)
  $('trashDel').onclick = purgeSelected

  return { open: refresh }
}
