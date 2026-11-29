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

function leafLines(text) {
  let body = String(text || '')
  if (body.startsWith('---\n')) {
    const end = body.indexOf('\n---\n', 4)
    if (end > 0) body = body.slice(end + 5)
  }
  return body.split('\n').slice(0, 160).map(line => {
    const m = /^(\[\d{2}:\d{2}(?::\d{2})?\])\s*(.*)$/.exec(line)
    return m ? {ts:m[1], text:m[2]} : {ts:'', text:line}
  }).filter(row => row.text.trim())
}

export function Reader({actions}) {
  const data = S.reader || {}
  const activeTab = S.activeTab
  const tabs = S.currentDoc
    ? [['output', 'Document']]
    : [['output', data.outputType ? data.outputType[0].toUpperCase() + data.outputType.slice(1) : 'Deliverable'],
       ['transcript', 'Transcript'], ['files', 'Files']]
  const fileRow = file => html`
    <div key=${file.docId || file.path} className="frow">
      <a href=${file.docId
        ? '/api/document-file?id=' + encodeURIComponent(file.docId)
        : '/api/file?slug=' + encodeURIComponent(S.current) +
          '&path=' + encodeURIComponent(file.path) + '&download=1'}
         download=${file.name}>${file.name}</a>
      <span className="frow-actions">
        <span className="tag">${(file.bytes / 1024).toFixed(0)} KB</span>
        <a className="btn small" href=${file.docId
          ? '/api/document-file?id=' + encodeURIComponent(file.docId)
          : '/api/file?slug=' + encodeURIComponent(S.current) +
            '&path=' + encodeURIComponent(file.path) + '&download=1'}
           download=${file.name}>Download</a>
      </span>
    </div>`
  const inputFiles = (data.files || []).filter(f => String(f.path || '').startsWith('inputs/'))
  const outputFiles = (data.files || []).filter(f => !String(f.path || '').startsWith('inputs/'))
  return html`
    <div className="panel-head reader-head">
      <h2 title=${data.title || 'Reader'}>${data.title || 'Reader'}</h2>
      <span className="head-actions">
        ${!S.currentDoc && activeTab !== 'files' && html`
          <button className="btn small" type="button" aria-expanded=${Boolean(S.leafOpen)}
                  onClick=${() => actions.toggleLeaf()}>
            ${S.leafOpen ? 'Hide source leaf' : 'Source leaf'}
          </button>`}
        <span className="count-pill">${data.kind || 'Select an item'}</span>
      </span>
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
        ${data.zip && html`
          <a className="btn small dl-all" href=${data.zip}
             download=${(data.title || 'files') + '.zip'}>Download all (.zip)</a>`}
        ${data.files?.length ? html`
          ${inputFiles.length && html`
            <section className="file-section" aria-label="Input bundle">
              <div className="file-section-head">Input bundle <span className="count-pill">${inputFiles.length} ${inputFiles.length === 1 ? 'file' : 'files'}</span></div>
              ${inputFiles.map(fileRow)}
            </section>`}
          ${outputFiles.length && html`
            <section className="file-section" aria-label="Collective output">
              <div className="file-section-head">Collective output <span className="count-pill">${outputFiles.length} ${outputFiles.length === 1 ? 'file' : 'files'}</span></div>
              ${outputFiles.map(fileRow)}
            </section>`}
        ` : html`<div className="empty-state">No files attached for this item.</div>`}
      </div>` : html`
      ${S.leafOpen && data.outputType !== 'Document' && html`
        <div className="leaf" role="region" aria-label="Source leaf">
          <div className="leaf-head"><span>Source leaf</span><span>${esc(data.title || '')}</span></div>
          <div className="leaf-note">Transcript lines from this item, in source order. Check each claim here before using the deliverable.</div>
          ${leafLines(S.leafText).map((row, index) => html`
            <div className="leaf-line" key=${index}>
              ${row.ts && html`<span className="ts">${row.ts}</span> `}${row.text}
            </div>`)}
          ${!S.leafText && html`<div className="empty-state">No transcript is available for this item.</div>`}
        </div>`}
      <div className="doc-pane" role="tabpanel" tabIndex="0"
           dangerouslySetInnerHTML=${{__html: formatDoc(data.text || '', activeTab)}} />`}`
}
