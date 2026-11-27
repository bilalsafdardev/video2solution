// Dialogs and compact check-list menus (avoid button clutter).
import { $, esc, S, stageLabel } from './shared.js'

function closeMenus() {
  document.querySelectorAll('.menu').forEach(m => m.remove())
}

export function openMenu(anchor, entries) {
  closeMenus()
  const opener = document.activeElement
  const menu = document.createElement('div')
  menu.className = 'menu'
  menu.setAttribute('role', 'menu')
  const r = anchor.getBoundingClientRect()
  menu.style.left = Math.min(r.left, innerWidth-210) + 'px'
  menu.style.top = Math.min(r.bottom+4, innerHeight-260) + 'px'
  for (const e of entries) {
    const b = document.createElement('button')
    b.type = 'button'
    b.setAttribute('role', 'menuitem')
    b.textContent = e.label
    if (e.danger) b.style.color = 'var(--err)'
    b.onclick = () => { closeMenus(); e.action?.() }
    menu.appendChild(b)
  }
  document.body.appendChild(menu)
  const first = menu.querySelector('button')
  first?.focus()
  const onKey = ev => {
    if (ev.key === 'Escape') { closeMenus(); opener?.focus?.(); document.removeEventListener('keydown', onKey) }
  }
  document.addEventListener('keydown', onKey)
  const off = ev => {
    if (!menu.contains(ev.target)) {
      closeMenus(); document.removeEventListener('pointerdown', off); document.removeEventListener('keydown', onKey)
    }
  }
  setTimeout(() => document.addEventListener('pointerdown', off), 0)
  return menu
}

export function confirmRemove(name, kind='item') {
  return new Promise(resolve => {
    const wrap = document.createElement('div')
    wrap.className = 'modal-wrap'
    // Static markup only; name/kind are HTML-escaped with esc() before insertion.
    wrap.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
      <h3 id="confirm-title">Remove ${esc(kind)}?</h3>
      <p><b>${esc(name)}</b> will be moved to <code>trash/</code> inside this project. Nothing is permanently deleted; you can restore it later.</p>
      <div class="actions">
        <button class="btn" data-act="cancel">Cancel</button>
        <button class="btn danger" data-act="remove">Remove from Library</button>
      </div>
    </div>`
    $('overlay-root').appendChild(wrap)
    const cancel = wrap.querySelector('[data-act="cancel"]')
    const remove = wrap.querySelector('[data-act="remove"]')
    const previous = document.activeElement
    const close = value => {
      document.removeEventListener('keydown', onKey)
      wrap.remove(); previous?.focus?.(); resolve(value)
    }
    const onKey = ev => {
      if (ev.key === 'Escape') close(false)
      if (ev.key === 'Tab') {
        const items = [cancel, remove]
        const idx = items.indexOf(document.activeElement)
        if (ev.shiftKey && idx <= 0) { ev.preventDefault(); remove.focus() }
        else if (!ev.shiftKey && idx === items.length-1) { ev.preventDefault(); cancel.focus() }
      }
    }
    document.addEventListener('keydown', onKey)
    cancel.onclick = () => close(false)
    remove.onclick = () => close(true)
    cancel.focus()
  })
}

export function rerunDialog({step, instruction, batch=false}) {
  const stageNames = {
    all: 'Whole process (regenerates PROMPT.md)',
    prompt: 'Prompt only (regenerates PROMPT.md)',
  }
  return new Promise(resolve => {
    const wrap = document.createElement('div')
    wrap.className = 'modal-wrap'
    // Static markup only; stored instruction is assigned via textarea.value below.
    wrap.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="rerun-title">
      <h3 id="rerun-title">Rerun with an intention</h3>
      <label for="rerun-stage">Stage</label>
      <input id="rerun-stage" type="text" readonly>
      <label for="rerun-instruction">Intention / instruction for this rerun</label>
      <textarea id="rerun-instruction" aria-describedby="rerun-help rerun-error"></textarea>
      <p id="rerun-help">${batch ? 'A new intention will be saved for every selected item.' : 'Choose the saved intention or edit it for this rerun.'}</p>
      <p id="rerun-error" role="status" aria-live="polite"></p>
      <div class="actions">
        <button class="btn" data-act="cancel">Cancel</button>
        <button class="btn" data-act="stored">Use stored intention</button>
        <button class="btn primary" data-act="custom">Run with this intention</button>
      </div>
    </div>`
    $('overlay-root').appendChild(wrap)
    const stage = wrap.querySelector('#rerun-stage')
    const field = wrap.querySelector('#rerun-instruction')
    const error = wrap.querySelector('#rerun-error')
    const cancel = wrap.querySelector('[data-act="cancel"]')
    const stored = wrap.querySelector('[data-act="stored"]')
    const custom = wrap.querySelector('[data-act="custom"]')
    stage.value = stageNames[step] || String(step)
    field.value = instruction || ''
    const previous = document.activeElement
    const close = result => {
      document.removeEventListener('keydown', onKey)
      wrap.remove(); previous?.focus?.(); resolve(result)
    }
    const onKey = ev => {
      if (ev.key === 'Escape') close(null)
      if (ev.key === 'Tab') {
        const items = [cancel, stored, custom]
        const idx = items.indexOf(document.activeElement)
        if (ev.shiftKey && (idx <= 0 || document.activeElement === field)) { ev.preventDefault(); custom.focus() }
        else if (!ev.shiftKey && (idx === items.length - 1 || document.activeElement === field)) { ev.preventDefault(); cancel.focus() }
      }
    }
    document.addEventListener('keydown', onKey)
    cancel.onclick = () => close(null)
    stored.onclick = () => close({reuse: true})
    custom.onclick = () => {
      if (!field.value.trim()) { error.textContent = 'Write an intention first.'; field.focus(); return }
      close({instruction: field.value.trim()})
    }
    field.focus()
  })
}

export function confirmPurge(count, what) {
  const body = what || 'big/media file(s) older than 24 hours will be permanently deleted. Small text files stay.'
  return new Promise(resolve => {
    const wrap = document.createElement('div')
    wrap.className = 'modal-wrap'
    // Static markup only; count is a number.
    wrap.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="purge-title">
      <h3 id="purge-title">Purge trash?</h3>
      <p><b>${Number(count) || 0}</b> ${body}</p>
      <div class="actions">
        <button class="btn" data-act="cancel">Cancel</button>
        <button class="btn danger" data-act="purge">Purge permanently</button>
      </div>
    </div>`
    $('overlay-root').appendChild(wrap)
    const cancel = wrap.querySelector('[data-act="cancel"]')
    const purge = wrap.querySelector('[data-act="purge"]')
    const previous = document.activeElement
    const close = value => {
      document.removeEventListener('keydown', onKey)
      wrap.remove(); previous?.focus?.(); resolve(value)
    }
    const onKey = ev => {
      if (ev.key === 'Escape') close(false)
      if (ev.key === 'Tab') {
        const items = [cancel, purge]
        const idx = items.indexOf(document.activeElement)
        if (ev.shiftKey && idx <= 0) { ev.preventDefault(); purge.focus() }
        else if (!ev.shiftKey && idx === items.length - 1) { ev.preventDefault(); cancel.focus() }
      }
    }
    document.addEventListener('keydown', onKey)
    cancel.onclick = () => close(false)
    purge.onclick = () => close(true)
    cancel.focus()
  })
}

export function badgeMenu(anchor) {
  const stages = Object.entries(S.badges.stages || {})
  const desc = {
    queued: 'Registered but not started. Use the item menu → Rerun to begin.',
    transcribing: 'Video is being transcribed to Markdown.',
    documents: 'Uploads are being converted to text.', prompting: 'Building the deliverable from the extracted evidence.',
    ready: 'Prompt is ready to use.', failed: 'Step failed; use the menu to rerun.',
    cancelled: 'You stopped the flow; state was kept.', removed: 'Moved to trash/.',
  }
  openMenu(anchor, stages.map(([k,v]) => ({ label: `${v} — ${desc[k] || 'Library badge.'}` })))
}

export function tagMenu(anchor, tags) {
  openMenu(anchor, tags.map(t => ({ label: String(t) })))
}

export function itemMenu(anchor, item, actions) {
  const entries = [
    {label:'Select / open reader', action:()=>actions.select(item.slug)},
    {label:'Hide this video', action:()=>actions.hide(item.slug)},
    {label:'Playlist: group with parent', action:()=>actions.group(item.slug)},
    {label:'Rerun whole process', action:()=>actions.rerun(item.slug,'all')},
    {label:'Rerun: transcribe only', action:()=>actions.rerun(item.slug,'transcribe')},
    {label:'Rerun: documents only', action:()=>actions.rerun(item.slug,'documents')},
    {label:'Rerun: prompt only', action:()=>actions.rerun(item.slug,'prompt')},
    {label:'Remove from Library…', danger:true, action:()=>actions.remove(item.slug)},
  ]
  openMenu(anchor, entries)
}

export function playlistMenu(anchor, playlist, actions) {
  openMenu(anchor, [
    {label:'Filter to this playlist', action:()=>actions.filterPlaylist(playlist)},
    {label:'Hide entire playlist', action:()=>actions.hidePlaylist(playlist)},
    {label:'Rerun all in playlist', action:()=>actions.rerunBatch(playlist)},
    {label:'Remove playlist…', danger:true, action:()=>actions.remove(playlist)},
  ])
}
