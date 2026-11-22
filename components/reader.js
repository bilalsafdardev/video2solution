// Reader component: clear tabs, collapsible metadata, scannable transcript.
import { $, esc, S } from './shared.js'

function formatDoc(text, tab) {
  let body = esc(text || '')
  if (tab === 'transcript') {
    body = body.replace(/(\[\d{2}:\d{2}(?::\d{2})?\])/g, '<span class="ts">$1</span>')
  }
  if (body.startsWith('---\n')) {
    const end = body.indexOf('\n---\n', 4)
    if (end > 0) {
      const meta = body.slice(4, end)
      const rest = body.slice(end + 5)
      return `<details class="metadata"><summary>Metadata</summary>${meta}</details><div class="doc-body">${rest}</div>`
    }
  }
  return `<div class="doc-body">${body || 'No content yet.'}</div>`
}

export function mountReader(root, actions) {
  // Static template only; no user data interpolated here.
  root.innerHTML = `
    <div class="panel-head reader-head">
      <h2 id="readerTitle">Reader</h2>
      <span class="eyebrow" id="readerKind">Select an item</span>
    </div>
    <div class="tabs" role="tablist" aria-label="Reader views">
      <button class="tab on" type="button" role="tab" data-tab="prompt" aria-selected="true">Prompt</button>
      <button class="tab" type="button" role="tab" data-tab="transcript" aria-selected="false">Transcript</button>
      <button class="tab" type="button" role="tab" data-tab="files" aria-selected="false">Files</button>
    </div>
    <div id="doc" class="doc-pane" role="tabpanel" tabindex="0">Select an item from the library to read its prompt or transcript.</div>
    <div id="files" class="scroll hidden" role="tabpanel" tabindex="0"></div>`

  root.querySelectorAll('.tab').forEach(t => t.onclick = () => {
    root.querySelectorAll('.tab').forEach(x => {
      x.classList.remove('on'); x.setAttribute('aria-selected', 'false')
    })
    t.classList.add('on'); t.setAttribute('aria-selected', 'true')
    S.activeTab = t.dataset.tab
    actions.show(S.activeTab)
  })

  return {
    setTitle: (title, kind) => {
      $('readerTitle').textContent = String(title || 'Reader').slice(0,120)
      $('readerKind').textContent = kind || 'Item'
    },
    setDoc: (text, tab=S.activeTab) => {
      $('files').classList.add('hidden')
      $('doc').classList.remove('hidden')
      // User text is HTML-escaped first; only our own markup/timestamp spans are added.
      $('doc').innerHTML = formatDoc(text, tab)
    },
    setFiles: files => {
      $('doc').classList.add('hidden')
      $('files').classList.remove('hidden')
      // Static markup; file names are escaped.
      $('files').innerHTML = files.length ? files.map(f =>
        `<div class="frow"><a href="/api/file?slug=${encodeURIComponent(S.current)}&path=${encodeURIComponent(f.path)}" target="_blank">${esc(f.name)}</a><span class="tag">${(f.bytes/1024).toFixed(0)} KB</span></div>`).join('')
        : '<div class="empty-state">No files attached for this item.</div>'
    },
  }
}
