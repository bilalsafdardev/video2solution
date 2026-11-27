// Manual drawer loads the whitelisted docs/USER-MANUAL.md API into React.
import {api, esc} from './shared.js'

const {useEffect, useState} = window.React
const html = window.htm.bind(window.React.createElement)

function inline(text) {
  return text
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
             '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
}

export function renderMarkdown(text) {
  const out = []
  let list = null
  let paragraph = []
  let table = []
  const closeList = () => {
    if (list) { out.push(`</${list}>`); list = null }
  }
  const flushParagraph = () => {
    if (paragraph.length) {
      out.push(`<p>${paragraph.map(inline).join(' ')}</p>`)
      paragraph = []
    }
  }
  const flushTable = () => {
    if (!table.length) return
    const head = table[0]
    const body = table.slice(2)
    out.push('<table class="md-table"><thead><tr>' +
      head.map(cell => `<th>${inline(cell.trim())}</th>`).join('') + '</tr></thead>')
    if (body.length) {
      out.push('<tbody>' + body.map(row =>
        '<tr>' + row.map(cell => `<td>${inline(cell.trim())}</td>`).join('') + '</tr>'
      ).join('') + '</tbody>')
    }
    out.push('</table>')
    table = []
  }

  for (const line of esc(text || '').split('\n')) {
    if (/^\s*\|.*\|\s*$/.test(line)) {
      closeList()
      flushParagraph()
      const cells = line.trim().replace(/^\||\|$/g, '').split('|')
      if (!cells.every(cell => /^:?-{2,}:?$/.test(cell.trim()))) table.push(cells)
      continue
    }
    flushTable()
    const heading = line.match(/^(#{1,4})\s+(.*)$/)
    if (heading) {
      closeList()
      flushParagraph()
      out.push(`<h${heading[1].length}>${inline(heading[2])}</h${heading[1].length}>`)
      continue
    }
    const bullet = line.match(/^\s*[-*]\s+(.*)$/)
    const numbered = line.match(/^\s*\d+\.\s+(.*)$/)
    if (bullet || numbered) {
      flushParagraph()
      const tag = bullet ? 'ul' : 'ol'
      if (list !== tag) { closeList(); out.push(`<${tag}>`); list = tag }
      out.push(`<li>${inline((bullet || numbered)[1])}</li>`)
      continue
    }
    if (!line.trim()) {
      closeList()
      flushParagraph()
      continue
    }
    closeList()
    paragraph.push(line.trim())
  }
  flushTable()
  closeList()
  flushParagraph()
  return out.join('\n')
}

export function Manual({open}) {
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!open) return
    let active = true
    setLoading(true)
    setError('')
    api('/api/manual').then(result => {
      if (!active) return
      if (!result.ok) throw new Error(result.error || 'Manual unavailable.')
      setText(result.text || '')
    }).catch(err => {
      if (active) setError(err.message)
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [open])

  return html`
    <div className="panel-head">
      <h2>User manual</h2><span className="eyebrow">docs/USER-MANUAL.md</span>
    </div>
    ${error ? html`<div className="empty-state">${error}</div>`
      : loading ? html`<div className="doc-pane manual-body" tabIndex="0">Loading…</div>`
      : html`<div className="doc-pane manual-body" tabIndex="0"
                  dangerouslySetInnerHTML=${{__html: renderMarkdown(text)}} />`}`
}
