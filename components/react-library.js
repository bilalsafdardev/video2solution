// React 18 library surface using the app-wide shared store.
// There is no build step: htm gives JSX-like syntax bound straight to
// React.createElement, and React escapes every text child, so untrusted
// titles/urls can never become markup.
import { S, stageLabel, categoryOf, jobFor, statusKind, displayedStage, subscribe,
         notify, runSummary, GROUP_KINDS } from './shared.js'
import { playlistCount } from './library-count.js'

// React and htm are loaded locally before this module is imported.
const { useState, useEffect, useRef, Fragment } = window.React || {}
const html = (window.htm && window.React)
  ? window.htm.bind(window.React.createElement)
  : null

// One taxonomy: kind is a filter, never page structure.
const KINDS = [['all', 'All kinds'], ['long', 'Videos'], ['short', 'Shorts / Reels'],
               ['courses', 'Courses'], ['playlists', 'Playlists'], ['documents', 'Documents']]
const PRIMARY_STAGES = [['all', 'All'], ['active', 'Active'], ['ready', 'Ready'],
                        ['failed', 'Failed']]
const ACTIVE_STAGES = ['transcribing', 'documents', 'prompting']

function useStore() {
  const [, force] = useState(0)
  useEffect(() => {
    return subscribe(() => force(n => n + 1))
  }, [])
}

const cx = (...xs) => xs.filter(Boolean).join(' ')

function extrasFor(i) {
  const out = []
  if (i.child_count) out.push(`${i.child_count} videos`)
  if (i.bundle === 'documents') {
    out.push(`${i.input_files?.length || 0} inputs in 1 bundle`)
    out.push('1 collective output')
  } else if (i.workflow) {
    out.push(i.workflow === 'B' ? 'My files' : 'Video link')
  }
  if (i.track) out.push(i.track)
  if (i.engine) out.push(i.engine)
  if (i.output_type) out.push(i.output_type)
  if (i.duplicate) out.push('duplicate')
  if (i.has_blueprint) out.push('blueprint')
  return out
}

function isCollapsed(key) {
  return S.collapsed.has(key)
}

function toggleGroup(key) {
  isCollapsed(key) ? S.collapsed.delete(key) : S.collapsed.add(key)
  notify()
}

function stageMatches(item, filter) {
  const st = item.stage || 'queued'
  if (filter === 'all') return true
  if (filter === 'active') return ACTIVE_STAGES.includes(st) && Boolean(jobFor(item.slug))
  if (filter === 'interrupted') return displayedStage(item) === 'interrupted'
  if (filter === 'ready') return st === 'ready'
  if (filter === 'failed') return st === 'failed' || st === 'cancelled'
  return st === filter
}

function RowItem({ item, actions }) {
  const job = jobFor(item.slug)
  const extras = extrasFor(item)
  const stage = displayedStage(item)
  return html`
    <article className=${cx('row', S.current === item.slug && 'on', job && 'active')}
             data-slug=${item.slug} aria-busy=${job ? 'true' : 'false'}>
      <div className="rowtop">
        <span className=${cx('thumb-accent', 'state-' + statusKind(stage))} aria-hidden="true" />
        <button className="row-open" type="button" aria-label=${'Open ' + (item.title || item.slug)}
                onClick=${() => actions.select(item.slug)}>
          <span className="t" title=${item.title || item.slug}>${item.title || item.slug}</span>
        </button>
        ${Number(item.version || 1) > 1 && html`
          <span className="ver-chip" title=${`Version ${item.version} of ${item.version_count}`}>
            v${item.version}
          </span>`}
        <div className="acts">
          <button className="menu-btn" type="button" aria-label="Run actions"
                  onClick=${e => actions.openMenu(e, {kind:'item', item})}>
            <span aria-hidden="true">⋯</span>
          </button>
          ${job && html`
            <button className="cancel" type="button" aria-label="Stop run"
                    onClick=${() => actions.cancel(job.id)}>
              <span aria-hidden="true">■</span>
            </button>`}
        </div>
      </div>
      <div className="m">
        <span className=${cx('badge-status', 'state-' + statusKind(stage))}>${stageLabel(stage)}</span>
        ${extras.slice(0, 2).map((t, idx) => html`<span key=${idx} className="tag">${t}</span>`)}
        ${extras.length > 2 && html`
          <button className="tag more" type="button"
                  aria-label=${'Show ' + (extras.length - 2) + ' more labels'}
                  onClick=${e => actions.openMenu(e, {kind:'tags', tags:extras})}>
            +${extras.length - 2}
          </button>`}
      </div>
      ${item.error && html`<div className="errline" title=${item.error}>${item.error}</div>`}
    </article>`
}

// A playlist is a batch label over child runs, not a run of its own.
function BatchItem({ parent, children, actions }) {
  const key = 'pl:' + parent.slug
  const open = !isCollapsed(key)
  return html`
    <section className="batch" data-batch=${parent.slug}>
      <div className="batch-head">
        <button className="batch-toggle" type="button" aria-expanded=${open}
                onClick=${() => toggleGroup(key)}>
          <span className="chevron" aria-hidden="true">${open ? '▾' : '▸'}</span>
          <span className="batch-title" title=${parent.title || parent.slug}>${parent.title || parent.slug}</span>
        </button>
        <span className="tag">playlist</span>
        <span className="num" aria-label=${`${children.length} videos`}>${children.length}</span>
        <button className="menu-btn" type="button" aria-label="Playlist actions"
                onClick=${e => actions.openMenu(e, {kind:'playlist',
                playlist:parent.slug, title:parent.title || parent.slug})}>
          <span aria-hidden="true">⋯</span>
        </button>
      </div>
      ${open && html`
        <div className="batch-body">
          ${children.length
            ? children.map(r => html`<${RowItem} key=${r.slug} item=${r} actions=${actions} />`)
            : html`<div className="empty-hint">No videos in this playlist match the filters.</div>`}
        </div>`}
    </section>`
}

function LibraryApp({ actions }) {
  useStore()
  const rootRef = useRef(null)

  const matches = item => {
    if (S.hiddenVideos.has(item.slug)) return false
    if (S.category !== 'all' && categoryOf(item) !== S.category) return false
    if (S.playlist !== 'all' && item.parent !== S.playlist && item.slug !== S.playlist) return false
    if (!stageMatches(item, S.filterStage)) return false
    if (S.query && !JSON.stringify(item).toLowerCase().includes(S.query.toLowerCase())) return false
    return true
  }

  const shown = S.items.filter(matches)
  const leaves = shown.filter(item => !item.parent)
  const childrenBy = {}
  shown.filter(item => item.parent).forEach(child => {
    (childrenBy[child.parent] = childrenBy[child.parent] || []).push(child)
  })
  const visible = runSummary(shown)
  const playlists = S.items.filter(i => i.is_playlist && !i.parent).map(i => i.slug)
  const playlistTotal = playlistCount(S.items)
  const extraStages = Object.keys(S.badges.stages || {})
    .filter(v => !ACTIVE_STAGES.includes(v) && !['ready','failed','cancelled'].includes(v))
  if (S.items.some(i => displayedStage(i) === 'interrupted')) extraStages.push('interrupted')

  // Legacy documents whose run is gone are surfaced, never hidden.
  const owners = new Set(S.items.map(i => i.slug))
  const orphanDocs = (S.docs || []).filter(doc => {
    if (S.hiddenDocs.has(doc.id) || owners.has(doc.owner)) return false
    if (S.category !== 'all' && S.category !== 'documents') return false
    if (S.filterStage !== 'all' && S.filterStage !== 'ready') return false
    if (S.query && !JSON.stringify(doc).toLowerCase().includes(S.query.toLowerCase())) return false
    return true
  })

  useEffect(() => {
    if (!S.moreOpen) return
    const onPointerDown = e => {
      const root = rootRef.current
      const panel = root?.querySelector('#morePanel')
      const button = root?.querySelector('#moreFilters')
      if (panel && button && !panel.contains(e.target) && !button.contains(e.target)) {
        S.moreOpen = false
        notify()
      }
    }
    document.addEventListener('pointerdown', onPointerDown)
    return () => document.removeEventListener('pointerdown', onPointerDown)
  }, [S.moreOpen])

  const setStage = v => { S.filterStage = v; notify() }
  const clearFilters = () => {
    S.query = ''
    S.filterStage = 'all'
    S.category = 'all'
    S.playlist = 'all'
    notify()
  }
  const hasFilters = Boolean(S.query) || S.filterStage !== 'all' || S.category !== 'all' || S.playlist !== 'all'
  const nothingAtAll = !S.items.some(i => !i.synthetic) && !orphanDocs.length

  return html`
    <div ref=${rootRef} className="library-content">
    <div className="panel-head">
      <h2>Runs <span className="count-pill" id="libCount" role="status" aria-live="polite">${visible.runs}</span></h2>
      <div className="head-actions">
        <button className="btn small" id="moreFilters" type="button" aria-expanded=${S.moreOpen}
                aria-controls="morePanel" onClick=${() => { S.moreOpen = !S.moreOpen; notify() }}>
          Filters${hasFilters ? ' •' : ''}
        </button>
      </div>
    </div>
    <div className="filter-bar" role="search" aria-label="Filter runs">
      <input id="search" type="search" placeholder="Search runs…" aria-label="Search runs"
             value=${S.query} onChange=${e => { S.query = e.target.value; notify() }} />
      <div className="seg-group" role="group" aria-label="Filter by state">
        ${PRIMARY_STAGES.map(f => html`
          <button key=${f[0]} type="button" className=${cx('seg', S.filterStage === f[0] && 'on')}
                  data-stage=${f[0]} aria-pressed=${S.filterStage === f[0]}
                  onClick=${() => setStage(f[0])}>${f[1]}</button>`)}
      </div>
      <select id="kindFilter" aria-label="Filter by kind" value=${S.category}
              onChange=${e => { S.category = e.target.value; notify() }}>
        ${KINDS.map(k => html`<option key=${k[0]} value=${k[0]}>${k[1]}${k[0] === 'playlists' && playlistTotal ? ` (${playlistTotal})` : ''}</option>`)}
      </select>
    </div>
    <div className=${cx('more-panel', !S.moreOpen && 'hidden')} id="morePanel">
      <div className="more-row">
        <select id="playlistFilter" aria-label="Playlist filter" value=${S.playlist}
                onChange=${e => { S.playlist = e.target.value; notify() }}>
          <option value="all">All playlists</option>
          ${playlists.map(p => html`<option key=${p} value=${p}>${p}</option>`)}
        </select>
        <button className="btn small" id="showHidden" type="button"
                onClick=${() => actions.showHidden()}>Show hidden</button>
        <button className="btn small" id="badgeHelp" type="button" aria-label="Badge legend"
                onClick=${e => actions.openMenu(e, {kind:'badge'})}>Badge legend</button>
        <button className="btn small" type="button" id="manageGroups"
                aria-expanded=${S.groupsOpen} aria-controls="groupManager"
                onClick=${() => { S.groupsOpen = !S.groupsOpen; notify() }}>Groups</button>
      </div>
      <div className="more-row">
        <select id="newGroupKind" aria-label="New groups go under" value=${S.newGroupKind}
                onChange=${e => { S.newGroupKind = e.target.value; notify() }}>
          ${GROUP_KINDS.map(kind => html`<option key=${kind} value=${kind}>${kind === 'shorts' ? 'Shorts / Reels' : kind[0].toUpperCase() + kind.slice(1)}</option>`)}
        </select>
        <button className="btn small" type="button" id="newGroup"
                onClick=${() => actions.newGroup(S.newGroupKind)}>New topic group</button>
      </div>
      ${[...new Set(extraStages)].length ? html`
        <div className="more-stages" id="moreStages" role="group" aria-label="More state filters">
          ${[...new Set(extraStages)].map(v => html`
            <button key=${v} type="button" className=${cx('badge', S.filterStage === v && 'on')}
                    data-stage=${v} aria-pressed=${S.filterStage === v}
                    onClick=${() => setStage(v)}>${stageLabel(v)}</button>`)}
        </div>` : ''}
    </div>
    ${S.groupsOpen && html`
      <section className="group-manager" id="groupManager" aria-label="Topic groups">
        <div className="group-manager-head">
          <h3>Topic groups</h3>
          <span className="helper">Removing a group keeps its runs in the library.</span>
        </div>
        <div className="group-manager-list">
          ${S.groups.length ? S.groups.map(group => html`
            <div key=${group.id} className="group-manager-row">
              <span className="group-manager-name">${group.name}</span>
              <span className="tag">${group.kind}</span>
              <span className="group-manager-actions">
                <button className="btn small" type="button"
                        onClick=${() => actions.rename('group', group.id, group.name)}>Rename</button>
                <button className="btn small danger" type="button"
                        onClick=${() => actions.deleteGroup(group.id)}>Delete</button>
              </span>
            </div>`) : html`<div className="empty-state">No topic groups yet.</div>`}
        </div>
      </section>`}
    <div className="scroll" id="list">
      ${leaves.map(item => item.is_playlist
        ? html`<${BatchItem} key=${'pl:' + item.slug} parent=${item}
                children=${childrenBy[item.slug] || []} actions=${actions} />`
        : html`<${RowItem} key=${item.slug} item=${item} actions=${actions} />`)}
      ${orphanDocs.length ? html`
        <section className="orphan-files" aria-label="Unattached files">
          <div className="empty-hint">Unattached files (their run is gone)</div>
          ${orphanDocs.map(doc => html`
            <div key=${doc.id} className="docline">
              <button type="button" className="docrow" data-doc=${doc.id}
                      onClick=${() => actions.selectDoc(doc.id)}>
                <span>${doc.name}</span><span className="tag">${doc.type}</span>
              </button>
              <button className="btn small menu-btn" type="button" aria-label="File actions"
                      onClick=${e => actions.openMenu(e, {kind:'document', doc})}>
                <span aria-hidden="true">⋯</span>
              </button>
            </div>`)}
        </section>` : ''}
      ${!leaves.length && !orphanDocs.length && html`
        <div className="empty-state empty-runs">
          ${nothingAtAll
            ? html`<b>No runs yet.</b> Start one with <b>＋ New run</b>.`
            : html`<b>No runs match these filters.</b>
                   <button className="btn small" type="button" onClick=${clearFilters}>Clear filters</button>`}
        </div>`}
    </div>
    </div>`
}

export { LibraryApp }
