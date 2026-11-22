// Vue 3 library surface (global build, vendored at /static/vendor/vue).
// Mirrors components/library.js markup and renders reactively from the shared
// store S, so jobsRefresh() updates rows with no manual render() call.
// app.js falls back to the vanilla component when the vendored build is absent.
import { S, stageLabel, categoryOf, jobFor, statusKind } from './shared.js'
import { itemMenu, playlistMenu, badgeMenu, tagMenu } from './dialogs.js'
import { playlistCount } from './library-count.js'

const CATS = [['playlists','Playlists'],['courses','Courses'],
              ['long','Long Form Content'],['short','Short Form Content']]
const PRIMARY_STAGES = [['all','All'],['active','Active'],['ready','Ready'],['failed','Failed']]
const ACTIVE_STAGES = ['transcribing','documents','prompting']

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

function stageMatches(item, filter) {
  const st = item.stage || 'queued'
  if (filter === 'all') return true
  if (filter === 'active') return ACTIVE_STAGES.includes(st)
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
}

const RowItem = {
  name: 'RowItem',
  components: {},
  props: {
    item: {type: Object, required: true},
    actions: {type: Object, required: true},
  },
  // Static markup; every dynamic value goes through Vue's escaped {{ }} or a
  // bound attribute, so untrusted titles/urls can never become markup.
  template: `
    <article class="row" :class="{on: S.current===item.slug, active: jobFor(item.slug)}"
             :data-slug="item.slug" :aria-busy="jobFor(item.slug) ? 'true' : 'false'">
      <div class="rowtop">
        <img v-if="item.thumbnail" class="thumb" :src="item.thumbnail" alt="" loading="lazy" referrerpolicy="no-referrer">
        <span v-else class="thumb-accent" :class="'state-' + statusKind(item.stage || 'queued')" aria-hidden="true"></span>
        <button class="row-open" type="button" :aria-label="'Open ' + (item.title || item.slug)" @click="actions.select(item.slug)">
          <span class="t" :title="item.title || item.slug">{{ item.title || item.slug }}</span>
        </button>
        <div class="acts">
          <button class="menu-btn" type="button" aria-label="Video actions" @click="openMenu"><span aria-hidden="true">⋯</span></button>
          <button v-if="jobFor(item.slug)" class="cancel" type="button" aria-label="Stop run" @click="cancel"><span aria-hidden="true">■</span></button>
        </div>
      </div>
      <div class="m">
        <span class="badge-status" :class="'state-' + statusKind(item.stage || 'queued')">{{ stageLabel(item.stage || 'queued') }}</span>
        <span v-for="(t, idx) in extrasFor(item).slice(0, 2)" :key="idx" class="tag">{{ t }}</span>
        <button v-if="extrasFor(item).length > 2" class="tag more" type="button"
                :aria-label="'Show ' + (extrasFor(item).length - 2) + ' more labels'" @click="more">
          +{{ extrasFor(item).length - 2 }}
        </button>
      </div>
      <div v-if="item.error" class="errline" :title="item.error">{{ item.error }}</div>
    </article>`,
  setup(props) {
    return {
      S, jobFor, statusKind, stageLabel, extrasFor,
      openMenu: e => itemMenu(e.currentTarget, props.item, props.actions),
      more: e => tagMenu(e.currentTarget, extrasFor(props.item)),
      cancel: () => props.actions.cancel(jobFor(props.item.slug)?.id),
    }
  },
}

const LibraryApp = {
  name: 'LibraryApp',
  components: { RowItem },
  props: { actions: {type: Object, required: true} },
  template: `
    <div class="panel-head">
      <h2>Library <span class="count-pill" id="libCount" role="status" aria-live="polite">{{ libCount }}</span></h2>
      <div style="display:flex;gap:6px">
        <button class="btn small" id="badgeHelp" type="button" aria-label="Explain badges" @click="badgeHelp">Badges ?</button>
        <button class="btn small" id="showHidden" type="button" @click="actions.showHidden()">Show hidden</button>
      </div>
    </div>
    <div class="filter-bar">
      <div class="seg-group" id="stageFilters" role="group" aria-label="Filter by stage">
        <button v-for="f in PRIMARY_STAGES" :key="f[0]" type="button" class="seg"
                :class="{on: S.filterStage===f[0]}" :data-stage="f[0]"
                :aria-pressed="S.filterStage===f[0]" @click="S.filterStage=f[0]">{{ f[1] }}</button>
      </div>
      <button class="btn small" id="moreFilters" type="button" :aria-expanded="S.moreOpen"
              aria-controls="morePanel" @click="S.moreOpen=!S.moreOpen">More filters</button>
    </div>
    <div class="more-panel" :class="{hidden: !S.moreOpen}" id="morePanel">
      <input id="search" type="search" placeholder="Filter title, state, engine…" aria-label="Filter library" v-model="S.query">
      <div class="more-row">
        <select id="catFilter" aria-label="Category filter" v-model="S.category">
          <option value="all">All categories</option>
          <option value="playlists">Playlists</option>
          <option value="courses">Courses</option>
          <option value="long">Long Form</option>
          <option value="short">Short Form</option>
        </select>
        <select id="playlistFilter" aria-label="Playlist filter" v-model="S.playlist">
          <option value="all">All playlists</option>
          <option v-for="p in playlists" :key="p" :value="p">{{ p }}</option>
        </select>
      </div>
      <div class="more-stages" id="moreStages" role="group" aria-label="More stage filters">
        <button v-for="v in extraStages" :key="v" type="button" class="badge"
                :class="{on: S.filterStage===v}" :data-stage="v"
                :aria-pressed="S.filterStage===v" @click="S.filterStage=v">{{ stageLabel(v) }}</button>
      </div>
    </div>
    <div class="scroll" id="list">
      <div class="group">
        <div class="group-head"><span>Document Library</span><span class="num">{{ docs.length }}</span></div>
        <div class="filters">
          <button v-for="t in docTypes" :key="t" type="button" class="badge"
                  :class="{on: S.filterType===t}" :data-doctype="t"
                  :aria-pressed="S.filterType===t" @click="S.filterType=t">{{ t }}</button>
          <button type="button" class="badge" :class="{on: S.filterType==='all'}" data-doctype="all"
                  :aria-pressed="S.filterType==='all'" @click="S.filterType='all'">All types</button>
        </div>
        <button v-for="d in docRows" :key="d.id" type="button" class="docrow" :data-doc="d.id"
                @click="actions.selectDoc(d.id)"><span>{{ d.name }}</span><span class="tag">{{ d.type }}</span></button>
        <div v-if="!docRows.length" class="empty-state">
          <template v-if="docs.length">No documents of this type yet.</template>
          <template v-else>No documents yet. Drop a PDF, note, or image in <b>New run</b> to add one.</template>
        </div>
      </div>
      <div v-for="c in CATS" :key="c[0]" class="group" :class="{'is-empty': !groups[c[0]].length}">
        <div class="disclosure-row">
          <button class="disclosure" type="button" :data-group="'cat:' + c[0]"
                  :aria-expanded="!isCollapsed('cat:' + c[0])" @click="toggleGroup('cat:' + c[0])">
            <span class="chevron" aria-hidden="true">{{ isCollapsed('cat:' + c[0]) ? '▸' : '▾' }}</span>
            <span class="disclosure-title" :title="c[1]">{{ c[1] }}</span>
            <span class="num">{{ c[0]==='playlists' ? playlistCount(groups[c[0]]) : groups[c[0]].length }}</span>
          </button>
        </div>
        <div class="group-body" :class="{hidden: isCollapsed('cat:' + c[0])}">
          <template v-if="c[0]==='playlists'">
            <div v-for="p in parents" :key="'pl:' + p.slug" class="subgroup">
              <div class="disclosure-row">
                <button class="disclosure" type="button" :data-group="'pl:' + p.slug"
                        :aria-expanded="!isCollapsed('pl:' + p.slug)" @click="toggleGroup('pl:' + p.slug)">
                  <span class="chevron" aria-hidden="true">{{ isCollapsed('pl:' + p.slug) ? '▸' : '▾' }}</span>
                  <span class="disclosure-title" :title="p.title || p.slug">{{ p.title || p.slug }}</span>
                  <span class="num">{{ childrenOf(p.slug).length }}</span>
                </button>
                <button class="btn small" type="button" :data-menu="p.slug" aria-label="Playlist actions" @click="plMenu"><span aria-hidden="true">⋯</span></button>
              </div>
              <div class="subgroup-body" :class="{hidden: isCollapsed('pl:' + p.slug)}">
                <RowItem v-for="r in childrenOf(p.slug)" :key="r.slug" :item="r" :actions="actions" />
              </div>
            </div>
            <RowItem v-for="r in loose" :key="r.slug" :item="r" :actions="actions" />
            <div v-if="!groups.playlists.length" class="empty-state">No playlists found.</div>
          </template>
          <template v-else-if="c[0]==='courses'">
            <div v-for="k in courseKeys" :key="'course:' + k" class="subgroup">
              <div class="disclosure-row">
                <button class="disclosure" type="button" :data-group="'course:' + k"
                        :aria-expanded="!isCollapsed('course:' + k)" @click="toggleGroup('course:' + k)">
                  <span class="chevron" aria-hidden="true">{{ isCollapsed('course:' + k) ? '▸' : '▾' }}</span>
                  <span class="disclosure-title" :title="k">{{ k }}</span>
                  <span class="num">{{ courseGroups[k].length }}</span>
                </button>
              </div>
              <div class="subgroup-body" :class="{hidden: isCollapsed('course:' + k)}">
                <RowItem v-for="r in courseGroups[k]" :key="r.slug" :item="r" :actions="actions" />
              </div>
            </div>
            <div v-if="!groups.courses.length" class="empty-state">No courses found.</div>
          </template>
          <template v-else>
            <RowItem v-for="r in groups[c[0]]" :key="r.slug" :item="r" :actions="actions" />
            <div v-if="!groups[c[0]].length" class="empty-state">Nothing here yet.</div>
          </template>
        </div>
      </div>
    </div>`,
  setup(props) {
    const { computed, onMounted, onUnmounted } = window.Vue
    const actions = props.actions

    const shown = computed(() => S.items.filter(i => {
      if (S.hiddenVideos.has(i.slug)) return false
      if (S.category !== 'all' && categoryOf(i) !== S.category) return false
      if (S.playlist !== 'all' && i.parent !== S.playlist && i.slug !== S.playlist) return false
      if (!stageMatches(i, S.filterStage)) return false
      if (S.query && !JSON.stringify(i).toLowerCase().includes(S.query)) return false
      return true
    }))
    const groups = computed(() => {
      const g = Object.fromEntries(CATS.map(c => [c[0], []]))
      shown.value.forEach(i => g[categoryOf(i)].push(i))
      return g
    })
    const libCount = computed(() => shown.value.filter(i => !i.synthetic).length)
    const docs = computed(() => S.docs.filter(d => !S.hiddenDocs.has(d.id)))
    const docTypes = computed(() => [...new Set(docs.value.map(d => d.type))])
    const docRows = computed(() => docs.value.filter(d => S.filterType === 'all' || d.type === S.filterType))
    const playlists = computed(() => S.items.filter(i => i.is_playlist && !i.parent).map(i => i.slug))
    const extraStages = computed(() => Object.keys(S.badges.stages || {})
      .filter(v => !ACTIVE_STAGES.includes(v) && !['ready','failed','cancelled'].includes(v)))
    const parents = computed(() => groups.value.playlists.filter(r => r.is_playlist && !r.parent))
    const loose = computed(() => groups.value.playlists.filter(r => !r.is_playlist && !r.parent))
    const courseKeys = computed(() => [...new Set(groups.value.courses.map(courseKey))])
    const courseGroups = computed(() => Object.fromEntries(
      courseKeys.value.map(k => [k, groups.value.courses.filter(r => courseKey(r) === k)])))

    const onPointerDown = e => {
      if (!S.moreOpen) return
      const panel = document.getElementById('morePanel'), btn = document.getElementById('moreFilters')
      if (!panel.contains(e.target) && !btn.contains(e.target)) S.moreOpen = false
    }
    onMounted(() => document.addEventListener('pointerdown', onPointerDown))
    onUnmounted(() => document.removeEventListener('pointerdown', onPointerDown))

    return {
      S, actions, CATS, PRIMARY_STAGES, stageLabel, isCollapsed, toggleGroup, playlistCount,
      libCount, groups, docs, docTypes, docRows, playlists, extraStages,
      parents, loose, courseKeys, courseGroups,
      childrenOf: slug => groups.value.playlists.filter(r => r.parent === slug),
      badgeHelp: e => badgeMenu(e.currentTarget),
      plMenu: e => playlistMenu(e.currentTarget, e.currentTarget.dataset.menu, actions),
    }
  },
}

export function mountVueLibrary(root, actions) {
  const { createApp } = window.Vue
  const app = createApp(LibraryApp, { actions })
  app.mount(root)
  // Vue owns this DOM now; the vanilla render() entry point becomes a no-op.
  return { render() {}, unmount: () => app.unmount() }
}
