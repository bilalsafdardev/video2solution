// Trash drawer: listing, eligible big/media files, dry-run preview and a
// confirming purge. Reuses api()/esc() and the modal confirm from dialogs.js.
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
      <div class="eyebrow trash-h">Eligible big / media files</div>
      <div id="trashBig" class="trash-list"></div>
      <div class="eyebrow trash-h">Items in trash</div>
      <div id="trashItems" class="trash-list"></div>
    </div>`

  const summary = $('trashSummary'), big = $('trashBig'), items = $('trashItems')

  async function refresh() {
    let d
    try { d = await api('/api/trash') }
    catch (e) { summary.textContent = 'Could not load trash: ' + e.message; return }
    const cfg = d.settings || {}
    // All interpolated values come from the API and are escaped first.
    summary.innerHTML =
      `<div class="trash-stat"><b>${fmtBytes(d.total_bytes || 0)}</b><span>in trash</span></div>` +
      `<div class="trash-stat"><b>${(d.candidates || []).length}</b><span>eligible</span></div>` +
      `<div class="trash-stat"><b>${(d.items || []).length}</b><span>items</span></div>` +
      `<div class="trash-note">purge ${cfg.enabled ? 'on' : 'off'} · ${cfg.max_age_hours} h · ` +
      `≥ ${fmtBytes(cfg.min_bytes || 0)} or media</div>`
    big.innerHTML = (d.candidates || []).length
      ? d.candidates.map(c => `<div class="trash-row">` +
          `<span class="trash-name">${esc(c.path.split('/').pop())}</span>` +
          `<span class="trash-meta">${fmtBytes(c.bytes)} · ${c.age_hours} h · ${esc(c.reason)}</span>` +
        `</div>`).join('')
      : '<div class="empty-state">No eligible files.</div>'
    items.innerHTML = (d.items || []).length
      ? d.items.map(i => `<div class="trash-row">` +
          `<span class="trash-name">${esc(i.name)}</span>` +
          `<span class="trash-meta">${i.files} files · ${fmtBytes(i.bytes)}</span>` +
        `</div>`).join('')
      : '<div class="empty-state">Trash is empty.</div>'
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
      say('Trash action failed: ' + e.message, 'error')
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = dry ? 'Dry run' : 'Purge now' }
    }
  }

  $('trashDry').onclick = () => purge(true)
  $('trashPurge').onclick = () => purge(false)

  return { open: refresh }
}
