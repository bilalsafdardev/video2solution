// Shared state and tiny helpers for all UI components.
const baseState = {
  items: [], docs: [], badges: { stages: {}, states: {} },
  current: null, currentDoc: null, activeTab: 'output', selectedFiles: [],
  hiddenVideos: new Set(), hiddenDocs: new Set(), hiddenPlaylists: new Set(),
  filterStage: 'all', filterType: 'all', category: 'all', playlist: 'all', moreOpen: false,
  collapsed: new Set(), expanded: new Set(),
  query: '', jobs: [], jobId: null, finishedJob: null,
  drawer: null, menu: null, dialog: null, notice: '', noticeKind: '',
  runStatus: null, liveStatus: '', refreshError: '',
  trashRevision: 0, reader: {title: 'Reader', kind: 'Select an item', text: '', files: []},
}
export const S = baseState
const listeners = new Set()

export function subscribe(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function notify() {
  listeners.forEach(listener => listener())
}

export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => (
  {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))

export function say(text, kind='') {
  S.notice = String(text || '')
  S.noticeKind = kind
  notify()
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
