// React reader for generated deliverables, transcripts, and attached files.
import {S, esc} from './shared.js'

const html = window.htm.bind(window.React.createElement)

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

export function Reader({actions}) {
  const data = S.reader || {}
  const activeTab = S.activeTab
  const tabs = S.currentDoc
    ? [['output', 'Document']]
    : [['output', data.outputType ? data.outputType[0].toUpperCase() + data.outputType.slice(1) : 'Deliverable'],
       ['transcript', 'Transcript'], ['files', 'Files']]
  return html`
    <div className="panel-head reader-head">
      <h2 title=${data.title || 'Reader'}>${data.title || 'Reader'}</h2>
      <span className="eyebrow">${data.kind || 'Select an item'}</span>
    </div>
    <div className="tabs" role="tablist" aria-label="Reader views">
      ${tabs.map(([tab, label]) => html`
        <button key=${tab} className=${activeTab === tab ? 'tab on' : 'tab'}
                type="button" role="tab" data-tab=${tab}
                aria-selected=${activeTab === tab}
                onClick=${() => actions.show(tab)}>${label}</button>`)}
    </div>
    ${activeTab === 'files' ? html`
      <div className="scroll" role="tabpanel" tabIndex="0">
        ${data.files?.length ? data.files.map(file => html`
          <div key=${file.path} className="frow">
            <a href=${'/api/file?slug=' + encodeURIComponent(S.current) +
                     '&path=' + encodeURIComponent(file.path)}
               target="_blank" rel="noopener noreferrer">${file.name}</a>
            <span className="tag">${(file.bytes / 1024).toFixed(0)} KB</span>
          </div>`)
          : html`<div className="empty-state">No files attached for this item.</div>`}
      </div>` : html`
      <div className="doc-pane" role="tabpanel" tabIndex="0"
           dangerouslySetInnerHTML=${{__html: formatDoc(data.text || '', activeTab)}} />`}`
}
