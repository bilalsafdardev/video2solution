// Manual drawer: loads docs/USER-MANUAL.md through the whitelisted /api/manual
// route and renders it. Escape-first: only our own tags are added afterwards.
import { $, esc, api } from './shared.js'

function inline(s) {
  return s
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
             '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
}

function renderMarkdown(text) {
  const out = []
  let list = null
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null } }
  let para = []
  const flushPara = () => {
    if (para.length) { out.push(`<p>${para.map(inline).join(' ')}</p>`); para = [] }
  }
  let table = []
  const flushTable = () => {
    if (!table.length) return
    const head = table[0]
    const body = table.slice(2)
    out.push('<table class="md-table"><thead><tr>' +
             head.map(c => `<th>${inline(c.trim())}</th>`).join('') + '</tr></thead>')
    if (body.length) {
      out.push('<tbody>' + body.map(r =>
        '<tr>' + r.map(c => `<td>${inline(c.trim())}</td>`).join('') + '</tr>').join('') + '</tbody>')
    }
    out.push('</table>')
    table = []
  }
  for (const line of esc(text || '').split('\n')) {
    if (/^\s*\|.*\|\s*$/.test(line)) {
      closeList(); flushPara()
      const cells = line.trim().replace(/^\||\|$/g, '').split('|')
      if (cells.every(c => /^:?-{2,}:?$/.test(c.trim()))) continue
      table.push(cells)
      continue
    }
    flushTable()
    const h = line.match(/^(#{1,4})\s+(.*)$/)
    if (h) { closeList(); flushPara(); out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); continue }
    const li = line.match(/^\s*[-*]\s+(.*)$/)
    if (li) {
      flushPara()
      if (list !== 'ul') { closeList(); out.push('<ul>'); list = 'ul' }
      out.push(`<li>${inline(li[1])}</li>`)
      continue
    }
    const num = line.match(/^\s*\d+\.\s+(.*)$/)
    if (num) {
      flushPara()
      if (list !== 'ol') { closeList(); out.push('<ol>'); list = 'ol' }
      out.push(`<li>${inline(num[1])}</li>`)
      continue
    }
    if (!line.trim()) { closeList(); flushPara(); continue }
    closeList(); para.push(line.trim())
  }
  flushTable(); closeList(); flushPara()
  return out.join('\n')
}

export function mountManual(root) {
  // Static template only; the manual body is rendered from escaped doc text.
  root.innerHTML = `
    <div class="panel-head">
      <h2>User manual</h2>
      <span class="eyebrow">docs/USER-MANUAL.md</span>
    </div>
    <div id="manualBody" class="doc-pane manual-body" tabindex="0">Loading…</div>`

  return {
    async open() {
      const body = $('manualBody')
      body.textContent = 'Loading…'
      try {
        const r = await api('/api/manual')
        // Safe: renderMarkdown() escapes the entire document first, then adds only
        // our own tags. The doc text is never treated as markup.
        body.innerHTML = r.ok
          ? renderMarkdown(r.text)
          : `<div class="empty-state">${esc(r.error || 'Manual unavailable.')}</div>`
      } catch (e) {
        body.textContent = 'Could not load the manual: ' + e.message
      }
    },
  }
}
