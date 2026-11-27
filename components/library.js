import { playlistCount } from './library-count.js'
// Library component: collapsible categories, nested playlist/course dropdowns, badges.
import { $, esc, S, stageLabel, categoryOf, jobFor, statusBadge, statusKind, displayedStage, metaTag } from './shared.js'
import { itemMenu, playlistMenu, badgeMenu, tagMenu } from './dialogs.js'

const CATS = [['playlists','Playlists'],['courses','Courses'],
              ['long','Videos'],['short','Shorts / Reels']]

function extrasFor(i) {
  const out = []
  if (i.child_count) out.push(`${i.child_count} videos`)
  if (i.workflow) out.push(`workflow ${i.workflow}`)
  if (i.track) out.push(i.track)
  if (i.engine) out.push(i.engine)
  if (i.duplicate) out.push('duplicate')
  if (i.has_blueprint) out.push('blueprint')
  return out
}

function courseKey(i) {
  if (i.parent) return i.parent
  const t = String(i.title || i.slug || '')
  return t.split(/[|#:]/)[0].trim().slice(0,52) || i.slug
}

function isCollapsed(key) {
  if (key.startsWith('pl:') || key.startsWith('course:')) return !S.expanded.has(key)
  return S.collapsed.has(key)
}

function toggleGroup(key) {
  if (key.startsWith('pl:') || key.startsWith('course:')) {
    isCollapsed(key) ? S.expanded.add(key) : S.expanded.delete(key)
  } else {
    isCollapsed(key) ? S.collapsed.delete(key) : S.collapsed.add(key)
  }
}

export function mountLibrary(root, actions) {
  // Static template only; no user data interpolated here.
  root.innerHTML = `
    <div class="panel-head">
      <h2>Library <span class="count-pill" id="libCount" role="status" aria-live="polite">0</span></h2>
      <div style="display:flex;gap:6px">
        <button class="btn small" id="badgeHelp" type="button" aria-label="Explain badges">Badges ?</button>
        <button class="btn small" id="showHidden" type="button">Show hidden</button>
      </div>
    </div>
    <div class="filter-bar">
      <div class="seg-group" id="stageFilters" role="group" aria-label="Filter by stage"></div>
      <button class="btn small" id="moreFilters" type="button" aria-expanded="false" aria-controls="morePanel">More filters</button>
    </div>
    <div class="more-panel hidden" id="morePanel">
      <input id="search" type="search" placeholder="Filter title, state, engine…" aria-label="Filter library">
      <div class="more-row">
        <select id="catFilter" aria-label="Category filter">
          <option value="all">All categories</option>
          <option value="playlists">Playlists</option>
          <option value="courses">Courses</option>
          <option value="long">Videos</option>
          <option value="short">Shorts / Reels</option>
        </select>
        <select id="playlistFilter" aria-label="Playlist filter"><option value="all">All playlists</option></select>
      </div>
      <div class="more-stages" id="moreStages" role="group" aria-label="More stage filters"></div>
    </div>
    <div class="scroll" id="list"></div>`

  $('showHidden').onclick = () => actions.showHidden()
  $('badgeHelp').onclick = e => badgeMenu(e.currentTarget)
  $('search').oninput = e => { S.query = e.target.value.toLowerCase(); render() }
  $('catFilter').onchange = e => { S.category = e.target.value; render() }
  $('playlistFilter').onchange = e => { S.playlist = e.target.value; render() }
  $('moreFilters').onclick = e => { e.stopPropagation(); S.moreOpen = !S.moreOpen; render() }
  document.addEventListener('pointerdown', e => {
    if (!S.moreOpen) return
    const panel = $('morePanel'), btn = $('moreFilters')
    if (!panel.contains(e.target) && !btn.contains(e.target)) { S.moreOpen = false; render() }
  })

  const PRIMARY_STAGES = [['all','All'],['active','Active'],['ready','Ready'],['failed','Failed']]
  const ACTIVE_STAGES = ['transcribing','documents','prompting']
  function stageMatches(item, filter) {
    const st = item.stage || 'queued'
    if (filter === 'all') return true
    if (filter === 'active') return ACTIVE_STAGES.includes(st) && Boolean(jobFor(item.slug))
    if (filter === 'interrupted') return displayedStage(item) === 'interrupted'
    if (filter === 'ready') return st === 'ready'
    if (filter === 'failed') return st === 'failed' || st === 'cancelled'
    return st === filter
  }

  function filters() {
    // Primary segmented control: exactly four always-visible filter controls.
    $('stageFilters').innerHTML = PRIMARY_STAGES.map(([v,label]) =>
      `<button type="button" class="seg ${S.filterStage===v?'on':''}" data-stage="${v}" aria-pressed="${S.filterStage===v}">${label}</button>`).join('')
    $('stageFilters').querySelectorAll('button').forEach(b => b.onclick = () => {
      S.filterStage = b.dataset.stage; render()
    })
    // Overflow: exact stages not covered by the primary four.
    const extra = Object.keys(S.badges.stages || {})
      .filter(v => !ACTIVE_STAGES.includes(v) && !['ready','failed','cancelled'].includes(v))
    if (S.items.some(i => displayedStage(i) === 'interrupted')) extra.push('interrupted')
    $('moreStages').innerHTML = [...new Set(extra)].map(v =>
      `<button type="button" class="badge ${S.filterStage===v?'on':''}" data-stage="${esc(v)}" aria-pressed="${S.filterStage===v}">${esc(stageLabel(v))}</button>`).join('')
    $('moreStages').querySelectorAll('button').forEach(b => b.onclick = () => {
      S.filterStage = b.dataset.stage; render()
    })
    $('morePanel').classList.toggle('hidden', !S.moreOpen)
    $('moreFilters').setAttribute('aria-expanded', String(S.moreOpen))
  }

  function rowHTML(i) {
    const j = jobFor(i.slug)
    const stage = displayedStage(i)
    const extras = extrasFor(i)
    const shownTags = extras.slice(0,2).map(metaTag).join('')
    const more = extras.length > 2 ? `<button class="tag more" data-act="more" aria-label="Show ${extras.length-2} more labels">+${extras.length-2}</button>` : ''
    const thumb = i.thumbnail
      ? `<img class="thumb" src="${esc(i.thumbnail)}" alt="" width="64" height="40" loading="lazy" referrerpolicy="no-referrer">`
      : `<span class="thumb-accent state-${statusKind(stage)}" aria-hidden="true"></span>`
    // Static markup; all dynamic values are escaped.
    return `<article class="row ${S.current===i.slug?'on':''} ${j?'active':''}" data-slug="${esc(i.slug)}" aria-busy="${j?'true':'false'}">
      <div class="rowtop">
        ${thumb}
        <button class="row-open" type="button" data-act="open" aria-label="Open ${esc(i.title || i.slug)}">
          <span class="t" title="${esc(i.title || i.slug)}">${esc(i.title || i.slug)}</span>
        </button>
        <div class="acts">
          <button class="menu-btn" data-act="menu" aria-label="Video actions"><span aria-hidden="true">⋯</span></button>
          ${j?'<button class="cancel" data-act="cancel" aria-label="Stop run"><span aria-hidden="true">■</span></button>':''}
        </div>
      </div>
      <div class="m">
        ${statusBadge(stage)}
        ${shownTags}${more}
      </div>
      ${i.error?`<div class="errline" title="${esc(i.error)}">${esc(i.error)}</div>`:''}
    </article>`
  }

  function disclosure(key, label, count, menuSlug) {
    const collapsed = isCollapsed(key)
    return `<div class="disclosure-row">
      <button class="disclosure" type="button" data-group="${esc(key)}" aria-expanded="${!collapsed}">
        <span class="chevron" aria-hidden="true">${collapsed?'▸':'▾'}</span>
        <span class="disclosure-title" title="${esc(label)}">${esc(label)}</span>
        <span class="num">${count}</span>
      </button>
      ${menuSlug?`<button class="btn small" type="button" data-menu="${esc(menuSlug)}" aria-label="Playlist actions"><span aria-hidden="true">⋯</span></button>`:''}
    </div>`
  }

  function nestedGroup(key, label, items, menuSlug) {
    const body = isCollapsed(key) ? 'hidden' : ''
    return `<div class="subgroup">
      ${disclosure(key, label, items.length, menuSlug)}
      <div class="subgroup-body ${body}">${items.map(rowHTML).join('')}</div>
    </div>`
  }

  function categoryHTML(cat, rows) {
    const key = 'cat:' + cat
    const collapsed = isCollapsed(key)
    const count = cat === 'playlists' ? playlistCount(rows) : rows.length
    let content = ''
    if (cat === 'playlists') {
      const parents = rows.filter(r => r.is_playlist && !r.parent)
      const loose = rows.filter(r => !r.is_playlist && !r.parent)
      content = parents.map(p => nestedGroup('pl:'+p.slug, p.title || p.slug,
        rows.filter(r => r.parent === p.slug), p.slug)).join('') +
        loose.map(rowHTML).join('') +
        (rows.length ? '' : '<div class="empty-state">No playlists found.</div>')
    } else if (cat === 'courses') {
      const keys = [...new Set(rows.map(courseKey))]
      content = keys.map(k => nestedGroup('course:'+k, k, rows.filter(r => courseKey(r) === k))).join('') ||
        '<div class="empty-state">No courses found.</div>'
    } else {
      content = rows.map(rowHTML).join('') || '<div class="empty-state">Nothing here yet.</div>'
    }
    return `<div class="group ${rows.length?'':'is-empty'}">
      ${disclosure(key, CATS.find(c=>c[0]===cat)[1], count)}
      <div class="group-body ${collapsed?'hidden':''}">${content}</div>
    </div>`
  }

  function render() {
    // Static shell; dynamic content is escaped in helpers above.
    // Rebuilding the list must not yank the user back to the top.
    const sc = $('list'), keepScroll = sc.scrollTop
    filters()
    const playlists = S.items.filter(i=>i.is_playlist && !i.parent).map(i=>i.slug)
    const plSel = $('playlistFilter')
    const current = plSel.value
    plSel.innerHTML = '<option value="all">All playlists</option>' +
      playlists.map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join('')
    if (playlists.includes(current)) plSel.value = current
    else S.playlist = 'all'

    const docs = S.docs.filter(d => !S.hiddenDocs.has(d.id))
    const docTypes = [...new Set(docs.map(d=>d.type))]
    const shown = S.items.filter(i => {
      if (S.hiddenVideos.has(i.slug)) return false
      if (S.category !== 'all' && categoryOf(i) !== S.category) return false
      if (S.playlist !== 'all' && i.parent !== S.playlist && i.slug !== S.playlist) return false
      if (!stageMatches(i, S.filterStage)) return false
      if (S.query && !JSON.stringify(i).toLowerCase().includes(S.query)) return false
      return true
    })
    $('libCount').textContent = String(shown.filter(i=>!i.synthetic).length)
    const groups = Object.fromEntries(CATS.map(c => [c[0], []]))
    shown.forEach(i => groups[categoryOf(i)].push(i))
    const docRows = docs.filter(d=>S.filterType==='all'||d.type===S.filterType).map(d =>
      `<button class="docrow" type="button" data-doc="${esc(d.id)}"><span>${esc(d.name)}</span>${metaTag(d.type)}</button>`).join('')
    const docEmpty = docs.length
      ? '<div class="empty-state">No documents of this type yet.</div>'
      : '<div class="empty-state">No documents yet. Drop a PDF, note, or image in <b>New run</b> to add one.</div>'

    sc.innerHTML = `
      <div class="group">
        <div class="group-head"><span>Document Library</span><span class="num">${docs.length}</span></div>
        <div class="filters">${docTypes.map(t =>
          `<button type="button" class="badge ${S.filterType===t?'on':''}" data-doctype="${esc(t)}" aria-pressed="${S.filterType===t}">${esc(t)}</button>`).join('')}
          <button type="button" class="badge ${S.filterType==='all'?'on':''}" data-doctype="all" aria-pressed="${S.filterType==='all'}">All types</button></div>
        ${docRows || docEmpty}
      </div>
      ${CATS.map(c => categoryHTML(c[0], groups[c[0]])).join('')}`
    sc.scrollTop = keepScroll

    $('list').querySelectorAll('[data-group]').forEach(b => b.onclick = () => {
      toggleGroup(b.dataset.group); render()
    })
    $('list').querySelectorAll('[data-menu]').forEach(b => b.onclick = e => {
      e.stopPropagation(); playlistMenu(b, b.dataset.menu, actions)
    })
    $('list').querySelectorAll('.row').forEach(el => {
      const item = S.items.find(x=>x.slug===el.dataset.slug)
      el.querySelector('[data-act="open"]').onclick = () => actions.select(el.dataset.slug)
      el.querySelector('[data-act="menu"]').onclick = e => {
        e.stopPropagation(); itemMenu(e.currentTarget, item, actions)
      }
      el.querySelector('[data-act="more"]')?.addEventListener('click', e => {
        e.stopPropagation(); tagMenu(e.currentTarget, extrasFor(item))
      })
      el.querySelector('[data-act="cancel"]')?.addEventListener('click', e => {
        e.stopPropagation(); actions.cancel(jobFor(item.slug)?.id)
      })
    })
    $('list').querySelectorAll('.docrow').forEach(el => el.onclick = () => actions.selectDoc(el.dataset.doc))
    $('list').querySelectorAll('[data-doctype]').forEach(b => b.onclick = () => {
      S.filterType = b.dataset.doctype; render()
    })
  }

  return { render }
}
