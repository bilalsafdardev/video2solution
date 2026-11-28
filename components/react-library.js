// React 18 library surface using the app-wide shared store.
// There is no build step: htm gives JSX-like syntax bound straight to
// React.createElement, and React escapes every text child, so untrusted
// titles/urls can never become markup.
import { S, GROUP_KINDS, stageLabel, categoryOf, jobFor, statusKind, displayedStage,
         subscribe, notify } from './shared.js'
import { playlistCount } from './library-count.js'

// React and htm are loaded locally before this module is imported.
const { useState, useEffect, useRef, Fragment } = window.React || {}
const html = (window.htm && window.React)
  ? window.htm.bind(window.React.createElement)
  : null

const CATS = [['playlists','Playlists'],['courses','Courses'],
              ['long','Videos'],['short','Shorts / Reels'],['documents','Documents']]
const PRIMARY_STAGES = [['all','All'],['active','Active'],['ready','Ready'],['failed','Failed']]
const ACTIVE_STAGES = ['transcribing','documents','prompting']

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
  if (i.workflow) out.push(`workflow ${i.workflow}`)
  if (i.track) out.push(i.track)
  if (i.engine) out.push(i.engine)
  if (i.output_type) out.push(i.output_type)
  if (i.duplicate) out.push('duplicate')
  if (i.has_blueprint) out.push('blueprint')
  return out
}

function courseKey(i) {
  if (i.parent) return i.parent
  const t = String(i.title || i.slug || '')
  return t.split(/[|#:]/)[0].trim().slice(0, 52) || i.slug
}

function isCollapsed(key) {
  if (key.startsWith('pl:') || key.startsWith('course:')) return !S.expanded.has(key)
  return S.collapsed.has(key)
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

function toggleGroup(key) {
  if (key.startsWith('pl:') || key.startsWith('course:')) {
    isCollapsed(key) ? S.expanded.add(key) : S.expanded.delete(key)
  } else {
    isCollapsed(key) ? S.collapsed.delete(key) : S.collapsed.add(key)
  }
  notify()
}

function RowItem({ item, actions }) {
  const job = jobFor(item.slug)
  const extras = extrasFor(item)
  const stage = displayedStage(item)
  return html`
    <article className=${cx('row', S.current === item.slug && 'on', job && 'active')}
             data-slug=${item.slug} aria-busy=${job ? 'true' : 'false'}>
      <div className="rowtop">
        ${item.thumbnail
          ? html`<img className="thumb" src=${item.thumbnail} alt="" width="64" height="40" loading="lazy" referrerPolicy="no-referrer" />`
          : html`<span className=${cx('thumb-accent', 'state-' + statusKind(stage))} aria-hidden="true" />`}
        <button className="row-open" type="button" aria-label=${'Open ' + (item.title || item.slug)}
                onClick=${() => actions.select(item.slug)}>
          <span className="t" title=${item.title || item.slug}>${item.title || item.slug}</span>
        </button>
        <div className="acts">
          <button className="menu-btn" type="button" aria-label="Video actions"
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

function LibraryApp({ actions }) {
  useStore()
  const rootRef = useRef(null)

  const shown = S.items.filter(i => {
    if (S.hiddenVideos.has(i.slug)) return false
    if (S.category !== 'all' && categoryOf(i) !== S.category) return false
    if (S.playlist !== 'all' && i.parent !== S.playlist && i.slug !== S.playlist) return false
    if (!stageMatches(i, S.filterStage)) return false
    if (S.query && !JSON.stringify(i).toLowerCase().includes(S.query)) return false
    return true
  })
  const groups = Object.fromEntries(CATS.map(c => [c[0], []]))
  shown.forEach(i => groups[categoryOf(i)].push(i))
  const libCount = shown.filter(i => !i.synthetic).length
  const docs = S.docs.filter(d => !S.hiddenDocs.has(d.id))
  const docTypes = [...new Set(docs.map(d => d.type))]
  const docRows = docs.filter(d => S.filterType === 'all' || d.type === S.filterType)
  const docTopics = [...new Set(docs.map(d => (d.topic || '').trim()).filter(Boolean))]
  const docsIn = topic => docRows.filter(d => (d.topic || '') === topic)
  const looseDocs = docRows.filter(d => !(d.topic || '').trim())
  const playlists = S.items.filter(i => i.is_playlist && !i.parent).map(i => i.slug)
  const extraStages = Object.keys(S.badges.stages || {})
    .filter(v => !ACTIVE_STAGES.includes(v) && !['ready','failed','cancelled'].includes(v))
  if (S.items.some(i => displayedStage(i) === 'interrupted')) extraStages.push('interrupted')
  const parents = groups.playlists.filter(r => r.is_playlist && !r.parent)
  const loose = groups.playlists.filter(r => !r.is_playlist && !r.parent)
  const courseKeys = [...new Set(groups.courses.map(courseKey))]
  const courseGroups = Object.fromEntries(
    courseKeys.map(k => [k, groups.courses.filter(r => courseKey(r) === k)]))
  const childrenOf = slug => groups.playlists.filter(r => r.parent === slug)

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
  const setType = v => { S.filterType = v; notify() }

  return html`
    <div ref=${rootRef} className="library-content">
    <div className="panel-head">
      <h2>Library <span className="count-pill" id="libCount" role="status" aria-live="polite">${libCount}</span></h2>
      <div style=${{display:'flex', gap:'6px'}}>
        <button className="btn small" id="badgeHelp" type="button" aria-label="Badge legend"
                onClick=${e => actions.openMenu(e, {kind:'badge'})}>Badge legend</button>
        <button className="btn small" id="showHidden" type="button" onClick=${() => actions.showHidden()}>Show hidden</button>
        <select id="newGroupKind" aria-label="New group appears under" value=${S.newGroupKind}
                onChange=${e => { S.newGroupKind = e.target.value; notify() }}>
          ${GROUP_KINDS.map(kind => html`<option key=${kind} value=${kind}>${kind === 'shorts' ? 'Shorts / Reels' : kind[0].toUpperCase() + kind.slice(1)}</option>`)}
        </select>
        <button className="btn small" type="button" id="newGroup"
                onClick=${() => actions.newGroup(S.newGroupKind)}>New topic group</button>
        <button className="btn small" type="button" id="manageGroups"
                aria-expanded=${S.groupsOpen} aria-controls="groupManager"
                onClick=${() => { S.groupsOpen = !S.groupsOpen; notify() }}>Groups</button>
      </div>
    </div>
    <div className="filter-bar">
      <div className="seg-group" id="stageFilters" role="group" aria-label="Filter by stage">
        ${PRIMARY_STAGES.map(f => html`
          <button key=${f[0]} type="button" className=${cx('seg', S.filterStage === f[0] && 'on')}
                  data-stage=${f[0]} aria-pressed=${S.filterStage === f[0]}
                  onClick=${() => setStage(f[0])}>${f[1]}</button>`)}
      </div>
      <button className="btn small" id="moreFilters" type="button" aria-expanded=${S.moreOpen}
              aria-controls="morePanel" onClick=${() => { S.moreOpen = !S.moreOpen; notify() }}>More filters</button>
    </div>
    <div className=${cx('more-panel', !S.moreOpen && 'hidden')} id="morePanel">
      <input id="search" type="search" placeholder="Filter title, state, engine…" aria-label="Filter library"
             value=${S.query} onChange=${e => { S.query = e.target.value; notify() }} />
      <div className="more-row">
        <select id="catFilter" aria-label="Category filter" value=${S.category}
                onChange=${e => { S.category = e.target.value; notify() }}>
          <option value="all">All categories</option>
          <option value="playlists">Playlists</option>
          <option value="courses">Courses</option>
          <option value="long">Videos</option>
          <option value="short">Shorts / Reels</option>
          <option value="documents">Documents</option>
        </select>
        <select id="playlistFilter" aria-label="Playlist filter" value=${S.playlist}
                onChange=${e => { S.playlist = e.target.value; notify() }}>
          <option value="all">All playlists</option>
          ${playlists.map(p => html`<option key=${p} value=${p}>${p}</option>`)}
        </select>
      </div>
      <div className="more-stages" id="moreStages" role="group" aria-label="More stage filters">
        ${[...new Set(extraStages)].map(v => html`
          <button key=${v} type="button" className=${cx('badge', S.filterStage === v && 'on')}
                  data-stage=${v} aria-pressed=${S.filterStage === v}
                  onClick=${() => setStage(v)}>${stageLabel(v)}</button>`)}
      </div>
    </div>
    ${S.groupsOpen && html`
      <section className="group-manager" id="groupManager" aria-label="Topic groups">
        <div className="group-manager-head">
          <h3>Topic groups</h3>
          <span className="helper">Manage groups here. Removing a group keeps its items in the library.</span>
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
      ${CATS.map(c => html`
        <div key=${c[0]} className=${cx('group', !groups[c[0]].length && 'is-empty')}>
          <div className="disclosure-row">
            <button className="disclosure" type="button" data-group=${'cat:' + c[0]}
                    aria-expanded=${!isCollapsed('cat:' + c[0])}
                    onClick=${() => toggleGroup('cat:' + c[0])}>
              <span className="chevron" aria-hidden="true">${isCollapsed('cat:' + c[0]) ? '▸' : '▾'}</span>
              <span className="disclosure-title" title=${c[1]}>${c[1]}</span>
              <span className="num">${c[0] === 'playlists'
                ? playlistCount(groups[c[0]])
                : c[0] === 'documents'
                  ? groups.documents.length + docRows.length
                  : groups[c[0]].length}</span>
            </button>
          </div>
          <div className=${cx('group-body', isCollapsed('cat:' + c[0]) && 'hidden')}>
            ${c[0] === 'playlists' && html`
              <${Fragment}>
                ${parents.map(p => html`
                  <div key=${'pl:' + p.slug} className="subgroup">
                    <div className="disclosure-row">
                      <button className="disclosure" type="button" data-group=${'pl:' + p.slug}
                              aria-expanded=${!isCollapsed('pl:' + p.slug)}
                              onClick=${() => toggleGroup('pl:' + p.slug)}>
                        <span className="chevron" aria-hidden="true">${isCollapsed('pl:' + p.slug) ? '▸' : '▾'}</span>
                        <span className="disclosure-title" title=${p.title || p.slug}>${p.title || p.slug}</span>
                        <span className="num">${childrenOf(p.slug).length}</span>
                      </button>
                      <button className="btn small menu-btn" type="button" data-menu=${p.slug}
                              aria-label="Playlist actions"
                              onClick=${e => actions.openMenu(e, {kind:'playlist',
                              playlist:p.slug, title:p.title || p.slug})}>
                        <span aria-hidden="true">⋯</span>
                      </button>
                    </div>
                    <div className=${cx('subgroup-body', isCollapsed('pl:' + p.slug) && 'hidden')}>
                      ${childrenOf(p.slug).map(r => html`<${RowItem} key=${r.slug} item=${r} actions=${actions} />`)}
                    </div>
                  </div>`)}
                ${loose.map(r => html`<${RowItem} key=${r.slug} item=${r} actions=${actions} />`)}
                ${!groups.playlists.length && html`
                  <div className="empty-hint">None yet. <button className="btn small empty-add" type="button"
                    onClick=${() => actions.openDrawer('intake')}>Add a run</button></div>`}
              <//>`}
            ${c[0] === 'courses' && html`
              <${Fragment}>
                ${courseKeys.map(k => html`
                  <div key=${'course:' + k} className="subgroup">
                    <div className="disclosure-row">
                      <button className="disclosure" type="button" data-group=${'course:' + k}
                              aria-expanded=${!isCollapsed('course:' + k)}
                              onClick=${() => toggleGroup('course:' + k)}>
                        <span className="chevron" aria-hidden="true">${isCollapsed('course:' + k) ? '▸' : '▾'}</span>
                        <span className="disclosure-title" title=${k}>${k}</span>
                        <span className="num">${courseGroups[k].length}</span>
                      </button>
                    </div>
                    <div className=${cx('subgroup-body', isCollapsed('course:' + k) && 'hidden')}>
                      ${courseGroups[k].map(r => html`<${RowItem} key=${r.slug} item=${r} actions=${actions} />`)}
                    </div>
                  </div>`)}
                ${!groups.courses.length && html`
                  <div className="empty-hint">None yet. <button className="btn small empty-add" type="button"
                    onClick=${() => actions.openDrawer('intake')}>Add a run</button></div>`}
              <//>`}
            ${c[0] !== 'playlists' && c[0] !== 'courses' && html`
              <${Fragment}>
                ${c[0] === 'documents' && html`
                  <${Fragment}>
                    <div className="filters">
                      ${docTypes.map(t => html`
                        <button key=${t} type="button" className=${cx('badge', S.filterType === t && 'on')}
                                data-doctype=${t} aria-pressed=${S.filterType === t}
                                onClick=${() => setType(t)}>${t}</button>`)}
                      <button type="button" className=${cx('badge', S.filterType === 'all' && 'on')}
                              data-doctype="all" aria-pressed=${S.filterType === 'all'}
                              onClick=${() => setType('all')}>All types</button>
                    </div>
                    ${docTopics.map(topic => html`
                      <div key=${'doc:' + topic} className="subgroup">
                        <div className="disclosure-row">
                          <button className="disclosure" type="button" data-group=${'doc:' + topic}
                                  aria-expanded=${!isCollapsed('doc:' + topic)}
                                  onClick=${() => toggleGroup('doc:' + topic)}>
                            <span className="chevron" aria-hidden="true">${isCollapsed('doc:' + topic) ? '▸' : '▾'}</span>
                            <span className="disclosure-title" title=${topic}>${topic}</span>
                            <span className="num">${docsIn(topic).length}</span>
                          </button>
                          <button className="btn small" type="button" aria-label=${'Files for ' + topic}
                                  onClick=${() => actions.showGroupFiles(topic)}>Files</button>
                          <button className="btn small menu-btn" type="button" aria-label="Group actions"
                                  onClick=${e => actions.openMenu(e, {kind:'group',
                                    group:(S.groups.find(g => g.name === topic) || {id:topic, name:topic})})}>
                            <span aria-hidden="true">⋯</span>
                          </button>
                        </div>
                        <div className=${cx('subgroup-body', isCollapsed('doc:' + topic) && 'hidden')}>
                          ${docsIn(topic).map(d => html`
                            <div key=${d.id} className="docline">
                              <button type="button" className="docrow" data-doc=${d.id}
                                      onClick=${() => actions.selectDoc(d.id)}>
                                <span>${d.name}</span><span className="tag">${d.type}</span>
                              </button>
                              <button className="btn small menu-btn" type="button" aria-label="Document actions"
                                      onClick=${e => actions.openMenu(e, {kind:'document', doc:d})}>
                                <span aria-hidden="true">⋯</span>
                              </button>
                            </div>`)}
                        </div>
                      </div>`)}
                    ${looseDocs.map(d => html`
                      <div key=${d.id} className="docline">
                        <button type="button" className="docrow" data-doc=${d.id}
                                onClick=${() => actions.selectDoc(d.id)}>
                          <span>${d.name}</span><span className="tag">${d.type}</span>
                        </button>
                        <button className="btn small menu-btn" type="button" aria-label="Document actions"
                                onClick=${e => actions.openMenu(e, {kind:'document', doc:d})}>
                          <span aria-hidden="true">⋯</span>
                        </button>
                      </div>`)}
                  <//>`}
                ${groups[c[0]].map(r => html`<${RowItem} key=${r.slug} item=${r} actions=${actions} />`)}
                ${!groups[c[0]].length && !(c[0] === 'documents' && docRows.length) && html`
                  <div className="empty-hint">None yet. <button className="btn small empty-add" type="button"
                    onClick=${() => actions.openDrawer('intake')}>Add a run</button></div>`}
              <//>`}
          </div>
        </div>`)}
    </div>
    </div>`
}

export { LibraryApp }