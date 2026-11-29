// S3: reader renders real source line numbers and clickable, resolvable citations.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const htm = require('../vendor/react/htm.js')
let stateLimit = null
const React = {
  Fragment: Symbol.for('react.fragment'),
  createElement: (type, props, ...children) => ({type, props: props || {}, children}),
  useEffect() {},
  useRef: () => ({current: null}),
  useState(value) {
    if (stateLimit === null) stateLimit = value
    return [stateLimit, next => {
      stateLimit = typeof next === 'function' ? next(stateLimit) : next
    }]
  },
}
globalThis.window = {React, htm}

const {S} = await import('../components/shared.js')
const {Reader} = await import('../components/reader.js')

const visit = node => {
  if (Array.isArray(node)) return node.flatMap(visit)
  if (!node || typeof node !== 'object' || !('type' in node)) return []
  return [node, ...visit(node.children)]
}
const textOf = node => {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(textOf).join('')
  if (!node || typeof node !== 'object') return ''
  return (node.children || []).map(textOf).join('')
}

const original = {reader: S.reader, activeTab: S.activeTab, leafOpen: S.leafOpen,
  leafText: S.leafText, current: S.current, currentDoc: S.currentDoc,
  leafTarget: S.leafTarget, leafStart: S.leafStart}
try {
  S.current = 'demo-item'
  S.currentDoc = null
  S.activeTab = 'output'
  S.leafOpen = true
  S.leafText = Array.from({length: 900}, (_, i) => `source line ${i + 1}`).join('\n')
    + '\n<img src=x onerror=alert(1)>'
  S.reader = {title: 'Demo note', kind: 'note', warnings: ['2 of 3 files could not be read: bad.pdf (no tool)'], text:
    '# Demo\n\nCheck [transcript, line 412] and [reference.md, line 3].\n'}
  S.leafTarget = null
  S.leafStart = 1
  stateLimit = null
  const opened = []
  const actions = {show() {}, toggleLeaf() {},
    openSource(name, line) { opened.push([name, line])}}
  const nodes = visit(Reader({actions}))
  const strings = []
  const collect = node => {
    if (typeof node === 'string') strings.push(node)
    else if (Array.isArray(node)) node.forEach(collect)
    else if (node && typeof node === 'object') (node.children || []).forEach(collect)
  }
  collect(nodes)
  assert.ok(strings.some(s => s.includes('could not be read')),
    'unreadable-file warnings are visible in the reader')

  const lines = nodes.filter(n => n.type === 'div' && n.props.className === 'leaf-line')
  assert.equal(lines.length, 200, 'source leaf shows one 200-line window')
  assert.ok(lines[0].props['data-line'] === 1)
  assert.ok(textOf(lines[411 - 1]).includes('source line 411') === false,
    'lines outside the first window are not rendered')

  const more = nodes.find(n => n.type === 'button' && textOf(n).includes('Load more'))
  assert.ok(more, 'source leaf offers load more')
  more.props.onClick()
  const nextNodes = visit(Reader({actions}))
  const nextLines = nextNodes.filter(n => n.type === 'div' && n.props.className === 'leaf-line')
  assert.equal(nextLines.length, 400)
  assert.ok(textOf(nextLines[399]).includes('source line 400'))

  S.leafStart = 401
  stateLimit = null
  const deepNodes = visit(Reader({actions}))
  const deepLines = deepNodes.filter(n => n.type === 'div' && n.props.className === 'leaf-line')
  assert.equal(deepLines.length, 200, 'a deep citation still shows one window')
  assert.equal(deepLines[0].props['data-line'], 401, 'window keeps real file numbering')

  const cites = nodes.filter(n => n.type === 'button'
    && String(n.props.className || '').includes('cite'))
  assert.equal(cites.length, 2, 'every citation is a button')
  assert.ok(textOf(cites[0]).includes('[transcript, line 412]'))
  cites[0].props.onClick()
  cites[1].props.onClick()
  assert.deepEqual(opened, [['transcript', 412], ['reference.md', 3]])

  assert.ok(!nodes.some(n => n.props && n.props.dangerouslySetInnerHTML),
    'untrusted text is never injected as raw HTML')
  assert.ok(!nodes.some(n => n.type === 'img'), 'untrusted markup stays text')
} finally {
  Object.assign(S, original)
}
console.log('reader citations and source leaf: OK')
