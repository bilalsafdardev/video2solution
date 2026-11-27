// API orchestration and actions for the single React frontend.
import {S, api, notify, post, say} from './components/shared.js'
import {mountReactApp} from './components/react-app.js'
import {onFinish, jobsRefresh, markStarted, stopRun, setJobStatus} from './components/jobs.js'
import {startLive} from './components/live.js'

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
  openDrawer(name) {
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
          S.reader = {...S.reader, files:result.files || []}
        }
      } else {
        const path = S.currentDoc
          ? '/api/document?id=' + encodeURIComponent(S.currentDoc)
          : `/api/${tab === 'output' ? 'output' : 'transcript'}?slug=` + encodeURIComponent(S.current)
        const result = await api(path)
        S.reader = {...S.reader, text:result.ok ? result.text : `No ${tab} yet — ${result.error || 'pending'}`}
      }
    } catch (error) {
      S.reader = {...S.reader, text:`Could not load ${tab}: ${error.message}`, files:[]}
    }
    notify()
  },
  async select(slug) {
    S.currentDoc = null
    S.current = slug
    S.activeTab = 'output'
    const item = S.items.find(row => row.slug === slug) || {}
    const kind = [item.output_type, item.workflow && `workflow ${item.workflow}`, item.stage]
      .filter(Boolean).join(' · ')
    S.reader = {
      title:item.title || slug, kind:kind || 'Item', outputType:item.output_type || 'Deliverable',
      text:'Loading…', files:[],
    }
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
    S.reader = {title:document.name, kind:document.type, outputType:'Document',
                text:'Loading…', files:[]}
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
    const [library, documents, badges] = await Promise.all([
      api('/api/library'), api('/api/documents'), api('/api/badges'),
    ])
    if (library.ok === false) throw new Error(library.error || 'Library refresh failed')
    if (documents.ok === false) throw new Error(documents.error || 'Document refresh failed')
    S.items = library.items || []
    S.docs = documents.documents || []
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
