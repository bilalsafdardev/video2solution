// Shared state and tiny helpers for all UI components.
const baseState = {
  items: [], docs: [], badges: { stages: {}, states: {} },
  current: null, activeTab: 'prompt', selectedFiles: [],
  hiddenVideos: new Set(), hiddenDocs: new Set(), hiddenPlaylists: new Set(),
  filterStage: 'all', filterType: 'all', category: 'all', playlist: 'all', moreOpen: false,
  collapsed: new Set(), expanded: new Set(),
  query: '', jobs: [], jobId: null, finishedJob: null,
}
// With the vendored React builds loaded, the store is a plain object and the
// React library surface re-renders itself whenever app.js calls render().
// Without them it stays the same plain object, so the vanilla UI works unchanged.
export const S = baseState

export const $ = id => document.getElementById(id)
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => (
  {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
export const clamp = (v,a,b) => Math.min(Math.max(v,a), Math.max(a,b))

export function say(text, kind='') {
  const m = $('msg')
  if (!m) return
  m.textContent = text
  m.className = kind
}

export async function api(path, options={}) {
  const r = await fetch(path, options)
  return r.json()
}

export async function post(path, body) {
  return api(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)})
}

export async function hashFile(file) {
  const buf = await file.arrayBuffer()
  const digest = await crypto.subtle.digest('SHA-256', buf)
  return [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2,'0')).join('')
}

export function stageLabel(stage) {
  return S.badges.stages?.[stage] || String(stage || 'queued').replace(/[-_]/g,' ').replace(/\b\w/g,c=>c.toUpperCase())
}

// §5.1: status badges (solid, state color, icon) and metadata tags (outline, muted)
// are enforced here once so every surface stays consistent.
const STATUS_KIND = {
  queued: 'queued', transcribing: 'active', documents: 'active', prompting: 'active',
  ready: 'ready', failed: 'failed', cancelled: 'stopped', removed: 'stopped',
  interrupted: 'interrupted',
}
export function statusKind(stage) {
  return STATUS_KIND[stage] || 'queued'
}
export function statusBadge(stage) {
  return `<span class="badge-status state-${statusKind(stage)}">${esc(stageLabel(stage))}</span>`
}
const RUNNING_STAGES = new Set(['transcribing', 'documents', 'prompting'])
export function displayedStage(item) {
  const stage = item.stage || 'queued'
  return RUNNING_STAGES.has(stage) && !jobFor(item.slug) ? 'interrupted' : stage
}
export function metaTag(text) {
  return `<span class="tag">${esc(text)}</span>`
}

export function categoryOf(i) {
  if (i.is_playlist || i.parent) return 'playlists'
  const d = Number(i.duration) || 0
  const t = (i.title || '').toLowerCase()
  if (/\b(course|bootcamp|workshop|masterclass|full course)\b/.test(t) || d >= 1800) return 'courses'
  if (d > 0 && d <= 180) return 'short'
  return 'long'
}

export function jobFor(slug) {
  return S.jobs.find(j => j.slug === slug || j.id === slug)
}

export function makeWidths() {
  let widths = { w1:360, w2:350 }
  try { Object.assign(widths, JSON.parse(localStorage.getItem('v2s-widths') || '{}')) } catch(e) {}
  const gutters = [...document.querySelectorAll('.gutter')]
  const apply = () => {
    document.documentElement.style.setProperty('--w1', widths.w1 + 'px')
    document.documentElement.style.setProperty('--w2', widths.w2 + 'px')
    gutters.forEach(g => {
      const value = g.dataset.side === '0' ? widths.w1 : widths.w2
      g.setAttribute('aria-valuenow', String(Math.round(value)))
    })
  }
  apply()
  const save = () => localStorage.setItem('v2s-widths', JSON.stringify(widths))
  let drag = null
  gutters.forEach(g => {
    const side = g.dataset.side
    g.setAttribute('tabindex', '0')
    g.setAttribute('role', 'separator')
    g.setAttribute('aria-orientation', 'vertical')
    g.setAttribute('aria-label', side === '0' ? 'Resize intake panel' : 'Resize library panel')
    g.setAttribute('aria-valuemin', '280')
    g.addEventListener('keydown', e => {
      const dir = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
      if (!dir) return
      e.preventDefault()
      const step = 16 * (e.shiftKey ? 3 : 1) * dir
      if (side === '0') widths.w1 = clamp(widths.w1 + step, 280, Math.max(300, innerWidth-620))
      else widths.w2 = clamp(widths.w2 + step, 280, Math.max(280, innerWidth-widths.w1-380))
      apply(); save()
    })
    g.addEventListener('pointerdown', e => {
      drag = {side, x:e.clientX, w1:widths.w1, w2:widths.w2, el:g}
      g.setPointerCapture(e.pointerId); g.classList.add('drag'); e.preventDefault()
    })
    g.addEventListener('pointermove', e => {
      if (!drag) return
      const dx = e.clientX - drag.x
      if (drag.side === '0') widths.w1 = clamp(drag.w1+dx, 280, Math.max(300, innerWidth-620))
      else widths.w2 = clamp(drag.w2+dx, 280, Math.max(280, innerWidth-widths.w1-380))
      apply()
    })
    const end = () => {
      if (!drag) return
      drag.el.classList.remove('drag'); drag = null; save()
    }
    g.addEventListener('pointerup', end); g.addEventListener('pointercancel', end)
  })
}
