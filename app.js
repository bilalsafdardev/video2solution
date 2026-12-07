// API orchestration and actions for the single React frontend.
import {S, api, notify, post, say} from './components/shared.js'
import {mountReactApp} from './components/react-app.js'
import {onFinish, jobsRefresh, markStarted, stopRun, setJobStatus} from './components/jobs.js'
import {startLive} from './components/live.js'
import {openCitation} from './components/source-leaf.js'

let dialogResolver = null
let load = async () => {}

function requestDialog(dialog) {
  if (dialogResolver) dialogResolver(null)
  return new Promise(resolve => {
    dialogResolver = resolve
    S.dialog = dialog
    notify()
  })
}

const actions = {
  openDrawer(name, options = {}) {
    if (options.workflow) S.intakeWorkflow = options.workflow
    S.drawerTrigger = document.activeElement
    S.drawer = name
    notify()
  },
  closeDrawer() {
    S.drawer = null
    notify()
  },
  closeReader() {
    S.drawer = null
    S.current = null
    S.currentDoc = null
    S.leafOpen = false
    S.leafText = ''
    S.leafName = ''
    S.leafTarget = null
    S.leafStart = 1
    S.reader = {title:'Reader', kind:'Select an item', text:'Select an item from the library.', files:[]}
    notify()
  },
  openMenu(event, descriptor) {
    const anchor = event.currentTarget
    const rect = anchor.getBoundingClientRect()
    S.menu = {
      ...descriptor,
      anchor,
      anchorRect: {left:rect.left, right:rect.right, top:rect.top, bottom:rect.bottom},
    }
    notify()
  },
  closeMenu() {
    const anchor = S.menu?.anchor
    S.menu = null
    notify()
    if (anchor?.isConnected) anchor.focus()
  },
  resolveDialog(value) {
    const resolve = dialogResolver
    dialogResolver = null
    S.dialog = null
    notify()
    resolve?.(value)
  },
  confirm(dialog) {
    return requestDialog(dialog)
  },
  async toggleLeaf() {
    if (S.leafOpen) { S.leafOpen = false; notify(); return }
    if (!S.current || S.currentDoc) return
    try {
      const result = await api('/api/transcript?slug=' + encodeURIComponent(S.current))
      let text = result.ok ? result.text : ''
      if (!text) {
        // Workflow B items have no transcript: show the instruction and attached sources.
        const info = await api('/api/item?slug=' + encodeURIComponent(S.current))
        if (info.ok) {
          const names = (info.files || []).map(f => typeof f === 'string'
            ? f : (f.name || f.path || '')).filter(Boolean)
          text = ['Source material — Workflow B', '', 'Instruction:',
            info.instruction || '(none)', '', 'Attached files:',
            ...names.map(name => '- ' + name)].join('\n')
        }
      }
      S.leafText = text
      S.leafName = 'transcript'
      S.leafTarget = null
      S.leafStart = 1
      S.leafOpen = true
    } catch (error) {
      say('Could not load the source leaf: ' + error.message, 'err')
    }
    notify()
  },
  openSource(name, line) {
    return openCitation(name, line)
  },
  async show(tab='output') {
    if (!S.current) {
      S.reader = {...S.reader, text:'Select an item from the library.', files:[]}
      notify()
      return
    }
    S.activeTab = tab
    try {
      if (tab === 'files') {
        if (S.currentDoc) {
          S.reader = {...S.reader, files:[]}
        } else {
          const result = await api('/api/item?slug=' + encodeURIComponent(S.current))
          S.reader = {...S.reader, files:result.files || [], warnings:result.warnings || [],
            versions:result.versions || [], runId:result.run_id || S.reader.runId || null}
        }
      } else {
        const path = S.currentDoc
          ? '/api/document?id=' + encodeURIComponent(S.currentDoc)
          : `/api/${tab === 'output' ? 'output' : 'transcript'}?slug=` + encodeURIComponent(S.current)
            + (tab === 'output' && S.reader.versionRun && S.reader.versionRun !== S.reader.runId
              ? '&run=' + encodeURIComponent(S.reader.versionRun) : '')
        const result = await api(path)
        S.reader = {...S.reader, text:result.ok ? result.text : `No ${tab} yet — ${result.error || 'pending'}`}
        if (!S.currentDoc) {
          const info = await api('/api/item?slug=' + encodeURIComponent(S.current))
          S.reader = {...S.reader, warnings:info.warnings || [],
            versions:info.versions || [], runId:info.run_id || S.reader.runId || null,
            versionRun: S.reader.versionRun || info.run_id || null}
        }
      }
    } catch (error) {
      S.reader = {...S.reader, text:`Could not load ${tab}: ${error.message}`, files:[]}
    }
    notify()
  },
  async showVersion(runId) {
    if (!S.current || !runId) return
    S.reader = {...S.reader, versionRun:runId}
    try {
      const result = await api('/api/output?slug=' + encodeURIComponent(S.current)
        + '&run=' + encodeURIComponent(runId))
      S.reader = {...S.reader, text:result.ok ? result.text
        : `No deliverable for that version — ${result.error || 'empty'}`}
    } catch (error) {
      S.reader = {...S.reader, text:'Could not load that version: ' + error.message}
    }
    notify()
  },
  async select(slug) {
    S.currentDoc = null
    S.current = slug
    S.activeTab = 'output'
    S.leafOpen = false
    S.leafText = ''
    const item = S.items.find(row => row.slug === slug) || {}
    const kind = [item.output_type, item.workflow && `workflow ${item.workflow}`, item.stage]
      .filter(Boolean).join(', ')
    S.reader = {
      title:item.title || slug, kind:kind || 'Item', outputType:item.output_type || 'Deliverable',
      text:'Loading…', files:[],
      runId:item.run_id || null, versionRun:item.run_id || null, versions:[],
      zip:'/api/files.zip?slug=' + encodeURIComponent(slug),
    }
    S.drawerTrigger = document.activeElement
    S.drawer = 'reader'
    notify()
    await actions.show('output')
  },
  async selectDoc(id) {
    const document = S.docs.find(row => row.id === id)
    if (!document) return
    S.current = id
    S.currentDoc = id
    S.activeTab = 'output'
    S.leafOpen = false
    S.reader = {title:document.name, kind:document.type, outputType:'Document',
                text:'Loading…', files:[]}
    S.drawerTrigger = document.activeElement
    S.drawer = 'reader'
    notify()
    await actions.show('output')
  },
  async run(data, files=[]) {
    say('Starting workflow…')
    try {
      const form = new FormData()
      for (const [key, value] of Object.entries(data)) form.append(key, String(value))
      files.forEach(file => form.append('files', file, file.name))
      const result = await api('/api/run', {method:'POST', body:form})
      if (markStarted(result)) {
        S.drawer = null
        notify()
        const slug = result.slug || result.result?.slug
        if (slug) await actions.select(slug)
      }
    } catch (error) {
      say('Error: ' + error.message, 'err')
    }
  },
  async showGroupFiles(group) {
    const docs = S.docs.filter(d => (d.topic || '') === group)
    S.current = null
    S.currentDoc = null
    S.activeTab = 'files'
    S.reader = {
      title: group, kind: 'Document group',
      files: docs.map(d => ({name:d.name, bytes:d.bytes,
                             path:d.path, docId:d.id})),
      zip: '/api/documents.zip?group=' + encodeURIComponent(group),
    }
    S.drawerTrigger = document.activeElement
    S.drawer = 'reader'
    notify()
  },
  async rename(kind, id, currentTitle) {
    const title = await requestDialog({
      type:'prompt', title:'Rename', message:'Enter a custom name',
      value:currentTitle || '', confirmLabel:'Save name',
    })
    if (!title) return
    try {
      const result = await post('/api/rename', {kind, id, title})
      say(result.ok ? 'Name saved.' : ('Rename failed: ' + result.error),
          result.ok ? 'ok' : 'err')
      if (result.ok) {
        await load()
        if (kind === 'item' && S.current === id) await actions.select(id)
      }
    } catch (error) {
      say('Rename failed: ' + error.message, 'err')
    }
  },
  async newGroup(kind='documents') {
    const name = await requestDialog({
      type:'prompt', title:'New topic group', message:'Group name',
      value:'', confirmLabel:'Create group',
    })
    if (name) await actions.createGroup(name, kind)
  },
  async createGroup(name, kind) {
    if (!name) return
    try {
      const result = await post('/api/groups', {name, kind:kind || 'documents'})
      say(result.ok ? `Group "${result.group.name}" created.` : 'Group failed: ' + result.error,
          result.ok ? 'ok' : 'err')
      if (result.ok) await load()
    } catch (error) {
      say('Group failed: ' + error.message, 'err')
    }
  },
  async deleteGroup(id) {
    const group = S.groups.find(row => row.id === id)
    if (!group) return
    const confirmed = await requestDialog({
      type:'confirm', title:'Delete group',
      message:`Delete "${group.name}"? Items and documents stay in the library; only the group is removed.`,
      danger:true, confirmLabel:'Delete group',
    })
    if (!confirmed) return
    try {
      const result = await api('/api/groups/' + encodeURIComponent(id), {method:'DELETE'})
      say(result.ok ? `Group "${group.name}" deleted.` : 'Delete failed: ' + result.error,
          result.ok ? 'ok' : 'err')
      if (result.ok) await load()
    } catch (error) {
      say('Delete failed: ' + error.message, 'err')
    }
  },
  hide(slug) {
    S.hiddenVideos.add(slug)
    if (S.current === slug) actions.closeReader()
    notify()
  },
  hidePlaylist(name) {
    S.hiddenPlaylists.add(name)
    S.hiddenVideos.add(name)
    S.items.filter(item => item.parent === name).forEach(item => S.hiddenVideos.add(item.slug))
    notify()
  },
  showHidden() {
    S.hiddenVideos.clear()
    S.hiddenDocs.clear()
    S.hiddenPlaylists.clear()
    notify()
  },
  group(slug) {
    const item = S.items.find(row => row.slug === slug)
    S.playlist = item?.parent || slug
    notify()
  },
  filterPlaylist(name) {
    S.playlist = name
    notify()
  },
  async rerun(slug, step) {
    const payload = {slug, step}
    if (step === 'prompt' || step === 'all') {
      const item = await api('/api/item?slug=' + encodeURIComponent(slug))
      const result = await requestDialog({
        type:'rerun', title:'Rerun with an intention',
        stageLabel:step === 'all' ? 'Whole process (regenerates selected deliverable)' : 'Deliverable only',
        instruction:item.instruction || '', batch:false,
      })
      if (!result) return
      if (Object.hasOwn(result, 'instruction')) payload.instruction = result.instruction
    }
    say(`Rerunning ${slug} · ${step}`)
    markStarted(await post('/api/rerun', payload))
  },
  async rerunBatch(name) {
    const batch = S.items.filter(item => item.parent === name || item.slug === name)
      .map(item => item.slug)
    if (!batch.length) return
    const first = await api('/api/item?slug=' + encodeURIComponent(batch[0]))
    const result = await requestDialog({
      type:'rerun', title:'Rerun playlist with an intention',
      stageLabel:'Whole process (regenerates selected deliverables)',
      instruction:first.instruction || '', batch:true,
    })
    if (!result) return
    const payload = {batch, step:'all'}
    if (Object.hasOwn(result, 'instruction')) payload.instruction = result.instruction
    say(`Rerunning ${batch.length} item(s) in ${name}`)
    markStarted(await post('/api/rerun', payload))
  },
  async remove(slug) {
    const item = S.items.find(row => row.slug === slug)
    const confirmed = await requestDialog({
      title:`Remove ${item?.is_playlist ? 'playlist' : 'item'}?`,
      message:`${item?.title || slug} will be moved to trash/ inside this project. You can recover it later.`,
      confirmLabel:'Remove from Library', danger:true,
    })
    if (!confirmed) return
    try {
      const result = await post('/api/remove', {slug})
      say(result.ok ? `Removed ${slug} → trash/ (recoverable).` : 'Remove failed: ' + result.error,
          result.ok ? 'ok' : 'err')
      if (S.current === slug) actions.closeReader()
      await load()
    } catch (error) {
      say('Remove failed: ' + error.message, 'err')
    }
  },
  clearFiles() {
    S.selectedFiles = []
    notify()
  },
  stopRun,
}

load = async function loadData() {
  try {
    const [library, documents, badges, groups] = await Promise.all([
      api('/api/library'), api('/api/documents'), api('/api/badges'), api('/api/groups'),
    ])
    if (library.ok === false) throw new Error(library.error || 'Library refresh failed')
    if (documents.ok === false) throw new Error(documents.error || 'Document refresh failed')
    S.items = library.items || []
    S.docs = documents.documents || []
    S.groups = groups.groups || []
    S.badges = badges
    notify()
  } catch (error) {
    say('Could not load library: ' + error.message, 'err')
  }
}

mountReactApp(actions)

onFinish(async result => {
  if (result.state === 'cancelled') {
    setJobStatus('Stopped', 'stopped')
    say('Stopped by you. State was preserved.', 'err')
  } else if (result.result?.ok) {
    setJobStatus('Completed', 'done')
    say(`Done: ${result.result.slug || 'workflow'} · ${result.result.prompt_engine || ''}`, 'ok')
    actions.clearFiles()
  } else {
    setJobStatus('Run failed', 'failed')
    say('Failed: ' + (result.result?.reason || result.result?.error || 'unknown error'), 'err')
  }
  await load()
  const slug = result.slug || result.result?.slug
  if (slug) await actions.select(slug)
})

startLive({
  onTrash() {
    S.trashRevision++
    notify()
  },
})
load()
