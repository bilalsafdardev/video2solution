/**
 * video2solution — desktop half. Sidebar page: paste a YouTube link (+ instructions,
 * engine choice) -> Hermes runs the workflow; browse the library and blueprints.
 * Plain ESM, jsx() calls (no JSX syntax). Theme vars only, no hardcoded colors.
 * Job trigger: host.composer.submit (Hermes is the brain); POST /intake keeps a
 * durable queue record as the fail-closed fallback.
 */
import { host, cn, ROUTES_AREA, SIDEBAR_NAV_AREA, PALETTE_AREA, useQuery, useQueryClient } from '@hermes/plugin-sdk'
import { jsx, jsxs } from 'react/jsx-runtime'
import { useState } from 'react'

const RUNNING = new Set(['queued', 'ingesting', 'understanding', 'building', 'verifying'])

function Badge({ children, active }) {
  return jsx('span', {
    className: cn(
      'inline-flex items-center rounded border px-1.5 py-0 text-[0.6875rem] leading-4',
      'border-(--ui-stroke-secondary)',
      active ? 'text-(--ui-accent)' : 'text-(--ui-text-tertiary)'
    ),
    children
  })
}

function MiniMarkdown({ text }) {
  const out = []
  let inCode = false
  const lines = String(text || '').split('\n')
  for (let i = 0; i < lines.length; i++) {
    const l = lines[i]
    if (l.startsWith('```')) { inCode = !inCode; continue }
    if (inCode) {
      out.push(jsx('pre', { className: 'font-mono text-xs whitespace-pre-wrap text-(--ui-text-secondary)', children: l }, i))
      continue
    }
    if (l.startsWith('### ')) out.push(jsx('h3', { className: 'mt-2 mb-1 text-sm font-semibold', children: l.slice(4) }, i))
    else if (l.startsWith('## ')) out.push(jsx('h2', { className: 'mt-3 mb-1 text-base font-semibold', children: l.slice(3) }, i))
    else if (l.startsWith('# ')) out.push(jsx('h1', { className: 'mt-2 mb-2 text-lg font-semibold', children: l.slice(2) }, i))
    else if (/^\s*[-*] /.test(l)) out.push(jsx('div', { className: 'pl-4 text-sm text-(--ui-text-secondary)', children: '• ' + l.replace(/^\s*[-*] /, '') }, i))
    else if (/^\s*\d+\. /.test(l)) out.push(jsx('div', { className: 'pl-4 text-sm text-(--ui-text-secondary)', children: l.trim() }, i))
    else if (l.startsWith('|')) out.push(jsx('pre', { className: 'font-mono text-xs whitespace-pre-wrap text-(--ui-text-secondary)', children: l }, i))
    else if (l.trim() === '') out.push(jsx('div', { className: 'h-2' }, i))
    else out.push(jsx('p', { className: 'text-sm text-(--ui-text-secondary)', children: l }, i))
  }
  return jsxs('div', { children: out })
}

function Page({ ctx }) {
  const [url, setUrl] = useState('')
  const [instr, setInstr] = useState('')
  const [engine, setEngine] = useState('auto')
  const [q, setQ] = useState('')
  const [sel, setSel] = useState(null)
  const [msg, setMsg] = useState('')
  const qc = useQueryClient()

  const lib = useQuery({
    queryKey: ['video2solution', 'library'],
    queryFn: () => ctx.rest('/library'),
    refetchInterval: 4000
  })
  const detail = useQuery({
    queryKey: ['video2solution', 'blueprint', sel],
    queryFn: () => ctx.rest('/blueprint?slug=' + encodeURIComponent(sel)),
    enabled: !!sel
  })
  const items = (lib.data && lib.data.items) || []
  const filtered = q
    ? items.filter(r => (r.title || '').toLowerCase().includes(q.toLowerCase()))
    : items

  const sendToHermes = (prompt) => {
    const sid = host.state.focusedSessionId.get()
    let sent = false
    try { sent = host.composer.submit(sid, prompt) } catch (e) { sent = false }
    if (!sent) { try { sent = host.composer.submit(null, prompt) } catch (e) { sent = false } }
    return sent
  }

  const submitJob = async () => {
    if (!url.trim()) { setMsg('Paste a YouTube URL first.'); return }
    try {
      await ctx.rest('/intake', { method: 'POST', body: { url: url.trim(), instructions: instr, engine } })
    } catch (e) { /* queue record is best-effort; the composer send is the real trigger */ }
    const prompt = 'Use the video2solution workflow (skill video2solution:workflow): blueprint this ' + url.trim() +
      (instr.trim() ? ' — instructions: ' + instr.trim() : '') +
      (engine !== 'auto' ? ' (engine: ' + engine + ')' : '')
    const sent = sendToHermes(prompt)
    setMsg(sent ? 'Sent to Hermes — watch the chat for progress.'
                : 'Queued. Tell Hermes in chat: "process the video queue".')
    if (sent) { setUrl(''); setInstr('') }
    qc.invalidateQueries({ queryKey: ['video2solution', 'library'] })
  }

  const buildThis = (row) => {
    const prompt = 'Use the video2solution workflow: build the project for library item "' + row.slug +
      '" (its BLUEPRINT.md is the spec). Run the tests and report real output.'
    const sent = sendToHermes(prompt)
    setMsg(sent ? 'Build request sent to Hermes.' : 'Tell Hermes in chat: "build ' + row.slug + '".')
  }

  const inputCls = cn(
    'w-full rounded border border-(--ui-stroke-secondary) bg-transparent px-2 py-1 text-sm',
    'text-foreground placeholder:text-(--ui-text-quaternary) focus:outline-none focus:border-(--ui-accent)'
  )
  const btnCls = cn(
    'rounded border border-(--ui-stroke-secondary) px-3 py-1 text-sm transition-colors',
    'hover:bg-(--chrome-action-hover) text-foreground'
  )

  if (sel) {
    const row = items.find(r => r.slug === sel)
    const bp = detail.data
    return jsxs('div', {
      className: 'flex h-full flex-col gap-2 p-3',
      children: [
        jsxs('div', { className: 'flex items-center gap-2', children: [
          jsx('button', { className: btnCls, type: 'button', onClick: () => setSel(null), children: '← Library' }),
          jsx('div', { className: 'min-w-0 flex-1 truncate text-sm font-medium', children: row ? row.title : sel }),
          row ? jsx(Badge, { active: RUNNING.has(row.state), children: row.state }) : null,
          row && row.track === 'build-spec'
            ? jsx('button', { className: btnCls, type: 'button', onClick: () => buildThis(row), children: 'Build this' })
            : null,
          row ? jsx('button', {
            className: btnCls, type: 'button',
            onClick: () => { try { ctx.os && ctx.os.revealPath && ctx.os.revealPath(row.path) } catch (e) {} },
            children: 'Open folder'
          }) : null
        ]}),
        jsx('div', {
          className: 'min-h-0 flex-1 overflow-auto rounded border border-(--ui-stroke-secondary) p-3',
          children: detail.isLoading
            ? jsx('div', { className: 'text-sm text-(--ui-text-tertiary)', children: 'Loading…' })
            : bp && bp.ok
              ? jsx(MiniMarkdown, { text: bp.markdown })
              : jsx('div', { className: 'text-sm text-(--ui-text-tertiary)', children: (bp && bp.error) || 'No blueprint yet.' })
        })
      ]
    })
  }

  return jsxs('div', {
    className: 'flex h-full flex-col gap-2 p-3',
    children: [
      jsxs('div', { className: 'flex items-center gap-2', children: [
        jsx('div', { className: 'text-sm font-medium', children: 'Video2Solution' }),
        jsx(Badge, { children: items.length + ' items' }),
        jsx('div', { className: 'flex-1' }),
        jsx('input', {
          className: cn(inputCls, 'max-w-56'), placeholder: 'Search library…', value: q,
          onChange: e => setQ(e.target.value)
        })
      ]}),
      jsxs('div', { className: 'flex flex-col gap-1.5 rounded border border-(--ui-stroke-secondary) p-2', children: [
        jsx('input', {
          className: inputCls, placeholder: 'Paste a YouTube video or playlist URL…', value: url,
          onChange: e => setUrl(e.target.value)
        }),
        jsxs('div', { className: 'flex gap-1.5', children: [
          jsx('input', {
            className: cn(inputCls, 'flex-1'), placeholder: 'Optional instructions (focus, language, build choices)…',
            value: instr, onChange: e => setInstr(e.target.value)
          }),
          jsx('select', {
            className: cn(inputCls, 'w-36'), value: engine, onChange: e => setEngine(e.target.value),
            children: [
              jsx('option', { value: 'auto', children: 'auto ladder' }),
              jsx('option', { value: 'captions', children: 'captions (free)' }),
              jsx('option', { value: 'groq', children: 'Groq (cloud)' }),
              jsx('option', { value: 'groq-translate', children: 'Groq → English' }),
              jsx('option', { value: 'local', children: 'offline (EN only)' })
            ]
          }),
          jsx('button', { className: btnCls, type: 'button', onClick: () => void submitJob(), children: '▶ Blueprint' })
        ]}),
        msg ? jsx('div', { className: 'text-xs text-(--ui-text-tertiary)', children: msg }) : null
      ]}),
      jsx('div', {
        className: 'min-h-0 flex-1 overflow-auto',
        children: lib.isLoading
          ? jsx('div', { className: 'p-2 text-sm text-(--ui-text-tertiary)', children: 'Loading library…' })
          : filtered.length === 0
            ? jsx('div', { className: 'p-2 text-sm text-(--ui-text-tertiary)', children: 'Nothing here yet — paste a URL above.' })
            : jsxs('div', {
                className: 'flex flex-col gap-1',
                children: filtered.map(r => jsx('button', {
                  type: 'button',
                  className: cn(
                    'flex items-center gap-2 rounded border border-(--ui-stroke-secondary) px-2 py-1.5 text-left',
                    'transition-colors hover:bg-(--chrome-action-hover)'
                  ),
                  onClick: () => setSel(r.slug),
                  children: jsxs('div', { className: 'flex min-w-0 flex-1 flex-col gap-0.5', children: [
                    jsx('div', { className: 'truncate text-sm text-foreground', children: r.title || r.slug }),
                    jsxs('div', { className: 'flex flex-wrap items-center gap-1', children: [
                      jsx(Badge, { active: RUNNING.has(r.state), children: r.state }),
                      r.track ? jsx(Badge, { children: r.track }) : null,
                      r.engine ? jsx(Badge, { children: r.engine }) : null,
                      r.transcript_lang ? jsx(Badge, { children: r.transcript_lang }) : null,
                      r.parent ? jsx(Badge, { children: 'playlist' }) : null,
                      r.has_blueprint ? jsx(Badge, { children: 'blueprint ✓' }) : null
                    ]})
                  ]})
                }, r.slug))
              })
      })
    ]
  })
}

export default {
  id: 'video2solution',
  name: 'Video2Solution',
  register(ctx) {
    ctx.registerMany([
      {
        id: 'page',
        area: ROUTES_AREA,
        data: { path: '/video2solution' },
        render: () => jsx(Page, { ctx })
      },
      {
        id: 'nav',
        area: SIDEBAR_NAV_AREA,
        data: { path: '/video2solution', label: 'Video2Solution', codicon: 'library' }
      },
      {
        id: 'open',
        area: PALETTE_AREA,
        data: {
          id: 'video2solution.open',
          label: 'Open Video2Solution',
          keywords: ['video', 'blueprint', 'youtube', 'playlist'],
          run: () => host.navigate('/video2solution')
        }
      }
    ])
  }
}
