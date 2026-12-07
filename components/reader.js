// React reader for generated deliverables, transcripts, and attached files.
// All source text is rendered as React text nodes: no raw HTML for untrusted data.
import {S} from './shared.js'

const html = window.htm.bind(window.React.createElement)
const React = window.React
const CITATION = /\[([^\]\n,]+),\s*line\s+(\d+)\]/g
const TIMESTAMP = /^(\[\d{2}:\d{2}(?::\d{2})?\])\s*(.*)$/
export const LEAF_WINDOW = 200

function inline(text, actions, key) {
  const value = String(text ?? '')
  const out = []
  let cursor = 0
  let match
  CITATION.lastIndex = 0
  while ((match = CITATION.exec(value))) {
    if (match.index > cursor) out.push(value.slice(cursor, match.index))
    const name = match[1]
    const line = Number(match[2])
    out.push(html`<button key=${`${key}-${match.index}`} type="button" className="cite"
      title=${`Open ${name}, line ${line} in the source leaf`}
      onClick=${() => actions.openSource?.(name, line)}>${match[0]}</button>`)
    cursor = match.index + match[0].length
  }
  if (cursor < value.length) out.push(value.slice(cursor))
  return out.length ? out : ['']
}

function documentBody(text, tab, actions) {
  let body = String(text || '')
  let meta = ''
  if (body.startsWith('---\n')) {
    const end = body.indexOf('\n---\n', 4)
    if (end > 0) {
      meta = body.slice(4, end)
      body = body.slice(end + 5)
    }
  }
  const rows = []
  if (meta) {
    rows.push(html`<details className="metadata" key="meta"><summary>Metadata</summary><pre>${meta}</pre></details>`)
  }
  rows.push(html`<div className="doc-body" key="body">${body.split('\n').map((line, index) => {
    const stamp = tab === 'transcript' ? TIMESTAMP.exec(line) : null
    return html`<span key=${index}>${stamp
      ? html`<span><span className="ts">${stamp[1]}</span> ${inline(stamp[2], actions, index)}</span>`
      : inline(line, actions, index)}\n</span>`
  })}</div>`)
  return rows
}

function leafRows(text, start, limit) {
  const from = Math.max(0, start - 1)
  return String(text || '').split('\n').map((line, index) => (
    {number: index + 1, text: line}
  )).slice(from, from + limit)
}

export function Reader({actions}) {
  const [limit, setLimit] = React.useState(LEAF_WINDOW)
  const leafRef = React.useRef(null)
  const start = Math.max(1, S.leafStart || 1)
  React.useEffect(() => setLimit(LEAF_WINDOW), [S.leafStart])
  React.useEffect(() => {
    const target = S.leafTarget
    if (!target || !S.leafOpen || !leafRef.current?.querySelector) return
    const el = leafRef.current.querySelector(`[data-line="${target.line}"]`)
    if (el?.scrollIntoView) el.scrollIntoView({block: 'center'})
  }, [S.leafTarget, S.leafOpen, limit])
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
  const totalLines = String(S.leafText || '').split('\n').length
  return html`
    <div className="panel-head reader-head">
      <h2 title=${data.title || 'Reader'}>${data.title || 'Reader'}</h2>
      <span className="head-actions">
        ${!S.currentDoc && activeTab === 'output' && (data.versions?.length || 0) > 1 && html`
          <select className="version-select" aria-label="Deliverable version"
                  value=${data.versionRun || data.runId || ''}
                  onChange=${e => actions.showVersion(e.target.value)}>
            ${data.versions.map(v => html`
              <option key=${v.run_id} value=${v.run_id}>
                v${v.version}${v.run_id === data.runId ? ' — current' : ''} · ${v.state}
              </option>`)}
          </select>`}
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
        <div className="leaf" role="region" aria-label="Source leaf" ref=${leafRef}>
          <div className="leaf-head"><span>Source leaf · ${S.leafName || 'transcript'}</span></div>
          <div className="leaf-note">Line numbers match the source file. Verify each claim here before using the deliverable.</div>
          ${leafRows(S.leafText, start, limit).map(row => html`
            <div className="leaf-line" key=${row.number} data-line=${row.number}>
              <span className="leaf-line-number">${row.number}</span>
              <span className="leaf-line-text">${row.text || ' '}</span>
            </div>`)}
          ${totalLines > start + limit - 1 && html`
            <button className="btn small leaf-more" type="button"
                    onClick=${() => setLimit(n => n + LEAF_WINDOW)}>Load more lines</button>`}
          ${!S.leafText && html`<div className="empty-state">No source text is available for this item.</div>`}
        </div>`}
      ${data.warnings?.length && html`<div className="warn-note" role="status">${data.warnings.join(' ')}</div>`}
      <div className="doc-pane" role="tabpanel" tabIndex="0">
        ${documentBody(data.text || '', activeTab, actions)}
      </div>`}`
}
